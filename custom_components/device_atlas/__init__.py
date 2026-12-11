"""Device Atlas Integration for Home Assistant."""
import logging
from pathlib import Path

import voluptuous as vol

from homeassistant.components import frontend, websocket_api
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import HomeAssistant, callback
from datetime import timedelta

from homeassistant.components.http import StaticPathConfig
from homeassistant.components.http.auth import async_sign_path

from .classifier import load_patterns
from .const import DOMAIN
from .manager import InventoryManager
from .manual_search import ai_available, async_find_manual
from .views import FileView, UploadView, file_path_for

# How long a signed file address works. The panel asks again when it opens a device.
FILE_URL_LIFETIME = timedelta(hours=1)

_LOGGER = logging.getLogger(__name__)

PLATFORMS = ["sensor"]

# Changes with every panel release so browsers fetch the new file.
PANEL_VERSION = "0.8.0"


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Set up Device Atlas component."""
    # Register frontend panel and resources
    await _register_panel(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Device Atlas from a config entry."""
    _LOGGER.info("Setting up Device Atlas integration")

    hass.data.setdefault(DOMAIN, {})

    # Public pattern files bundled in data/
    patterns = await hass.async_add_executor_job(load_patterns)
    hass.data[DOMAIN]["patterns"] = patterns
    _LOGGER.info("Loaded %d category patterns", len(patterns["categories"]))

    manager = InventoryManager(hass, patterns)
    await manager.async_load()
    hass.data[DOMAIN]["manager"] = manager
    manager.async_start()

    # Entity states are not all there while Home Assistant is still starting,
    # so online, battery and signal are rebuilt once it is up.
    if not hass.is_running:
        @callback
        def _started(_event) -> None:
            manager.async_refresh()

        entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, _started))

    if not hass.data[DOMAIN].get("websocket_registered"):
        for command in (ws_list, ws_set_category, ws_add_pattern, ws_remove_pattern, ws_set_note, ws_files, ws_delete_file,
                        ws_add_link, ws_delete_link, ws_find_manual):
            websocket_api.async_register_command(hass, command)
        hass.http.register_view(UploadView)
        hass.http.register_view(FileView)
        hass.data[DOMAIN]["websocket_registered"] = True

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    if unload_ok:
        manager = hass.data[DOMAIN].pop("manager", None)
        if manager:
            manager.async_stop()
        hass.data[DOMAIN].pop("patterns", None)

    return unload_ok


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/list"})
@callback
def ws_list(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Return the whole inventory to the panel."""
    manager = hass.data.get(DOMAIN, {}).get("manager")
    if manager is None:
        connection.send_error(msg["id"], "not_loaded", "Device Atlas is not set up")
        return
    manager.async_refresh_if_old()
    connection.send_result(msg["id"], manager.payload())


def _change(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict, action) -> None:
    """Run one change to the user's own data and answer with the new inventory."""
    manager = hass.data.get(DOMAIN, {}).get("manager")
    if manager is None:
        connection.send_error(msg["id"], "not_loaded", "Device Atlas is not set up")
        return
    try:
        action(manager)
    except ValueError as err:
        connection.send_error(msg["id"], "invalid_format", str(err))
        return
    connection.send_result(msg["id"], manager.payload())


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/set_category",
        vol.Required("device_id"): str,
        vol.Required("category"): vol.Any(str, None),
    }
)
@websocket_api.require_admin
@callback
def ws_set_category(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Pin one device to a category. A null category clears the pin."""
    _change(hass, connection, msg, lambda m: m.async_set_category(msg["device_id"], msg["category"]))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/add_pattern",
        vol.Required("category"): str,
        vol.Required("pattern"): str,
    }
)
@websocket_api.require_admin
@callback
def ws_add_pattern(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Add a local pattern for a category."""
    _change(hass, connection, msg, lambda m: m.async_add_pattern(msg["category"], msg["pattern"]))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/remove_pattern",
        vol.Required("category"): str,
        vol.Required("pattern"): str,
    }
)
@websocket_api.require_admin
@callback
def ws_remove_pattern(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Remove a local pattern."""
    _change(hass, connection, msg, lambda m: m.async_remove_pattern(msg["category"], msg["pattern"]))


async def _register_panel(hass: HomeAssistant) -> None:
    """Register Device Atlas frontend panel."""
    # Register the frontend module
    frontend_dir = Path(__file__).parent / "frontend"
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                "/local/device_atlas",
                str(frontend_dir),
                False,
            )
        ]
    )
    
    # Register the panel
    # The dashboard card has to be known on every page, not only in the panel.
    frontend.add_extra_js_url(hass, f"/local/device_atlas/device-atlas-card.js?v={PANEL_VERSION}")

    frontend.async_register_built_in_panel(
        hass,
        component_name="custom",
        sidebar_title="Device Atlas",
        sidebar_icon="mdi:clipboard-list",
        frontend_url_path="device-atlas",
        config={
            "_panel_custom": {
                "name": "device-atlas-panel",
                "embed_iframe": False,
                "trust_external": False,
                "js_url": f"/local/device_atlas/device-atlas-panel.js?v={PANEL_VERSION}"
            }
        },
        require_admin=False
    )
    _LOGGER.info("Device Atlas panel registered")

@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/set_note",
        vol.Required("device_id"): str,
        vol.Required("note"): vol.Any(str, None),
    }
)
@websocket_api.require_admin
@callback
def ws_set_note(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Set a device's note. An empty or null note removes it."""
    _change(hass, connection, msg, lambda m: m.async_set_note(msg["device_id"], msg["note"]))


def _signed_files(hass: HomeAssistant, connection: websocket_api.ActiveConnection, manager: InventoryManager, device_id: str) -> list[dict]:
    """A device's files, each with an address that works for an hour."""
    return [
        {
            **record,
            "url": async_sign_path(
                hass, file_path_for(record["id"]), FILE_URL_LIFETIME, refresh_token_id=connection.refresh_token_id
            ),
        }
        for record in manager.files_of(device_id)
    ]


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/files", vol.Required("device_id"): str})
@callback
def ws_files(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """List one device's photos and documents."""
    manager = hass.data.get(DOMAIN, {}).get("manager")
    if manager is None:
        connection.send_error(msg["id"], "not_loaded", "Device Atlas is not set up")
        return
    connection.send_result(
        msg["id"],
        {
            "files": _signed_files(hass, connection, manager, msg["device_id"]),
            "links": manager.links_of(msg["device_id"]),
            "ai_available": ai_available(hass),
        },
    )


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/delete_file", vol.Required("file_id"): str})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_delete_file(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Delete one photo or document."""
    manager = hass.data.get(DOMAIN, {}).get("manager")
    if manager is None:
        connection.send_error(msg["id"], "not_loaded", "Device Atlas is not set up")
        return
    found = manager.find_file(msg["file_id"])
    if not found or not await manager.async_delete_file(msg["file_id"]):
        connection.send_error(msg["id"], "not_found", "No such file")
        return
    connection.send_result(msg["id"], manager.payload())

@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/add_link",
        vol.Required("device_id"): str,
        vol.Required("url"): str,
        vol.Optional("title"): vol.Any(str, None),
    }
)
@websocket_api.require_admin
@callback
def ws_add_link(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Attach a web address to a device."""
    _change(hass, connection, msg, lambda m: m.async_add_link(msg["device_id"], msg["url"], msg.get("title")))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/delete_link", vol.Required("link_id"): str})
@websocket_api.require_admin
@callback
def ws_delete_link(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Remove a web address from a device."""
    _change(hass, connection, msg, lambda m: m.async_delete_link(msg["link_id"]))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/find_manual", vol.Required("device_id"): str})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_find_manual(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Ask the AI provider for one device's manual and check the answer.

    Sends the manufacturer and model to the provider, and nothing else.
    """
    manager = hass.data.get(DOMAIN, {}).get("manager")
    if manager is None:
        connection.send_error(msg["id"], "not_loaded", "Device Atlas is not set up")
        return
    result = await async_find_manual(hass, manager, msg["device_id"])
    connection.send_result(msg["id"], {"result": result, "inventory": manager.payload()})