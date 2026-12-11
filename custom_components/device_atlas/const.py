"""Constants for Device Atlas integration."""

DOMAIN = "device_atlas"

# Icons for the UI. The list of categories itself comes from the pattern
# folders under data/categories (see classifier.category_names); a category
# without an icon here falls back to mdi:devices.
CATEGORY_ICONS = {
    "appliance": "mdi:dishwasher",
    "camera": "mdi:camera",
    "climate": "mdi:thermostat",
    "computer": "mdi:desktop-tower",
    "display": "mdi:television",
    "doorbell": "mdi:doorbell-video",
    "garage": "mdi:garage",
    "hub": "mdi:router-wireless",
    "lighting": "mdi:lightbulb",
    "lock": "mdi:lock-smart",
    "mobile": "mdi:cellphone",
    "outlet": "mdi:power-socket-us",
    "printer": "mdi:printer",
    "remote": "mdi:remote",
    "router": "mdi:router-network",
    "sensor": "mdi:thermometer",
    "speaker": "mdi:speaker",
    "switch": "mdi:light-switch",
    "tracker": "mdi:map-marker-radius",
    "vacuum": "mdi:robot-vacuum",
    "valve": "mdi:valve",
    "unmatched": "mdi:help-circle-outline",
}
