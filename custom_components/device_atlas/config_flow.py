"""Config flow for Device Atlas integration."""
import logging

from homeassistant import config_entries
from homeassistant.core import HomeAssistant

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


class DeviceAtlasConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Device Atlas."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Handle the initial step."""
        if user_input is not None:
            # Create the config entry
            return self.async_create_entry(
                title="Device Atlas",
                data={},
            )

        # Show the form
        return self.async_show_form(step_id="user")
