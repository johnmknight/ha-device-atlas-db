"""Constants for Device Atlas integration."""

DOMAIN = "device_atlas"

# Category icons (for UI display)
CATEGORY_ICONS = {
    "display": "mdi:television",
    "printer": "mdi:printer",
    "lighting": "mdi:lightbulb",
    "mobile": "mdi:cellphone",
    "hub": "mdi:router-wireless",
    "switch": "mdi:power-plug",
    "sensor": "mdi:thermometer",
    "doorbell": "mdi:doorbell-video",
    "lock": "mdi:lock-smart",
    "camera": "mdi:camera",
    "vacuum": "mdi:robot-vacuum",
    "network": "mdi:network",
    "gaming": "mdi:gamepad-variant",
    "audio": "mdi:speaker",
    "power": "mdi:power-plug-outline",
    "weather": "mdi:weather-partly-cloudy",
    "computer": "mdi:desktop-tower",
    "appliance": "mdi:dishwasher",
}

# Default categories
CATEGORIES = list(CATEGORY_ICONS.keys())
