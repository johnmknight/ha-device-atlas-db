"""Keeps the Device Atlas inventory current inside Home Assistant."""
from __future__ import annotations

from datetime import timedelta
import logging
from pathlib import Path
import time
from typing import Any

from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .classifier import category_names
from . import attachments, local as local_data
from .const import CATEGORY_ICONS, DOMAIN
from .manual_search import ai_available
from .inventory import OFFLINE_IGNORED, build_inventory, by_category, low_battery, offline_devices, stats

_LOGGER = logging.getLogger(__name__)

SIGNAL_UPDATED = f"{DOMAIN}_inventory_updated"

REFRESH_INTERVAL = timedelta(minutes=2)
REGISTRY_DEBOUNCE_SECONDS = 5
MIN_REFRESH_AGE_SECONDS = 15
SLOW_BUILD_SECONDS = 0.5
STORAGE_VERSION = 1
SAVE_DELAY_SECONDS = 2


def _device_entries(registry: dr.DeviceRegistry) -> list[Any]:
    """All device entries, across registry versions.

    Newer Home Assistant wants `registry.devices` iterated directly and has
    deprecated using it as a mapping. Older versions yield device ids when
    iterated, in which case the mapping's values are the entries.
    """
    items = list(registry.devices)
    if items and isinstance(items[0], str):
        return list(registry.devices.values())
    return items


class InventoryManager:
    """Builds the inventory and rebuilds it when something changes."""

    def __init__(self, hass: HomeAssistant, patterns: dict[str, Any]) -> None:
        self.hass = hass
        self.patterns = patterns
        self.categories = category_names(patterns)
        # The user's own overrides and patterns, kept in .storage/device_atlas.
        self.local: dict[str, Any] = local_data.empty()
        self._store: Store = Store(hass, STORAGE_VERSION, DOMAIN)
        # Notes and the list of attached files. The files themselves live in
        # config/device_atlas/, so they are part of every backup.
        self.attached: dict[str, Any] = attachments.empty()
        self._attached_store: Store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.attachments")
        self.files_dir = Path(hass.config.path(DOMAIN))
        self.records: list[dict[str, Any]] = []
        self.built_at: float = 0.0
        self._unsubs: list[CALLBACK_TYPE] = []
        self._pending: CALLBACK_TYPE | None = None

    async def async_load(self) -> None:
        """Read the user's overrides and patterns from storage."""
        self.local = local_data.clean(await self._store.async_load(), self.categories)
        self.attached = attachments.clean(await self._attached_store.async_load())

    # --- notes and files ----------------------------------------------------

    def _require_device(self, device_id: str) -> None:
        if not any(record["id"] == device_id for record in self.records):
            raise ValueError("Unknown device")

    @callback
    def _attached_changed(self) -> None:
        self._attached_store.async_delay_save(lambda: self.attached, SAVE_DELAY_SECONDS)

    @callback
    def async_set_note(self, device_id: str, text: str | None) -> None:
        """Set or clear a device's note. Raises ValueError."""
        self._require_device(device_id)
        if attachments.set_note(self.attached, device_id, text):
            self._attached_changed()

    async def async_add_file(self, device_id: str, name: str, content: bytes) -> dict[str, Any]:
        """Store an uploaded file for a device. Raises ValueError."""
        self._require_device(device_id)
        record = attachments.plan_file(self.attached, device_id, name, content, dt_util.utcnow().isoformat())
        path = self.files_dir / attachments.relative_path(device_id, record)

        def _write() -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)

        await self.hass.async_add_executor_job(_write)
        attachments.commit_file(self.attached, device_id, record)
        self._attached_changed()
        return record

    async def async_delete_file(self, file_id: str) -> bool:
        """Forget a file and delete it from disk."""
        found = attachments.remove_file(self.attached, file_id)
        if not found:
            return False
        device_id, record = found
        path = self.files_dir / attachments.relative_path(device_id, record)

        def _remove() -> None:
            path.unlink(missing_ok=True)
            try:
                path.parent.rmdir()  # only succeeds when the folder is empty
            except OSError:
                pass

        await self.hass.async_add_executor_job(_remove)
        self._attached_changed()
        return True

    def find_file(self, file_id: str) -> tuple[dict[str, Any], Path] | None:
        """(record, path on disk) for a file id, or None."""
        found = attachments.find_file(self.attached, file_id)
        if not found:
            return None
        device_id, record = found
        return record, self.files_dir / attachments.relative_path(device_id, record)

    def files_of(self, device_id: str) -> list[dict[str, Any]]:
        return attachments.files_of(self.attached, device_id)

    @callback
    def attached_changed(self) -> None:
        """Save notes, files, links and the manual cache soon."""
        self._attached_changed()

    @callback
    def async_add_link(self, device_id: str, url: str, title: str | None, source: str = "user") -> None:
        """Attach a web address to a device. Raises ValueError."""
        self._require_device(device_id)
        if attachments.add_link(self.attached, device_id, url, title, source, dt_util.utcnow().isoformat()):
            self._attached_changed()

    @callback
    def async_delete_link(self, link_id: str) -> None:
        if attachments.remove_link(self.attached, link_id):
            self._attached_changed()

    def links_of(self, device_id: str) -> list[dict[str, Any]]:
        return attachments.links_of(self.attached, device_id)

    # --- overrides and patterns ----------------------------------------------

    @callback
    def _local_changed(self) -> None:
        """Save and rebuild after the user changed an override or a pattern."""
        self._store.async_delay_save(lambda: self.local, SAVE_DELAY_SECONDS)
        self.async_refresh()

    @callback
    def async_set_category(self, device_id: str, category: str | None) -> None:
        """Pin a device to a category, or clear the pin. Raises ValueError."""
        if local_data.set_override(self.local, device_id, category, self.categories):
            self._local_changed()

    @callback
    def async_add_pattern(self, category: str, pattern: str) -> None:
        """Add a local pattern. Raises ValueError."""
        if local_data.add_pattern(self.local, category, pattern, self.categories):
            self._local_changed()

    @callback
    def async_remove_pattern(self, category: str, pattern: str) -> None:
        """Remove a local pattern."""
        if local_data.remove_pattern(self.local, category, pattern):
            self._local_changed()

    @callback
    def async_start(self) -> None:
        """Build once and subscribe to everything that can change the result."""
        self.async_refresh()
        self._unsubs.append(async_track_time_interval(self.hass, self._handle_interval, REFRESH_INTERVAL))
        for event_type in (
            dr.EVENT_DEVICE_REGISTRY_UPDATED,
            er.EVENT_ENTITY_REGISTRY_UPDATED,
            ar.EVENT_AREA_REGISTRY_UPDATED,
        ):
            self._unsubs.append(self.hass.bus.async_listen(event_type, self._handle_registry_event))

    @callback
    def async_stop(self) -> None:
        """Drop all subscriptions."""
        if self._pending:
            self._pending()
            self._pending = None
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()

    @callback
    def _handle_interval(self, _now: Any) -> None:
        self.async_refresh()

    @callback
    def _handle_registry_event(self, _event: Event) -> None:
        """Rebuild shortly after a registry change, once for a burst of changes."""
        if self._pending:
            return

        @callback
        def _run(_now: Any) -> None:
            self._pending = None
            self.async_refresh()

        self._pending = async_call_later(self.hass, REGISTRY_DEBOUNCE_SECONDS, _run)

    @callback
    def async_refresh_if_old(self, max_age: float = MIN_REFRESH_AGE_SECONDS) -> None:
        """Rebuild on request, but not more often than every max_age seconds."""
        if time.monotonic() - self.built_at >= max_age:
            self.async_refresh()

    @callback
    def async_refresh(self) -> None:
        """Rebuild the inventory from the registries and current states."""
        started = time.monotonic()
        hass = self.hass
        entries = {entry.entry_id: entry for entry in hass.config_entries.async_entries()}
        areas = {area.id: area.name for area in ar.async_get(hass).async_list_areas()}
        states = {state.entity_id: state for state in hass.states.async_all()}

        self.records = build_inventory(
            _device_entries(dr.async_get(hass)),
            er.async_get(hass).entities.values(),
            states,
            areas,
            entries,
            self.patterns,
            self.local,
        )
        self.built_at = time.monotonic()

        took = self.built_at - started
        if took > SLOW_BUILD_SECONDS:
            _LOGGER.warning("Building the device inventory took %.2f s", took)
        async_dispatcher_send(hass, SIGNAL_UPDATED)

    def payload(self) -> dict[str, Any]:
        """What the panel gets from the device_atlas/list command."""
        attachments.annotate(self.records, self.attached)
        return {
            "devices": self.records,
            "categories": self.categories,
            "icons": CATEGORY_ICONS,
            "offline_ignored": list(OFFLINE_IGNORED),
            "ai_available": ai_available(self.hass),
            "limits": {
                "note": attachments.MAX_NOTE_LENGTH,
                "files": attachments.MAX_FILES_PER_DEVICE,
                "photo_bytes": attachments.MAX_PHOTO_BYTES,
                "doc_bytes": attachments.MAX_DOC_BYTES,
            },
            "local": self.local,
            "stats": stats(self.records),
            "age": round(time.monotonic() - self.built_at, 1),
        }

    def offline(self) -> list[dict[str, Any]]:
        """Devices that are offline and should be: phones and trackers are left out."""
        return offline_devices(self.records)

    def low_battery(self) -> list[dict[str, Any]]:
        """Devices with a weak battery, weakest first."""
        return low_battery(self.records)

    def category_devices(self, category: str) -> list[dict[str, Any]]:
        """Visible devices in one category."""
        return by_category(self.records).get(category, [])
