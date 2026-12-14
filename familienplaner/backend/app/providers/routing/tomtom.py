"""TomTom Routing API mit aktueller Verkehrslage.

Kostenloser Schlüssel unter https://developer.tomtom.com (2.500 Anfragen pro Tag).
Doku: https://developer.tomtom.com/routing-api/documentation/tomtom-maps/calculate-route
"""
import httpx

from app.providers.activities.base import GeoPoint
from app.providers.routing.base import RouteOption, RoutingAuthError, RoutingError, TrafficSection

TOMTOM_URL = "https://api.tomtom.com/routing/1/calculateRoute/{locations}/json"
_CATEGORIES = {"JAM": "jam", "ROAD_WORK": "roadworks", "ROAD_CLOSURE": "closure"}


class TomTomRouting:
    name = "tomtom"
    live_traffic = True

    def __init__(self, api_key: str, max_alternatives: int = 2) -> None:
        self.api_key = api_key
        self.max_alternatives = max_alternatives

    async def route(self, http: httpx.AsyncClient, origin: GeoPoint, destination: GeoPoint) -> list[RouteOption]:
        locations = f"{origin.lat},{origin.lon}:{destination.lat},{destination.lon}"
        try:
            resp = await http.get(TOMTOM_URL.format(locations=locations), params={
                "key": self.api_key, "traffic": "true", "travelMode": "car", "routeType": "fastest",
                "sectionType": "traffic", "computeTravelTimeFor": "all",
                "maxAlternatives": self.max_alternatives, "language": "de-DE",
            })
        except httpx.HTTPError as exc:
            raise RoutingError(f"TomTom nicht erreichbar: {exc}") from exc
        if resp.status_code in (401, 403):
            raise RoutingAuthError("TomTom-API-Schlüssel ungültig oder Tageskontingent erschöpft")
        if resp.status_code == 429:
            raise RoutingAuthError("TomTom: zu viele Anfragen, bitte später erneut versuchen")
        if resp.status_code == 400:
            raise RoutingError("Keine Autoroute zwischen diesen Orten gefunden")
        if resp.status_code != 200:
            raise RoutingError(f"TomTom antwortet mit HTTP {resp.status_code}")
        return [self._parse(r) for r in resp.json().get("routes", [])]

    @staticmethod
    def _parse(route: dict) -> RouteOption:
        s = route.get("summary", {})
        points = [(p["latitude"], p["longitude"]) for leg in route.get("legs", []) for p in leg.get("points", [])]
        traffic = [
            TrafficSection(
                start=sec.get("startPointIndex", 0), end=sec.get("endPointIndex", 0),
                magnitude=int(sec.get("magnitudeOfDelay", 0)), delay_s=int(sec.get("delayInSeconds", 0)),
                category=_CATEGORIES.get(sec.get("simpleCategory", ""), "other"),
                speed_kmh=sec.get("effectiveSpeedInKmh"),
            )
            for sec in route.get("sections", []) if sec.get("sectionType") == "TRAFFIC"
        ]
        duration = int(s.get("travelTimeInSeconds", 0))
        free = s.get("noTrafficTravelTimeInSeconds")
        delay = s.get("trafficDelayInSeconds")
        if delay is None and free is not None:
            delay = max(0, duration - int(free))
        return RouteOption(
            distance_m=int(s.get("lengthInMeters", 0)), duration_s=duration,
            no_traffic_duration_s=int(free) if free is not None else None,
            delay_s=int(delay) if delay is not None else 0, points=points, traffic=traffic,
        )
