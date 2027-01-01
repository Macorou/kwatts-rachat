"""Requêtes à faire et calcul des valeurs affichées sur le compte kWatts.

Une valeur à None signifie « kWatts ne la donne pas », jamais zéro.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone


def _number(value) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _day(value) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _total(rows, key: str) -> float | None:
    numbers = [_number(row.get(key)) for row in rows]
    if any(n is None for n in numbers):
        return None
    return sum(numbers)


def _sum_values(data) -> float | None:
    """Somme d'une réponse {compteur: montant} ; {} vaut zéro."""
    if not isinstance(data, dict):
        return None
    numbers = [_number(v) for v in data.values()]
    if any(n is None for n in numbers):
        return None
    return sum(numbers)


async def _protect(call, meter: str, month: str) -> dict:
    reply = await call(
        "kwattsProtect/pdl/getGarantyStatusForMonth/",
        {"usagePointId": meter, "month": month},
    )
    if isinstance(reply, dict) and reply.get("message") == "ok":
        return reply.get("data") or {}
    return {}


async def _month_sales(call, producers: list, month: str) -> tuple[dict, dict]:
    """Chiffres de « Ma place de marché » pour un mois (calculés avec Enedis)."""
    rows = await call(
        "sales2/listOfPdlMonth/",
        {"listOfPdl": producers, "month": month, "isHeadgingFU": True},
    )
    protections = {}
    for meter in producers:
        meter_id = meter["USAGE_POINT_ID"]
        protections[meter_id] = await _protect(call, meter_id, month)

    result = {"energie": None, "gains": None, "prix_moyen": None, "effet_protect": None}
    if not isinstance(rows, list):
        return result, protections

    energy = _total(rows, "energy")
    gains, effect = 0.0, 0.0
    for row in rows:
        raw = _number(row.get("financial"))
        guaranteed = protections.get(row.get("pdlId"), {}).get("isThisMonthWithGaranty")
        final = _number(row.get("financialWithGaranty")) if guaranteed else raw
        if raw is None or final is None:
            return result, protections
        gains += final
        effect += final - raw

    result.update(energie=energy, gains=gains, effet_protect=round(effect, 4))
    if energy:
        result["prix_moyen"] = round(gains / energy * 100, 2)
    return result, protections


def _service_start(producers: list) -> date | None:
    """Première mise en service ; None si une date manque."""
    starts = [_day(m.get("DATE_MISE_EN_SERVICE")) for m in producers]
    return min(starts) if all(starts) else None


async def _sales_since(
    call, producers: list, start: date, today: date, known: dict
) -> dict:
    """Total vendu du mois de `start` au mois en cours.

    `known` évite de redemander les mois déjà lus et reçoit les nouveaux. Le mois
    en cours sans données Enedis compte pour zéro ; un mois passé manquant rend le
    total inconnu.
    """
    energy, gains = 0.0, 0.0
    current = today.strftime("%Y-%m")
    day = start.replace(day=1)
    while day <= today:
        month = day.strftime("%Y-%m")
        day = (day + timedelta(days=32)).replace(day=1)
        if month not in known:
            known[month], _ = await _month_sales(call, producers, month)
        sales = known[month]
        if sales["energie"] is None or sales["gains"] is None:
            if month == current:
                continue
            return {"energie": None, "gains": None}
        energy += sales["energie"]
        gains += sales["gains"]
    return {"energie": energy, "gains": gains}


async def collect(call, today: date, archive: dict | None = None) -> dict:
    """Interroge kWatts via `call(chemin, corps)` et renvoie toutes les valeurs.

    `archive` garde d'un appel à l'autre les mois des années passées, pour ne pas
    les redemander à chaque actualisation.
    """
    archive = {} if archive is None else archive
    meters_reply = await call("pdl/list/", {"active": 1})
    meters = meters_reply.get("PDLS") if isinstance(meters_reply, dict) else None
    producers = [m for m in meters or [] if str(m.get("TYPE")) == "1"]
    if not producers:
        raise ValueError("Aucun compteur producteur sur ce compte kWatts")

    month = today.strftime("%Y-%m")
    first = today.replace(day=1)
    previous = (first - timedelta(days=1)).strftime("%Y-%m")
    last = (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    result: dict = {"mois": month, "mois_precedent": previous}

    # Soldes (« Mes gains »)
    account = await call("account/globalInfos/", {})
    account = account.get("DATA") if isinstance(account, dict) else None
    account = account or {}
    reserve = _number(account.get("CASH_RESERVE"))
    missing = _number(account.get("AMOUNT_TO_COMPLETE_RESERVE"))
    result["solde"] = _number(account.get("GLOBAL_BALANCE"))
    result["disponible"] = _number(account.get("LIQUID_BALANCE"))
    result["reserve"] = reserve
    result["reserve_constituee"] = (
        None if reserve is None or missing is None else reserve - missing
    )

    # Ventes réelles (« Ma place de marché »)
    current_sales, protections = await _month_sales(call, producers, month)
    previous_sales, _ = await _month_sales(call, producers, previous)
    for key, value in current_sales.items():
        result[f"vente_mois_{key}"] = value
    for key, value in previous_sales.items():
        result[f"vente_precedent_{key}"] = value

    known = {**archive, month: current_sales, previous: previous_sales}
    service = _service_start(producers)
    january = today.replace(month=1, day=1)
    year = await _sales_since(
        call, producers, max(january, service or january), today, known
    )
    result["annee"] = today.year
    result["vente_annee_energie"] = year["energie"]
    result["vente_annee_gains"] = year["gains"]

    # Cumul depuis la mise en service, jamais remis à zéro
    total = {"energie": None, "gains": None}
    if service:
        total = await _sales_since(call, producers, service, today, known)
    result["vente_totale_energie"] = total["energie"]
    result["vente_totale_gains"] = total["gains"]
    result["vente_totale_depuis"] = service
    # Le mois précédent peut encore être complété par Enedis : pas archivé.
    archive.update(
        (key, sales)
        for key, sales in known.items()
        if key < january.strftime("%Y-%m")
        and key != previous
        and None not in (sales["energie"], sales["gains"])
    )

    # Date des derniers coefficients Enedis (le site affiche la veille)
    detail = await call(
        "sales2/listOfPdl15min/",
        {
            "listOfPdl": producers,
            "startDate": first.isoformat(),
            "endDate": last.isoformat(),
            "isHeadgingFU": True,
        },
    )
    factors = detail.get("lastDayProfileFactor") if isinstance(detail, dict) else None
    days = [d for d in map(_day, (factors or {}).values()) if d]
    result["donnees_enedis_jusquau"] = min(days) - timedelta(days=1) if days else None

    # Estimation du tableau de bord
    estimate = await call(
        "listOfPdl/loadMonthDataNew/", {"listOfPdl": meters, "month": month}
    )
    rows = estimate.get("producers") if isinstance(estimate, dict) else None
    result["estimation_mois_energie"] = None if rows is None else _total(rows, "energy")
    if rows is None:
        result["estimation_mois_gains"] = None
    else:
        key = (
            "financialWithGaranty"
            if any(p.get("isThisMonthWithGaranty") for p in protections.values())
            else "financial"
        )
        result["estimation_mois_gains"] = _total(rows, key)

    # Année
    forecast = await call(
        "sales2/annualPrevision15min/", {"listOfPdl": producers, "year": str(today.year)}
    )
    result["prevision_annuelle"] = _sum_values(forecast) if forecast else None
    result["realise_annee"] = _sum_values(
        await call("account/salesOfYearByPdl/", {"year": str(today.year)})
    )

    # Dernier prix de marché publié (écart positif, €/MWh)
    start = (first - timedelta(days=100)).strftime("%Y-%m")
    prices = await call("market/monthlyPrices/", {"startMonth": start, "endMonth": month})
    last_price = prices[-1] if isinstance(prices, list) and prices else {}
    result["prix_pre_positif"] = _number(last_price.get("pre_positive"))
    result["prix_pre_positif_mois"] = last_price.get("time")

    # Contrat
    meter = next(
        (m for m in producers if str(m.get("CONTRACT_SIGNED")) == "1"), producers[0]
    )
    contracts = await call("contract/list/", {"usagePointId": meter["USAGE_POINT_ID"]})
    contracts = contracts.get("DATA") if isinstance(contracts, dict) else None
    contract = contracts[0] if contracts else {}
    result["contrat"] = contract.get("NAME")
    result["contrat_duree_mois"] = (
        int(contract["DURATION"]) if _number(contract.get("DURATION")) else None
    )
    result["contrat_commission"] = next(
        (
            _number(line.get("RATE"))
            for line in contract.get("INFO_LINKED") or []
            if _number(line.get("RATE")) is not None
        ),
        None,
    )
    signed = _number(meter.get("CONTRACT_SIGNED_DATE"))
    result["contrat_signe_le"] = (
        datetime.fromtimestamp(signed, timezone.utc).date() if signed else None
    )
    result["mise_en_service"] = _day(meter.get("DATE_MISE_EN_SERVICE"))

    # kWatts Protect
    protect = protections.get(meter["USAGE_POINT_ID"], {})
    result["protect_fin"] = _day(protect.get("endDateOfContract"))
    result["protect_cout_mensuel"] = _number((protect.get("payment") or {}).get("amount"))
    result["protect_actif_ce_mois"] = protect.get("isThisMonthWithGaranty")

    return result
