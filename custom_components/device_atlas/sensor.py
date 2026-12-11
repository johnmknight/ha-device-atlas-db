"""Device Atlas sensor platform."""
import logging

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .classifier import UNMATCHED, category_names
from .const import DOMAIN, CATEGORY_ICONS
from .inventory import LOW_BATTERY_PERCENT, OFFLINE_IGNORED
from .manager import SIGNAL_UPDATED, InventoryManager

_LOGGER = logging.getLogger(__name__)

# The fields the sensors expose per device. The full record goes to the panel
# through the device_atlas/list WebSocket command, not through attributes.
SUMMARY_FIELDS = ("id", "name", "manufacturer", "model", "area_id", "area", "online")


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Device Atlas sensors."""
    manager: InventoryManager = hass.data[DOMAIN]["manager"]

    # One sensor per category that exists in the pattern data, so a device can
    # never land in a category that has no sensor.
    categories = category_names(manager.patterns) + [UNMATCHED]
    sensors: list[SensorEntity] = [DeviceCategorySensor(manager, category) for category in categories]
    sensors.append(OfflineSensor(manager))
    sensors.append(LowBatterySensor(manager))
    async_add_entities(sensors)
    _LOGGER.info("Created %d sensors", len(sensors))


class _AtlasSensor(SensorEntity):
    """A sensor that follows the inventory."""

    _attr_should_poll = False
    # Device lists change with every rename or state flip; keep them out of the recorder.
    _unrecorded_attributes = frozenset({"devices", "offline_devices"})

    def __init__(self, manager: InventoryManager) -> None:
        self._manager = manager

    async def async_added_to_hass(self) -> None:
        """Follow inventory rebuilds."""
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_UPDATED, self._handle_update))

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()


class DeviceCategorySensor(_AtlasSensor):
    """Number of devices in one category.

    The `offline` attribute counts the ones that are offline, so an automation
    can watch one type of device with a numeric_state trigger on it.
    """

    def __init__(self, manager: InventoryManager, category: str) -> None:
        super().__init__(manager)
        self._category = category
        self._attr_name = f"Device Atlas {category.replace('_', ' ').title()}"
        self._attr_unique_id = f"device_atlas_{category}"
        self._attr_icon = CATEGORY_ICONS.get(category, "mdi:devices")

    @property
    def _devices(self) -> list:
        return self._manager.category_devices(self._category)

    @property
    def native_value(self):
        return len(self._devices)

    @property
    def extra_state_attributes(self):
        devices = self._devices
        offline = [device["name"] for device in devices if device["online"] is False]
        return {
            "category": self._category,
            "offline": len(offline),
            "offline_devices": offline,
            "devices": [{field: device[field] for field in SUMMARY_FIELDS} for device in devices],
        }


class OfflineSensor(_AtlasSensor):
    """Number of devices that are offline, phones and trackers left out."""

    _attr_name = "Device Atlas Offline"
    _attr_unique_id = "device_atlas_offline"
    _attr_icon = "mdi:lan-disconnect"

    @property
    def native_value(self):
        return len(self._manager.offline())

    @property
    def extra_state_attributes(self):
        offline = self._manager.offline()
        by_category: dict[str, int] = {}
        for device in offline:
            by_category[device["category"]] = by_category.get(device["category"], 0) + 1
        return {
            "offline_devices": [device["name"] for device in offline],
            "by_category": by_category,
            "ignored_categories": list(OFFLINE_IGNORED),
        }


class LowBatterySensor(_AtlasSensor):
    """Number of devices with a weak battery."""

    _attr_name = "Device Atlas Low Battery"
    _attr_unique_id = "device_atlas_low_battery"
    _attr_icon = "mdi:battery-alert"

    @property
    def native_value(self):
        return len(self._manager.low_battery())

    @property
    def extra_state_attributes(self):
        return {
            "threshold": LOW_BATTERY_PERCENT,
            "devices": [
                {"name": device["name"], "battery": device["battery"], "battery_low": device["battery_low"], "area": device["area"]}
                for device in self._manager.low_battery()
            ],
        }
