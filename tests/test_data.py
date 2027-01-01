"""Calcul des valeurs à partir des réponses kWatts."""

from datetime import date

import pytest

from custom_components.kwatts_rachat.data import collect
from tests.fake_kwatts import PDL_PROD, FakeCall, responses


async def values(data=None, today=date(2026, 12, 13)):
    return await collect(FakeCall(data), today)


async def test_account_balances():
    result = await values()
    assert result["solde"] == 0
    assert result["disponible"] == 0
    assert result["reserve"] == 50
    assert result["reserve_constituee"] == 30


async def test_current_month_sales_match_the_market_place_page():
    result = await values()
    assert result["vente_mois_energie"] == pytest.approx(12.5)
    assert result["vente_mois_gains"] == pytest.approx(3.5)
    assert result["vente_mois_prix_moyen"] == 28.0
    assert result["vente_mois_effet_protect"] == 0


async def test_month_without_sales_has_no_average_price():
    result = await values()
    assert result["vente_precedent_energie"] == 0
    assert result["vente_precedent_prix_moyen"] is None


async def test_protect_guarantee_replaces_the_negative_gain():
    data = responses()
    data["sales2/listOfPdlMonth/|2026-12"] = [
        {"pdlId": PDL_PROD, "energy": 10, "financial": -4.0, "financialWithGaranty": 0}
    ]
    result = await values(data)
    assert result["vente_mois_gains"] == 0
    assert result["vente_mois_effet_protect"] == 4.0


async def test_enedis_date_is_shown_like_the_site():
    assert (await values())["donnees_enedis_jusquau"] == date(2026, 12, 7)


async def test_incomplete_enedis_data_gives_unknown_not_zero():
    data = responses()
    data["sales2/listOfPdlMonth/|2026-12"] = {"message": "profiled data is not complete"}
    data["sales2/listOfPdl15min/"] = {"message": "profiled data is not complete"}
    result = await values(data)
    assert result["vente_mois_energie"] is None
    assert result["vente_mois_gains"] is None
    assert result["donnees_enedis_jusquau"] is None


async def test_dashboard_estimate():
    result = await values()
    assert result["estimation_mois_energie"] == pytest.approx(20.5)
    assert result["estimation_mois_gains"] == pytest.approx(5.25)


async def test_year_forecast_and_realised():
    result = await values()
    assert result["prevision_annuelle"] == pytest.approx(520.25)
    assert result["realise_annee"] == 0


async def test_last_published_market_price():
    result = await values()
    assert result["prix_pre_positif"] == pytest.approx(190.5)
    assert result["prix_pre_positif_mois"] == "2026-11"


async def test_contract_and_protect():
    result = await values()
    assert result["contrat"] == "Contrat de test au PRE+"
    assert result["contrat_commission"] == 25.0
    assert result["contrat_duree_mois"] == 12
    assert result["contrat_signe_le"] == date(2026, 1, 10)
    assert result["mise_en_service"] == date(2026, 1, 15)
    assert result["protect_fin"] == date(2027, 3, 31)
    assert result["protect_cout_mensuel"] == 4


async def test_previous_month_of_january_is_december_of_the_year_before():
    call = FakeCall()
    call.data["sales2/listOfPdlMonth/|2027-01"] = []
    await collect(call, date(2027, 1, 5))
    months = [b["month"] for p, b in call.requests if p == "sales2/listOfPdlMonth/"]
    assert months[:2] == ["2027-01", "2026-12"]


async def test_no_producer_meter_is_an_error():
    data = responses()
    data["pdl/list/"] = {"STATUS": "Success", "PDLS": []}
    with pytest.raises(ValueError):
        await values(data)


async def test_one_failing_optional_request_leaves_the_rest():
    data = responses()
    data["account/salesOfYearByPdl/"] = None
    data["market/monthlyPrices/"] = {"STATUS": "Failed"}
    result = await values(data)
    assert result["realise_annee"] is None
    assert result["prix_pre_positif"] is None
    assert result["solde"] == 0


def month_row(energy, gains):
    return [
        {"pdlId": PDL_PROD, "energy": energy, "financial": gains, "financialWithGaranty": gains}
    ]


def asked_months(call):
    return sorted(b["month"] for p, b in call.requests if p == "sales2/listOfPdlMonth/")


async def test_year_total_adds_every_month_of_the_year():
    data = responses()
    data["sales2/listOfPdlMonth/|2026-03"] = month_row(10, 2.0)
    result = await values(data)
    assert result["vente_annee_energie"] == pytest.approx(22.5)
    assert result["vente_annee_gains"] == pytest.approx(5.5)
    assert result["annee"] == 2026


async def test_year_total_starts_when_the_meter_was_put_in_service():
    data = responses()
    data["pdl/list/"]["PDLS"][0]["DATE_MISE_EN_SERVICE"] = "2026-10-05"
    call = FakeCall(data)
    await collect(call, date(2026, 12, 13))
    assert asked_months(call) == ["2026-10", "2026-11", "2026-12"]


async def test_old_meter_is_counted_from_january_only():
    data = responses()
    data["pdl/list/"]["PDLS"][0]["DATE_MISE_EN_SERVICE"] = "2023-08-15"
    data["sales2/listOfPdlMonth/|2025-12"] = month_row(10, 2.0)
    data["sales2/listOfPdlMonth/|2026-01"] = month_row(5, 1.0)
    result = await values(data, date(2026, 2, 3))
    assert result["vente_annee_energie"] == pytest.approx(5)
    assert result["vente_annee_gains"] == pytest.approx(1.0)


async def test_current_month_without_enedis_data_keeps_the_year_total():
    data = responses()
    data["sales2/listOfPdlMonth/|2026-03"] = month_row(10, 2.0)
    data["sales2/listOfPdlMonth/|2026-12"] = {"message": "profiled data is not complete"}
    result = await values(data)
    assert result["vente_annee_gains"] == pytest.approx(2.0)


async def test_missing_past_month_gives_an_unknown_total():
    data = responses()
    data["sales2/listOfPdlMonth/|2026-03"] = {"message": "profiled data is not complete"}
    result = await values(data)
    assert result["vente_annee_gains"] is None
    assert result["vente_annee_energie"] is None


async def test_overall_total_is_not_reset_on_new_year():
    result = await values(today=date(2027, 1, 1))
    assert result["vente_annee_energie"] == 0
    assert result["vente_totale_energie"] == pytest.approx(12.5)
    assert result["vente_totale_gains"] == pytest.approx(3.5)
    assert result["vente_totale_depuis"] == date(2026, 1, 15)


async def test_overall_total_covers_several_years():
    data = responses()
    data["pdl/list/"]["PDLS"][0]["DATE_MISE_EN_SERVICE"] = "2024-11-20"
    data["sales2/listOfPdlMonth/|2024-11"] = month_row(10, 2.0)
    data["sales2/listOfPdlMonth/|2025-07"] = month_row(20, 3.0)
    result = await values(data)
    assert result["vente_totale_energie"] == pytest.approx(42.5)
    assert result["vente_totale_gains"] == pytest.approx(8.5)


async def test_overall_total_is_unknown_without_a_service_date():
    data = responses()
    del data["pdl/list/"]["PDLS"][0]["DATE_MISE_EN_SERVICE"]
    result = await values(data)
    assert result["vente_totale_gains"] is None
    assert result["vente_annee_gains"] == pytest.approx(3.5)


async def test_missing_month_of_a_past_year_gives_an_unknown_overall_total():
    data = responses()
    data["pdl/list/"]["PDLS"][0]["DATE_MISE_EN_SERVICE"] = "2025-06-01"
    data["sales2/listOfPdlMonth/|2025-07"] = {"message": "profiled data is not complete"}
    result = await values(data)
    assert result["vente_totale_gains"] is None
    assert result["vente_annee_gains"] == pytest.approx(3.5)


async def test_past_years_are_read_once_except_last_month():
    data = responses()
    data["pdl/list/"]["PDLS"][0]["DATE_MISE_EN_SERVICE"] = "2026-09-01"
    data["sales2/listOfPdlMonth/|2026-11"] = {"message": "profiled data is not complete"}
    archive = {}
    await collect(FakeCall(data), date(2027, 1, 5), archive)
    call = FakeCall(data)
    data["sales2/listOfPdlMonth/|2026-11"] = month_row(10, 2.0)
    result = await collect(call, date(2027, 1, 5), archive)
    # Novembre, incomplet la première fois, est redemandé.
    assert asked_months(call) == ["2026-11", "2026-12", "2027-01"]
    assert result["vente_totale_gains"] == pytest.approx(5.5)
