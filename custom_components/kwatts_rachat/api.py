"""Client en lecture seule du compte kWatts (API interne de apps.kwatts.fr)."""

from __future__ import annotations

import asyncio

import aiohttp

BASE_URL = "https://apps.kwatts.fr/api_front/"
USER_AGENT = "HomeAssistant"
TIMEOUT = aiohttp.ClientTimeout(total=90)

# Seules ces requêtes peuvent partir : elles ne font que lire.
READ_PATHS = frozenset(
    {
        "pdl/list/",
        "account/globalInfos/",
        "account/salesOfYearByPdl/",
        "contract/list/",
        "kwattsProtect/pdl/getGarantyStatusForMonth/",
        "listOfPdl/loadMonthDataNew/",
        "market/monthlyPrices/",
        "sales2/annualPrevision15min/",
        "sales2/listOfPdl15min/",
        "sales2/listOfPdlMonth/",
    }
)


class KWattsError(Exception):
    """Réponse inexploitable de kWatts."""


class KWattsAuthError(KWattsError):
    """E-mail ou mot de passe refusé."""


class KWattsConnectionError(KWattsError):
    """kWatts injoignable ou surchargé."""


class KWattsClient:
    """Se connecte, garde le jeton en mémoire et le renouvelle quand il expire."""

    def __init__(self, session, email: str, password: str) -> None:
        self._session = session
        self._email = email
        self._password = password
        self._token: str | None = None

    async def _post(self, path: str, body: dict, headers: dict) -> tuple[int, object]:
        try:
            async with self._session.post(
                BASE_URL + path, json=body, headers=headers, timeout=TIMEOUT
            ) as response:
                status = response.status
                if status == 429 or status >= 500:
                    raise KWattsConnectionError(f"kWatts a répondu {status} ({path})")
                if status in (401, 403):
                    return status, None
                if status >= 400:
                    raise KWattsError(f"kWatts a répondu {status} ({path})")
                return status, await response.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise KWattsConnectionError(
                f"kWatts injoignable ({path}) : {type(err).__name__}"
            ) from None
        except ValueError:
            raise KWattsError(f"Réponse illisible de kWatts ({path})") from None

    async def login(self) -> None:
        self._token = None
        _, data = await self._post(
            "login/",
            {"email": self._email, "password": self._password, "userAgent": USER_AGENT},
            {},
        )
        if (
            not isinstance(data, dict)
            or data.get("STATUS") != "Success"
            or not data.get("SESSION_TOKEN")
        ):
            raise KWattsAuthError("Connexion refusée par kWatts")
        self._token = data["SESSION_TOKEN"]

    async def call(self, path: str, body: dict | None = None):
        if path not in READ_PATHS:
            raise ValueError(f"Requête non autorisée : {path}")
        if self._token is None:
            await self.login()
        for attempt in (1, 2):
            status, data = await self._post(
                path, body or {}, {"Authorization": f"Bearer {self._token}"}
            )
            if status not in (401, 403):
                return data
            if attempt == 1:
                await self.login()
        raise KWattsError(f"Accès refusé après reconnexion ({path})")
