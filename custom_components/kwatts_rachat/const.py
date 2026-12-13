"""Constantes de l'intégration."""

from datetime import timedelta

DOMAIN = "kwatts_rachat"
CONF_PASSWORD_ENCRYPTED = "password_encrypted"
# Les chiffres de kWatts changent au plus une fois par jour.
UPDATE_INTERVAL = timedelta(hours=6)
