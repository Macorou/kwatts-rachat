"""Saisie du compte kWatts depuis l'interface."""

from __future__ import annotations

from collections.abc import Mapping

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import KWattsAuthError, KWattsClient, KWattsError
from .const import CONF_PASSWORD_ENCRYPTED, DOMAIN
from .secret import async_encrypt

EMAIL = TextSelector(TextSelectorConfig(type=TextSelectorType.EMAIL))
PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


class KWattsConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 2

    async def _check(self, email: str, password: str) -> dict[str, str]:
        client = KWattsClient(async_get_clientsession(self.hass), email, password)
        try:
            await client.login()
        except KWattsAuthError:
            return {"base": "invalid_auth"}
        except KWattsError:
            return {"base": "cannot_connect"}
        return {}

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_EMAIL].strip().lower())
            self._abort_if_unique_id_configured()
            errors = await self._check(
                user_input[CONF_EMAIL], user_input[CONF_PASSWORD]
            )
            if not errors:
                data = {
                    CONF_EMAIL: user_input[CONF_EMAIL],
                    CONF_PASSWORD_ENCRYPTED: await async_encrypt(
                        self.hass, user_input[CONF_PASSWORD]
                    ),
                }
                return self.async_create_entry(title="kWatts Rachat", data=data)
        schema = vol.Schema(
            {vol.Required(CONF_EMAIL): EMAIL, vol.Required(CONF_PASSWORD): PASSWORD}
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reauth(self, entry_data: Mapping) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            errors = await self._check(
                entry.data[CONF_EMAIL], user_input[CONF_PASSWORD]
            )
            if not errors:
                encrypted = await async_encrypt(self.hass, user_input[CONF_PASSWORD])
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD_ENCRYPTED: encrypted}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): PASSWORD}),
            errors=errors,
        )
