"""Actualisation périodique des données du compte."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import KWattsAuthError, KWattsClient, KWattsError
from .const import DOMAIN, UPDATE_INTERVAL
from .data import collect

_LOGGER = logging.getLogger(__name__)


class KWattsCoordinator(DataUpdateCoordinator[dict]):
    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, client: KWattsClient
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.client = client
        self._archive: dict = {}

    async def _async_update_data(self) -> dict:
        try:
            return await collect(
                self.client.call, dt_util.now().date(), self._archive
            )
        except KWattsAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except (KWattsError, ValueError) as err:
            raise UpdateFailed(str(err)) from err
