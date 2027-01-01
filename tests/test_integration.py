"""L'intégration dans un Home Assistant de test : interface, capteurs, erreurs."""

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.kwatts_rachat.api import (
    KWattsAuthError,
    KWattsClient,
    KWattsConnectionError,
)
from tests.fake_kwatts import FakeCall

DOMAIN = "kwatts_rachat"
CREDENTIALS = {"email": "A@Example.test", "password": "secret-de-test"}


@pytest.fixture(autouse=True)
def _enable(enable_custom_integrations, freezer):
    freezer.move_to("2026-12-13 12:00:00")


class Server:
    """Compte kWatts simulé ; `error` fait échouer la connexion et les requêtes."""

    def __init__(self):
        self.error = None
        self.passwords = []
        self.call = FakeCall()


@pytest.fixture
def server(monkeypatch):
    fake = Server()

    async def login(client):
        fake.passwords.append(client._password)
        if fake.error:
            raise fake.error

    async def call(client, path, body=None):
        if fake.error:
            raise fake.error
        return await fake.call(path, body)

    monkeypatch.setattr(KWattsClient, "login", login)
    monkeypatch.setattr(KWattsClient, "call", call)
    return fake


async def start_flow(hass):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )


def add_entry(hass):
    entry = MockConfigEntry(domain=DOMAIN, unique_id="a@example.test", data=CREDENTIALS)
    entry.add_to_hass(hass)
    return entry


async def setup(hass):
    entry = add_entry(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_config_flow_creates_the_entry(hass, server):
    form = await start_flow(hass)
    assert form["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(form["flow_id"], CREDENTIALS)
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["email"] == CREDENTIALS["email"]
    assert "secret-de-test" not in str(dict(result["data"]))
    assert result["result"].unique_id == "a@example.test"


@pytest.mark.parametrize(
    ("error", "code"),
    [(KWattsAuthError(), "invalid_auth"), (KWattsConnectionError(), "cannot_connect")],
)
async def test_config_flow_shows_the_error(hass, server, error, code):
    server.error = error
    form = await start_flow(hass)
    result = await hass.config_entries.flow.async_configure(form["flow_id"], CREDENTIALS)
    assert result["errors"] == {"base": code}


async def test_same_account_cannot_be_added_twice(hass, server):
    await setup(hass)
    form = await start_flow(hass)
    result = await hass.config_entries.flow.async_configure(form["flow_id"], CREDENTIALS)
    assert result["reason"] == "already_configured"


async def test_sensors_show_the_account_values(hass, server):
    await setup(hass)

    def state(key):
        return hass.states.get(f"sensor.kwatts_rachat_{key}")

    assert float(state("solde").state) == 0
    assert float(state("reserve").state) == 50
    assert float(state("vente_mois_energie").state) == pytest.approx(12.5)
    assert float(state("vente_mois_gains").state) == pytest.approx(3.5)
    assert float(state("vente_mois_prix_moyen").state) == 28.0
    assert state("vente_precedent_prix_moyen").state == "unknown"
    assert state("donnees_enedis_jusquau").state == "2026-12-07"
    assert float(state("prevision_annuelle").state) == pytest.approx(520.25)
    assert state("contrat").state.endswith("au PRE+")
    assert state("contrat").attributes["commission_kwatts"] == 25.0
    assert state("protect_fin").state == "2027-03-31"
    assert float(state("vente_annee_gains").state) == pytest.approx(3.5)
    assert float(state("vente_annee_energie").state) == pytest.approx(12.5)
    assert state("vente_annee_gains").attributes["annee"] == 2026
    assert state("vente_mois_gains").attributes["mois"] == "2026-12"
    assert state("vente_precedent_gains").attributes["mois"] == "2026-11"


async def test_no_entity_collides_with_the_other_kwatts_integration(hass, server):
    await setup(hass)
    ids = hass.states.async_entity_ids("sensor")
    assert len(ids) == 24
    assert all(i.startswith("sensor.kwatts_rachat_") for i in ids)


async def test_refused_password_asks_to_type_it_again(hass, server):
    server.error = KWattsAuthError()
    entry = await setup(hass)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert flows[0]["context"]["source"] == "reauth"

    server.error = None
    result = await hass.config_entries.flow.async_configure(
        flows[0]["flow_id"], {"password": "nouveau-secret"}
    )
    await hass.async_block_till_done()
    assert result["reason"] == "reauth_successful"
    assert "nouveau-secret" not in str(dict(entry.data))
    assert server.passwords[-1] == "nouveau-secret"


async def test_outage_retries_later(hass, server):
    server.error = KWattsConnectionError()
    entry = await setup(hass)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_unload(hass, server):
    entry = await setup(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_password_is_not_logged(hass, server, caplog):
    server.error = KWattsConnectionError("kWatts injoignable")
    await setup(hass)
    assert "secret-de-test" not in caplog.text


async def test_password_saved_by_version_1_gets_encrypted(hass, server, hass_storage):
    entry = await setup(hass)  # entrée au format 0.1.0 : mot de passe en clair
    assert entry.state is ConfigEntryState.LOADED
    assert entry.version == 2
    assert "password" not in entry.data
    assert "secret-de-test" not in str(dict(entry.data))
    assert hass_storage["kwatts_rachat.key"]["data"]["key"]
    assert server.passwords == [] or server.passwords[-1] == "secret-de-test"


async def test_client_receives_the_decrypted_password(hass, server, monkeypatch):
    received = []
    original = KWattsClient.__init__

    def init(client, session, email, password):
        received.append(password)
        original(client, session, email, password)

    monkeypatch.setattr(KWattsClient, "__init__", init)
    entry = await setup(hass)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert received == ["secret-de-test", "secret-de-test"]


async def test_lost_key_asks_for_the_password_again(hass, server, hass_storage):
    entry = await setup(hass)
    await hass.config_entries.async_unload(entry.entry_id)
    hass_storage["kwatts_rachat.key"]["data"]["key"] = "clé abîmée"
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert flows[0]["context"]["source"] == "reauth"
    await hass.config_entries.flow.async_configure(
        flows[0]["flow_id"], {"password": "secret-de-test"}
    )
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED


async def test_removing_the_integration_removes_the_key(hass, server, hass_storage):
    entry = await setup(hass)
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert "kwatts_rachat.key" not in hass_storage


async def test_overall_total_survives_new_year_without_reset(hass, server, freezer):
    freezer.move_to("2027-01-01 12:00:00")
    await setup(hass)
    total = hass.states.get("sensor.kwatts_rachat_vente_totale_energie")
    assert float(total.state) == pytest.approx(12.5)
    assert total.attributes["state_class"] == "total"
    assert "last_reset" not in total.attributes
    assert str(total.attributes["depuis"]) == "2026-01-15"
    gains = hass.states.get("sensor.kwatts_rachat_vente_totale_gains")
    assert float(gains.state) == pytest.approx(3.5)
