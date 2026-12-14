"""Port: RoutingProvider – berechnet Autorouten zwischen zwei Koordinaten."""
from dataclasses import dataclass, field
from typing import Protocol

import httpx

from app.providers.activities.base import GeoPoint


class RoutingError(Exception):
    """Route konnte nicht berechnet werden (Dienst nicht erreichbar, keine Route …)."""


class RoutingAuthError(RoutingError):
    """API-Schlüssel ungültig oder Kontingent erschöpft."""


@dataclass
class TrafficSection:
    """Abschnitt mit Verkehrsbehinderung; Indizes beziehen sich auf ``RouteOption.points``."""

    start: int
    end: int
    magnitude: int = 0              # 0 unbekannt, 1 leicht, 2 mittel, 3 stark, 4 gesperrt
    delay_s: int = 0
    category: str = "other"         # jam | roadworks | closure | other
    speed_kmh: float | None = None


@dataclass
class RouteOption:
    distance_m: int
    duration_s: int                       # mit aktueller Verkehrslage, falls verfügbar
    no_traffic_duration_s: int | None = None
    delay_s: int | None = None            # None = keine Verkehrsdaten
    summary: str | None = None            # z. B. „A 9, A 99“
    points: list[tuple[float, float]] = field(default_factory=list)   # (lat, lon)
    traffic: list[TrafficSection] = field(default_factory=list)


class RoutingProvider(Protocol):
    name: str
    live_traffic: bool

    async def route(self, http: httpx.AsyncClient, origin: GeoPoint, destination: GeoPoint) -> list[RouteOption]:
        """Schnellste Route zuerst, danach Alternativen."""
        ...
