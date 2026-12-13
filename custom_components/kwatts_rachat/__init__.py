"""Intégration kWatts Rachat (lecture seule du compte client)."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import KWattsClient
from .const import CONF_PASSWORD_ENCRYPTED, DOMAIN
from .coordinator import KWattsCoordinator
from .secret import SecretError, async_decrypt, async_encrypt, async_remove_key

PLATFORMS = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    try:
        password = await async_decrypt(hass, entry.data[CONF_PASSWORD_ENCRYPTED])
    except SecretError as err:
        raise ConfigEntryAuthFailed(str(err)) from err
    client = KWattsClient(
        async_get_clientsession(hass),
        entry.data[CONF_EMAIL],
        password,
    )
    coordinator = KWattsCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Version 1 (0.1.0) : mot de passe en clair, chiffré ici sans le redemander."""
    if entry.version > 2:
        return False
    if entry.version == 1:
        data = dict(entry.data)
        data[CONF_PASSWORD_ENCRYPTED] = await async_encrypt(
            hass, data.pop(CONF_PASSWORD)
        )
        hass.config_entries.async_update_entry(entry, data=data, version=2)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    others = hass.config_entries.async_entries(DOMAIN)
    if not any(other.entry_id != entry.entry_id for other in others):
        await async_remove_key(hass)
