"""The UH Status Hub integration.

A self-contained, authentication-gated status site served at /uh. The first
visitor claims ownership with a WebAuthn passkey, after which registration
closes and access is by single-use expiring invitation only. Owner lockout
recovery is an audited operator-side removal of the storage record; the
site itself exposes no recovery endpoint, email fallback, or password.
"""

import voluptuous as vol

from homeassistant.core import HomeAssistant
from homeassistant.helpers.typing import ConfigType

from .const import DATA_HUB, DOMAIN
from .hub import UhHub
from .views import VIEWS

CONFIG_SCHEMA = vol.Schema({DOMAIN: vol.Schema({})}, extra=vol.ALLOW_EXTRA)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the UH Status Hub."""
    hub = UhHub(hass)
    await hub.async_load()
    hass.data[DATA_HUB] = hub
    for view in VIEWS:
        hass.http.register_view(view)
    return True
