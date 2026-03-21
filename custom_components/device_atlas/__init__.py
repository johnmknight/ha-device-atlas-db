"""Device Atlas Integration for Home Assistant."""
import logging
from pathlib import Path
import json

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

PLATFORMS = ["sensor"]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Device Atlas from a config entry."""
    _LOGGER.info("Setting up Device Atlas integration")
    
    # Initialize integration data storage
    hass.data.setdefault(DOMAIN, {})
    
    # Load public pattern files from bundled data/
    patterns = await hass.async_add_executor_job(_load_patterns)
    hass.data[DOMAIN]["patterns"] = patterns
    _LOGGER.info(f"Loaded {len(patterns['categories'])} category patterns")
    
    # Load private patterns from storage
    private_patterns = await _load_private_patterns(hass)
    hass.data[DOMAIN]["private_patterns"] = private_patterns
    _LOGGER.info(f"Loaded {len(private_patterns)} private patterns")
    
    # Set up sensor platform
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    
    if unload_ok:
        hass.data[DOMAIN].pop("patterns", None)
        hass.data[DOMAIN].pop("private_patterns", None)
    
    return unload_ok


def _load_patterns() -> dict:
    """Load public pattern files from data directory."""
    patterns = {
        "filters": {},
        "categories": {}
    }
    
    # Get path to data directory (bundled with integration)
    integration_dir = Path(__file__).parent
    data_dir = integration_dir / "data"
    
    # Load filter patterns
    filters_dir = data_dir / "filters"
    if filters_dir.exists():
        for filter_file in filters_dir.glob("*.json"):
            with open(filter_file) as f:
                filter_name = filter_file.stem
                patterns["filters"][filter_name] = json.load(f)
                _LOGGER.debug(f"Loaded filter: {filter_name}")
    
    # Load category patterns
    categories_dir = data_dir / "categories"
    if categories_dir.exists():
        for category_dir in categories_dir.iterdir():
            if category_dir.is_dir():
                category_name = category_dir.name
                patterns["categories"][category_name] = {}
                
                for manufacturer_file in category_dir.glob("*.json"):
                    with open(manufacturer_file) as f:
                        manufacturer = manufacturer_file.stem
                        pattern_data = json.load(f)
                        patterns["categories"][category_name][manufacturer] = pattern_data["patterns"]
                        _LOGGER.debug(f"Loaded {category_name}/{manufacturer}")
    
    return patterns


async def _load_private_patterns(hass: HomeAssistant) -> list:
    """Load private user patterns from storage."""
    # TODO: Load from .storage/device_atlas.patterns
    # For now, return empty list
    return []
