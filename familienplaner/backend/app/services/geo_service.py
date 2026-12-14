"""Geocoding über OpenStreetMap/Nominatim und Umkreisberechnung.

Nominatim-Nutzungsregeln: höchstens 1 Anfrage pro Sekunde, eindeutiger User-Agent, Ergebnisse
zwischenspeichern. Ergebnisse landen dauerhaft in der Tabelle ``geocodecache``. Nicht gefundene
Adressen werden für die Laufzeit gemerkt und nicht erneut angefragt.

Vorschläge beim Tippen (Autovervollständigung) kommen von Photon (komoot), weil Nominatim das
ausdrücklich untersagt. Ausgewählte Vorschläge werden mit ihren Koordinaten in ``geocodecache``
übernommen, damit die spätere Suche nach genau diesem Text keinen weiteren Dienst braucht.
"""
import asyncio
import logging
import math
import time
from collections import OrderedDict
from dataclasses import dataclass

import httpx
from sqlmodel import Session

from app import __version__
from app.domain.models import GeocodeCache
from app.providers.activities.base import GeoPoint

log = logging.getLogger(__name__)
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
PHOTON_URL = "https://photon.komoot.io/api/"
_USER_AGENT = f"Familienplaner/{__version__} (selbst gehostet)"
_PLACE_TYPES = {"city", "district", "locality", "county", "state", "country"}


@dataclass
class Suggestion:
    label: str
    lat: float
    lon: float
    kind: str          # address | place | poi


def photon_label(p: dict) -> str:
    """Lesbare Adresse aus Photon-Eigenschaften, z. B. „Flughafen München, Nordallee 25, 85356 München“."""
    name = p.get("name")
    street = " ".join(x for x in (p.get("street"), p.get("housenumber")) if x)
    city = p.get("city") or p.get("locality") or p.get("district")
    parts: list[str] = []
    for part in (name, street, " ".join(x for x in (p.get("postcode"), city) if x and x != name)):
        if part and part not in parts:
            parts.append(part)
    if len(parts) == 1:   # nur ein Ortsname: Bundesland zur Unterscheidung
        parts.append(p.get("state") or p.get("country") or "")
    if p.get("countrycode", "DE").upper() != "DE" and p.get("country"):
        parts.append(p["country"])
    return ", ".join(x for x in parts if x)


def distance_km(a: GeoPoint, b: GeoPoint) -> float:
    """Haversine-Distanz in km."""
    r = 6371.0
    p1, p2 = math.radians(a.lat), math.radians(b.lat)
    dp, dl = p2 - p1, math.radians(b.lon - a.lon)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def normalize_query(text: str) -> str:
    return " ".join(text.lower().replace("\n", " ").split())[:250]


class GeoService:
    def __init__(self, countrycodes: str = "de,at,ch", url: str = NOMINATIM_URL, min_interval: float = 1.1) -> None:
        self.countrycodes = countrycodes
        self.url = url
        self.min_interval = min_interval
        self._lock = asyncio.Lock()
        self._last = 0.0
        self._misses: set[str] = set()
        self.photon_url = PHOTON_URL
        self._suggest_cache: OrderedDict[tuple, tuple[float, list[Suggestion]]] = OrderedDict()
        self._hints: OrderedDict[str, GeoPoint] = OrderedDict()   # angebotene Vorschläge → Koordinaten

    async def geocode(self, session: Session, http: httpx.AsyncClient, query: str) -> GeoPoint | None:
        key = normalize_query(query)
        if len(key) < 3 or key in self._misses:
            return None
        cached = session.get(GeocodeCache, key)
        if cached:
            return GeoPoint(cached.lat, cached.lon)
        hint = self._hints.get(key)
        if hint:
            session.add(GeocodeCache(query=key, lat=hint.lat, lon=hint.lon))
            session.commit()
            return hint
        async with self._lock:
            wait = self.min_interval - (time.monotonic() - self._last)
            if wait > 0:
                await asyncio.sleep(wait)
            try:
                resp = await http.get(self.url, params={
                    "q": query, "format": "jsonv2", "limit": 1, "countrycodes": self.countrycodes,
                }, headers={"User-Agent": _USER_AGENT, "Accept-Language": "de"})
            finally:
                self._last = time.monotonic()
        if resp.status_code != 200:
            log.warning("Geocoding fehlgeschlagen (HTTP %s) für %r", resp.status_code, query)
            return None
        data = resp.json()
        if not data:
            self._misses.add(key)
            return None
        point = GeoPoint(float(data[0]["lat"]), float(data[0]["lon"]))
        session.add(GeocodeCache(query=key, lat=point.lat, lon=point.lon))
        session.commit()
        return point

    async def suggest(self, http: httpx.AsyncClient, query: str, near: GeoPoint | None = None,
                      limit: int = 6) -> list[Suggestion]:
        """Adressvorschläge beim Tippen (Photon), bevorzugt in der Nähe von ``near``."""
        text = " ".join(query.split())[:200]
        if len(text) < 3:
            return []
        key = (text.lower(), round(near.lat, 2) if near else None, round(near.lon, 2) if near else None, limit)
        cached = self._suggest_cache.get(key)
        if cached and time.monotonic() - cached[0] < 600:
            return cached[1]
        params: dict = {"q": text, "limit": limit * 2, "lang": "de"}
        if near:
            params.update(lat=near.lat, lon=near.lon)
        try:
            resp = await http.get(self.photon_url, params=params, headers={"User-Agent": _USER_AGENT})
        except httpx.HTTPError as exc:
            log.warning("Adressvorschläge nicht verfügbar: %s", exc)
            return []
        if resp.status_code != 200:
            log.warning("Adressvorschläge fehlgeschlagen (HTTP %s)", resp.status_code)
            return []
        allowed = {c.strip().upper() for c in self.countrycodes.split(",") if c.strip()}
        results: list[Suggestion] = []
        for feature in resp.json().get("features", []):
            props = feature.get("properties", {})
            if allowed and props.get("countrycode", "").upper() not in allowed:
                continue
            label = photon_label(props)
            if not label or any(r.label == label for r in results):
                continue
            lon, lat = feature["geometry"]["coordinates"][:2]
            kind = ("place" if props.get("type") in _PLACE_TYPES
                    else "address" if props.get("type") == "street" or not props.get("name") else "poi")
            results.append(Suggestion(label, float(lat), float(lon), kind))
            if len(results) >= limit:
                break
        for r in results:
            self._hints[normalize_query(r.label)] = GeoPoint(r.lat, r.lon)
        while len(self._hints) > 2000:
            self._hints.popitem(last=False)
        self._suggest_cache[key] = (time.monotonic(), results)
        while len(self._suggest_cache) > 300:
            self._suggest_cache.popitem(last=False)
        return results
