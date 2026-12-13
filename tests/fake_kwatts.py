"""Faux serveur kWatts : formes des réponses réelles, toutes les valeurs inventées."""

PDL_PROD = "P_00000000000000"
PDL_CONSO = "C_00000000000000"


def responses():
    """Réponse de chaque chemin ; les clés à mois utilisent « chemin|AAAA-MM »."""
    return {
        "pdl/list/": {
            "STATUS": "Success",
            "PDLS": [
                {
                    "USAGE_POINT_ID": PDL_PROD,
                    "TYPE": "1",
                    "CONTRACT_SIGNED_DATE": "1768046400",
                    "DATE_MISE_EN_SERVICE": "2026-01-15",
                },
                {"USAGE_POINT_ID": PDL_CONSO, "TYPE": "2"},
            ],
        },
        "account/globalInfos/": {
            "STATUS": "Success",
            "DATA": {
                "CASH_RESERVE": "50",
                "GLOBAL_BALANCE": 0,
                "AVAILABLE_BALANCE": 0,
                "AMOUNT_TO_COMPLETE_RESERVE": "20",
                "LIQUID_BALANCE": 0,
            },
        },
        # Mois sans autre réponse : aucune vente.
        "sales2/listOfPdlMonth/": [],
        "sales2/listOfPdlMonth/|2026-12": [
            {
                "pdlId": PDL_PROD,
                "energy": 12.5,
                "financial": 3.5,
                "financialWithGaranty": 3.5,
            }
        ],
        "sales2/listOfPdlMonth/|2026-11": [
            {"pdlId": PDL_PROD, "energy": 0, "financial": 0, "financialWithGaranty": 0}
        ],
        "kwattsProtect/pdl/getGarantyStatusForMonth/": {
            "message": "ok",
            "data": {
                "isThisMonthWithGaranty": True,
                "endDateOfContract": "2027-03-31",
                "payment": {"type": "monthly", "amount": 4},
            },
        },
        "sales2/listOfPdl15min/": {
            "data": [],
            "lastDayProfileFactor": {PDL_PROD: "2026-12-08"},
        },
        "listOfPdl/loadMonthDataNew/": {
            "producers": [
                {
                    "pdlId": PDL_PROD,
                    "energy": 20.5,
                    "financial": 5.25,
                    "financialWithGaranty": 5.25,
                }
            ],
            "consumers": [],
        },
        "sales2/annualPrevision15min/": {PDL_PROD: 520.25},
        "account/salesOfYearByPdl/": {},
        "market/monthlyPrices/": [
            {"time": "2026-10", "pre_positive": 150.25, "pre_negative": 160.0},
            {"time": "2026-11", "pre_positive": 190.5, "pre_negative": 200.0},
        ],
        "contract/list/": {
            "STATUS": "Success",
            "DATA": [
                {
                    "NAME": "Contrat de test au PRE+",
                    "DURATION": "12",
                    "INFO_LINKED": [
                        {"NAME": "Production valorisée", "RATE": None},
                        {"NAME": "Commission kWatts sur la production", "RATE": "25.00"},
                        {
                            "NAME": "Réserve de 10€ par kVa",
                            "AMOUNT_BY_UNIT": "10.00",
                            "BASE_CALCULATION": "kwc",
                        },
                    ],
                }
            ],
        },
    }


class FakeCall:
    """Remplace KWattsClient.call ; garde la liste des requêtes faites."""

    def __init__(self, data=None):
        self.data = data if data is not None else responses()
        self.requests = []

    async def __call__(self, path, body=None):
        body = body or {}
        self.requests.append((path, body))
        key = f"{path}|{body.get('month')}"
        return self.data[key] if key in self.data else self.data[path]
