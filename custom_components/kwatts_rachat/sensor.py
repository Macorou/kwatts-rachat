"""Capteurs du compte kWatts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CURRENCY_EURO, UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import KWattsCoordinator


@dataclass(frozen=True, kw_only=True)
class KWattsSensor(SensorEntityDescription):
    # Période remise à zéro : "mois" ou "annee".
    reset: str | None = None
    # Attributs : {nom de l'attribut: clé de la donnée}.
    attributes: dict[str, str] | None = None


def _euro(key: str, **kwargs) -> KWattsSensor:
    kwargs.setdefault("state_class", SensorStateClass.TOTAL)
    return KWattsSensor(
        key=key,
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=CURRENCY_EURO,
        suggested_display_precision=2,
        **kwargs,
    )


def _energy(key: str, **kwargs) -> KWattsSensor:
    return KWattsSensor(
        key=key,
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        **kwargs,
    )


def _month(prefix: str, month_key: str, current: bool) -> list[KWattsSensor]:
    # Un mois clos ne s'additionne pas : pas de statistiques dessus.
    extra = {"attributes": {"mois": month_key}}
    if current:
        extra["reset"] = "mois"
    total = SensorStateClass.TOTAL if current else None
    return [
        _energy(f"{prefix}_energie", state_class=total, **extra),
        _euro(f"{prefix}_gains", state_class=total, **extra),
        KWattsSensor(
            key=f"{prefix}_prix_moyen",
            native_unit_of_measurement="c€/kWh",
            state_class=SensorStateClass.MEASUREMENT if current else None,
            suggested_display_precision=2,
            attributes={"mois": month_key},
        ),
        _euro(f"{prefix}_effet_protect", state_class=total, **extra),
    ]


SENSORS: tuple[KWattsSensor, ...] = (
    _euro("solde"),
    _euro("disponible"),
    _euro("reserve"),
    _euro("reserve_constituee"),
    *_month("vente_mois", "mois", True),
    *_month("vente_precedent", "mois_precedent", False),
    _energy(
        "vente_annee_energie",
        state_class=SensorStateClass.TOTAL,
        reset="annee",
        attributes={"annee": "annee"},
    ),
    _euro("vente_annee_gains", reset="annee", attributes={"annee": "annee"}),
    _energy(
        "vente_totale_energie",
        state_class=SensorStateClass.TOTAL,
        attributes={"depuis": "vente_totale_depuis"},
    ),
    _euro("vente_totale_gains", attributes={"depuis": "vente_totale_depuis"}),
    KWattsSensor(key="donnees_enedis_jusquau", device_class=SensorDeviceClass.DATE),
    _energy(
        "estimation_mois_energie",
        state_class=SensorStateClass.TOTAL,
        reset="mois",
        attributes={"mois": "mois"},
    ),
    _euro("estimation_mois_gains", reset="mois", attributes={"mois": "mois"}),
    _euro("prevision_annuelle", state_class=None),
    _euro("realise_annee", reset="annee"),
    KWattsSensor(
        key="prix_pre_positif",
        native_unit_of_measurement="€/MWh",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        attributes={"mois": "prix_pre_positif_mois"},
    ),
    KWattsSensor(
        key="contrat",
        attributes={
            "commission_kwatts": "contrat_commission",
            "duree_mois": "contrat_duree_mois",
            "signe_le": "contrat_signe_le",
            "mise_en_service": "mise_en_service",
        },
    ),
    KWattsSensor(
        key="protect_fin",
        device_class=SensorDeviceClass.DATE,
        attributes={
            "cout_mensuel": "protect_cout_mensuel",
            "actif_ce_mois": "protect_actif_ce_mois",
        },
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: KWattsCoordinator = entry.runtime_data
    async_add_entities(KWattsEntity(coordinator, entry, d) for d in SENSORS)


class KWattsEntity(CoordinatorEntity[KWattsCoordinator], SensorEntity):
    _attr_has_entity_name = True
    entity_description: KWattsSensor

    def __init__(
        self,
        coordinator: KWattsCoordinator,
        entry: ConfigEntry,
        description: KWattsSensor,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self.entity_id = f"sensor.{DOMAIN}_{description.key}"
        self._attr_translation_key = description.key
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="kWatts Rachat",
            manufacturer="kWatts",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://apps.kwatts.fr",
        )

    @property
    def native_value(self):
        return self.coordinator.data.get(self.entity_description.key)

    @property
    def extra_state_attributes(self):
        names = self.entity_description.attributes
        if not names:
            return None
        return {name: self.coordinator.data.get(key) for name, key in names.items()}

    @property
    def last_reset(self) -> datetime | None:
        reset = self.entity_description.reset
        if reset is None:
            return None
        today = date.fromisoformat(f"{self.coordinator.data['mois']}-01")
        if reset == "annee":
            today = today.replace(month=1)
        return datetime.combine(today, time(), dt_util.get_default_time_zone())
