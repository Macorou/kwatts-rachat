"""Constantes de l'intégration."""

from datetime import timedelta

DOMAIN = "kwatts_rachat"
# Les chiffres de kWatts changent au plus une fois par jour.
UPDATE_INTERVAL = timedelta(hours=6)
