"""Chiffrement du mot de passe enregistré par Home Assistant.

La clé est gardée dans un fichier à part (`.storage/kwatts_rachat.key`) : le
fichier de configuration seul ne permet pas de lire le mot de passe. Quelqu'un
qui a tous les fichiers de Home Assistant peut en revanche le déchiffrer, sans
quoi la reconnexion automatique serait impossible.
"""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN

KEY_FILE = f"{DOMAIN}.key"


class SecretError(Exception):
    """Le mot de passe enregistré ne peut plus être déchiffré."""


def _store(hass: HomeAssistant) -> Store:
    return Store(hass, 1, KEY_FILE, private=True)


async def _async_key(hass: HomeAssistant) -> str | None:
    data = await _store(hass).async_load()
    return data.get("key") if data else None


async def async_encrypt(hass: HomeAssistant, text: str) -> str:
    """Chiffre `text`, en créant la clé si elle manque ou est abîmée."""
    key = await _async_key(hass)
    try:
        cipher = Fernet(key)
    except (TypeError, ValueError):
        key = Fernet.generate_key().decode()
        await _store(hass).async_save({"key": key})
        cipher = Fernet(key)
    return cipher.encrypt(text.encode()).decode()


async def async_decrypt(hass: HomeAssistant, token: str) -> str:
    key = await _async_key(hass)
    try:
        return Fernet(key).decrypt(token.encode()).decode()
    except (InvalidToken, TypeError, ValueError):
        raise SecretError("Mot de passe enregistré illisible") from None


async def async_remove_key(hass: HomeAssistant) -> None:
    await _store(hass).async_remove()
