"""Verkehrs-App: Strecken mit Fahrzeit und aktueller Verkehrslage.

- Mit TomTom-API-Schlüssel (config.yaml ``traffic.tomtom_api_key`` oder Weboberfläche): Live-Verkehr,
  Verzögerung und Staustellen entlang der Strecke.
- Ohne Schlüssel: Strecke und übliche Fahrzeit über OSRM (OpenStreetMap), ohne Verkehrslage.

Gespeicherte Strecken und der (verschlüsselte) Schlüssel liegen in der Tabelle ``setting``.
Ergebnisse werden kurz zwischengespeichert, damit mehrere Geräte das Kontingent nicht aufbrauchen.
"""
import time
import uuid
from datetime import UTC, datetime

import httpx
from sqlmodel import Session

from app.config import Settings
from app.core.security import SecretBox
from app.domain.models import Setting
from app.providers.activities.base import GeoPoint
from app.providers.routing.base import RoutingAuthError, RoutingError, RoutingProvider
from app.providers.routing.osrm import OsrmRouting
from app.providers.routing.tomtom import TomTomRouting
from app.schemas import RouteOut, RouteRequest, SavedRoute, SavedRouteIn, SearchCenter, TrafficConfig
from app.services.errors import DomainError, NotFoundError, ValidationError
from app.services.geo_service import GeoService
from app.services.settings_service import SettingsService

KEY_SETTING = "traffic"
ROUTES_SETTING = "traffic_routes"
MAX_ROUTES = 12

# Kartenkacheln von TomTom (Schlüssel bleibt auf dem Server): Ebene → (URL, Browser-Cache in s)
TILE_LAYERS = {
    "basic": ("https://api.tomtom.com/map/1/tile/basic/main/{z}/{x}/{y}.png", 86400),
    "night": ("https://api.tomtom.com/map/1/tile/basic/night/{z}/{x}/{y}.png", 86400),
    "flow": ("https://api.tomtom.com/traffic/map/4/tile/flow/relative0/{z}/{x}/{y}.png", 60),
    "incidents": ("https://api.tomtom.com/traffic/map/4/tile/incidents/s3/{z}/{x}/{y}.png", 60),
}


class RoutingUnavailable(DomainError):
    status_code = 502


class TrafficService:
    def __init__(self, settings: Settings, box: SecretBox, geo: GeoService,
                 http_transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.settings = settings
        self.box = box
        self.geo = geo
        self.http_transport = http_transport
        self._cache: dict[tuple, tuple[float, RouteOut]] = {}
        self._tile_http: httpx.AsyncClient | None = None

    def http_client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=self.http_transport, timeout=20)

    async def aclose(self) -> None:
        if self._tile_http:
            await self._tile_http.aclose()
            self._tile_http = None

    # --- Kartenkacheln ----------------------------------------------------------------------

    async def tile(self, session: Session, layer: str, z: int, x: int, y: int) -> tuple[bytes, str, int]:
        """Kachel von TomTom holen: (Inhalt, Content-Type, Browser-Cache-Dauer in s)."""
        if layer not in TILE_LAYERS or not 0 <= z <= 22 or not (0 <= x < 2**z and 0 <= y < 2**z):
            raise NotFoundError("Unbekannte Kachel")
        key = self._api_key(session)
        if key is None:
            raise NotFoundError("Für TomTom-Karten ist ein API-Schlüssel nötig")
        url, max_age = TILE_LAYERS[layer]
        if self._tile_http is None:
            self._tile_http = httpx.AsyncClient(transport=self.http_transport, timeout=15)
        try:
            resp = await self._tile_http.get(url.format(z=z, x=x, y=y), params={"key": key[0], "tileSize": 256})
        except httpx.HTTPError as exc:
            raise RoutingUnavailable(f"TomTom nicht erreichbar: {exc}") from exc
        if resp.status_code != 200:
            raise RoutingUnavailable(f"TomTom-Kachel: HTTP {resp.status_code}")
        return resp.content, resp.headers.get("content-type", "image/png"), max_age

    # --- API-Schlüssel ----------------------------------------------------------------------

    def _api_key(self, session: Session) -> tuple[str, str] | None:
        if self.settings.traffic.tomtom_api_key:
            return self.settings.traffic.tomtom_api_key, "config"
        row = session.get(Setting, KEY_SETTING)
        if row and row.value.get("tomtom_api_key"):
            return self.box.decrypt(row.value["tomtom_api_key"].encode()).decode(), "settings"
        return None

    def config(self, session: Session) -> TrafficConfig:
        key = self._api_key(session)
        return TrafficConfig(provider="tomtom" if key else "osrm", key_source=key[1] if key else None)

    def set_api_key(self, session: Session, api_key: str) -> TrafficConfig:
        api_key = api_key.strip()
        row = session.get(Setting, KEY_SETTING) or Setting(key=KEY_SETTING)
        if api_key:
            if len(api_key) < 16 or not api_key.isalnum():
                raise ValidationError("Der TomTom-Schlüssel besteht aus etwa 32 Buchstaben und Ziffern")
            row.value = {"tomtom_api_key": self.box.encrypt(api_key.encode()).decode()}
        else:
            row.value = {}
        session.add(row)
        session.commit()
        self._cache.clear()
        return self.config(session)

    def provider(self, session: Session) -> RoutingProvider:
        key = self._api_key(session)
        return TomTomRouting(key[0]) if key else OsrmRouting()

    # --- Gespeicherte Strecken --------------------------------------------------------------

    def list_routes(self, session: Session) -> list[SavedRoute]:
        row = session.get(Setting, ROUTES_SETTING)
        return [SavedRoute.model_validate(r) for r in (row.value.get("routes", []) if row else [])]

    def _store_routes(self, session: Session, routes: list[SavedRoute]) -> None:
        row = session.get(Setting, ROUTES_SETTING) or Setting(key=ROUTES_SETTING)
        row.value = {"routes": [r.model_dump(mode="json") for r in routes]}
        session.add(row)
        session.commit()

    def create_route(self, session: Session, data: SavedRouteIn) -> SavedRoute:
        routes = self.list_routes(session)
        if len(routes) >= MAX_ROUTES:
            raise ValidationError(f"Höchstens {MAX_ROUTES} Strecken")
        route = SavedRoute(id=uuid.uuid4().hex[:12], **_clean(data).model_dump())
        self._store_routes(session, [*routes, route])
        return route

    def update_route(self, session: Session, route_id: str, data: SavedRouteIn) -> SavedRoute:
        routes = self.list_routes(session)
        for i, r in enumerate(routes):
            if r.id == route_id:
                routes[i] = SavedRoute(id=route_id, **_clean(data).model_dump())
                self._store_routes(session, routes)
                return routes[i]
        raise NotFoundError("Strecke nicht gefunden")

    def delete_route(self, session: Session, route_id: str) -> None:
        routes = self.list_routes(session)
        remaining = [r for r in routes if r.id != route_id]
        if len(remaining) == len(routes):
            raise NotFoundError("Strecke nicht gefunden")
        self._store_routes(session, remaining)

    # --- Routenberechnung -------------------------------------------------------------------

    async def _resolve(self, session: Session, http: httpx.AsyncClient, address: str | None,
                       role: str) -> SearchCenter:
        if not address or not address.strip():
            home = SettingsService(session, self.settings).get().home
            if home.lat is None or home.lon is None:
                raise ValidationError("Kein Wohnort gespeichert – Startadresse angeben oder den Wohnort "
                                      "in den Einstellungen festlegen")
            return SearchCenter(lat=home.lat, lon=home.lon, label=home.address or "Zuhause")
        point = await self.geo.geocode(session, http, address)
        if point is None:
            raise ValidationError(f"{role} „{address.strip()}“ nicht gefunden")
        return SearchCenter(lat=point.lat, lon=point.lon, label=address.strip())

    async def route(self, session: Session, req: RouteRequest) -> RouteOut:
        provider = self.provider(session)
        async with self.http_client() as http:
            origin = await self._resolve(session, http, req.origin, "Start")
            dest = await self._resolve(session, http, req.destination, "Ziel")
            key = (provider.name, round(origin.lat, 5), round(origin.lon, 5), round(dest.lat, 5), round(dest.lon, 5))
            cached = self._cache.get(key)
            if cached and time.monotonic() - cached[0] < self.settings.traffic.cache_seconds:
                return cached[1].model_copy(update={"origin": origin, "destination": dest})
            try:
                options = await provider.route(http, GeoPoint(origin.lat, origin.lon), GeoPoint(dest.lat, dest.lon))
            except RoutingAuthError as exc:
                raise ValidationError(str(exc)) from exc
            except RoutingError as exc:
                raise RoutingUnavailable(str(exc)) from exc
        if not options:
            raise RoutingUnavailable("Keine Autoroute zwischen diesen Orten gefunden")
        options.sort(key=lambda o: o.duration_s)
        result = RouteOut.model_validate({
            "origin": origin, "destination": dest, "provider": provider.name,
            "live_traffic": provider.live_traffic, "fetched_at": datetime.now(UTC),
            "routes": [_round_points(o) for o in options],
        }, from_attributes=True)
        self._cache[key] = (time.monotonic(), result)
        if len(self._cache) > 200:
            self._cache.pop(next(iter(self._cache)))
        return result


def _clean(data: SavedRouteIn) -> SavedRouteIn:
    return SavedRouteIn(name=data.name.strip(), icon=(data.icon or "").strip() or None,
                        origin=(data.origin or "").strip() or None, destination=data.destination.strip())


def _round_points(option):
    option.points = [(round(lat, 5), round(lon, 5)) for lat, lon in option.points]
    return option
