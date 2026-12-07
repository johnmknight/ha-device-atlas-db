"""Device Atlas sensor platform."""
import logging

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, CATEGORY_ICONS, CATEGORIES

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Device Atlas sensors."""
    patterns = hass.data[DOMAIN]["patterns"]
    private_patterns = hass.data[DOMAIN]["private_patterns"]
    
    # Get device registry
    device_reg = dr.async_get(hass)
    
    # Categorize all devices
    categorized = _categorize_devices(device_reg, patterns, private_patterns)
    
    # Create sensor for each category
    sensors = []
    for category in CATEGORIES:
        devices_in_category = categorized.get(category, [])
        sensors.append(DeviceCategorySensor(category, devices_in_category))
    
    # Add sensor for unmatched devices
    unmatched = categorized.get("unmatched", [])
    sensors.append(DeviceCategorySensor("unmatched", unmatched))
    
    async_add_entities(sensors)
    _LOGGER.info(f"Created {len(sensors)} category sensors")


def _categorize_devices(device_reg, patterns, private_patterns):
    """Categorize all devices using patterns."""
    categorized = {}
    filters = patterns.get("filters", {})
    categories = patterns.get("categories", {})
    
    for device in device_reg.devices.values():
        # Skip devices without identifiers
        if not device.identifiers:
            continue
        
        # Get device info
        device_name = device.name_by_user or device.name or ""
        device_model = device.model or ""
        device_manufacturer = device.manufacturer or ""
        
        # Normalize for matching (lowercase)
        search_text = f"{device_name} {device_model} {device_manufacturer}".lower()
        
        # Check filters first (software/virtual devices)
        filtered = False
        # _load_patterns() stores each filter as a plain list of patterns.
        for filter_name, filter_patterns in filters.items():
            for pattern in filter_patterns:
                if pattern.lower() in search_text:
                    filtered = True
                    break
            if filtered:
                break
        
        if filtered:
            continue  # Skip filtered devices
        
        # Check private patterns first (take precedence)
        matched_category = None
        for private_pattern in private_patterns:
            for pattern in private_pattern.get("patterns", []):
                if pattern.lower() in search_text:
                    matched_category = private_pattern["category"]
                    break
            if matched_category:
                break
        
        # Check public patterns if no private match
        if not matched_category:
            # _load_patterns() stores each category as one flat list of
            # patterns, merged from all of its manufacturer files.
            for category_name, pattern_list in categories.items():
                for pattern in pattern_list:
                    if pattern.lower() in search_text:
                        matched_category = category_name
                        break
                if matched_category:
                    break
        
        # Add to appropriate category
        category_key = matched_category or "unmatched"
        if category_key not in categorized:
            categorized[category_key] = []
        
        categorized[category_key].append({
            "id": device.id,
            "name": device_name,
            "manufacturer": device_manufacturer,
            "model": device_model,
        })
    
    return categorized


class DeviceCategorySensor(SensorEntity):
    """Sensor representing a device category."""
    
    def __init__(self, category: str, devices: list):
        """Initialize the sensor."""
        self._category = category
        self._devices = devices
        self._attr_name = f"Device Atlas {category.replace('_', ' ').title()}"
        self._attr_unique_id = f"device_atlas_{category}"
        self._attr_icon = CATEGORY_ICONS.get(category, "mdi:devices")
    
    @property
    def native_value(self):
        """Return the number of devices in this category."""
        return len(self._devices)
    
    @property
    def extra_state_attributes(self):
        """Return device list as attributes."""
        return {
            "devices": self._devices,
            "category": self._category,
        }
