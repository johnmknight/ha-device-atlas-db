"""Device Atlas Integration for Home Assistant."""
import logging
from pathlib import Path
import json

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

PLATFORMS = ["sensor"]


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Set up Device Atlas component."""
    # Register frontend panel and resources
    await _register_panel(hass)
    return True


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
    frontend.async_register_built_in_panel(
        hass,
        component_name="custom",
        sidebar_title="Device Atlas",
        sidebar_icon="mdi:clipboard-list",
        frontend_url_path="device-atlas",
        config={
            "_panel_custom": {
                "name": "device-atlas-panel",
                "embed_iframe": True,
                "trust_external": False,
                "js_url": "/local/device_atlas/device-atlas-panel.js"
            }
        },
        require_admin=False
    )
    _LOGGER.info("Device Atlas panel registered")


def _load_patterns() -> dict:
    """Load public pattern files from data directory."""
    patterns = {
        "filters": {},
        "categories": {}
    }
    
    # Get path to data directory (bundled with integration)
    integration_dir = Path(__file__).parent
    data_dir = integration_dir / "data"
    
    if not data_dir.exists():
        _LOGGER.warning(f"Data directory not found: {data_dir}")
        return patterns
    
    # Load filter patterns
    filters_dir = data_dir / "filters"
    if filters_dir.exists():
        for filter_file in filters_dir.glob("*.json"):
            try:
                with open(filter_file, 'r') as f:
                    filter_data = json.load(f)
                    patterns["filters"][filter_file.stem] = filter_data.get("patterns", [])
            except Exception as e:
                _LOGGER.error(f"Error loading filter {filter_file}: {e}")
    
    # Load category patterns
    categories_dir = data_dir / "categories"
    if categories_dir.exists():
        # Load per-manufacturer files under each category
        for category_dir in categories_dir.iterdir():
            if category_dir.is_dir():
                category_name = category_dir.name
                patterns["categories"][category_name] = []
                
                for pattern_file in category_dir.glob("*.json"):
                    try:
                        with open(pattern_file, 'r') as f:
                            pattern_data = json.load(f)
                            patterns["categories"][category_name].extend(
                                pattern_data.get("patterns", [])
                            )
                    except Exception as e:
                        _LOGGER.error(f"Error loading pattern {pattern_file}: {e}")
    
    return patterns


async def _load_private_patterns(hass: HomeAssistant) -> list:
    """Load private patterns from Home Assistant storage."""
    # TODO: Implement private pattern storage
    # For now, return empty list
    # Will store in .storage/device_atlas.patterns
    return []
