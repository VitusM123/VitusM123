"""OSRM (OpenStreetMap) – Strecke und übliche Fahrzeit ohne aktuelle Verkehrslage, ohne Schlüssel.

Der öffentliche Demo-Server ist nur für geringe Nutzung gedacht; der Familienplaner fragt höchstens
alle paar Minuten an und speichert Ergebnisse kurz zwischen.
"""
import httpx

from app import __version__
from app.providers.activities.base import GeoPoint
from app.providers.routing.base import RouteOption, RoutingError

OSRM_URL = "https://router.project-osrm.org/route/v1/driving/{coords}"


class OsrmRouting:
    name = "osrm"
    live_traffic = False

    def __init__(self, url: str = OSRM_URL) -> None:
        self.url = url

    async def route(self, http: httpx.AsyncClient, origin: GeoPoint, destination: GeoPoint) -> list[RouteOption]:
        coords = f"{origin.lon},{origin.lat};{destination.lon},{destination.lat}"
        try:
            resp = await http.get(self.url.format(coords=coords), params={
                "overview": "simplified", "geometries": "geojson", "alternatives": "true",
            }, headers={"User-Agent": f"Familienplaner/{__version__} (selbst gehostet)"})
        except httpx.HTTPError as exc:
            raise RoutingError(f"Routenserver nicht erreichbar: {exc}") from exc
        if resp.status_code != 200:
            raise RoutingError(f"Routenserver antwortet mit HTTP {resp.status_code}")
        data = resp.json()
        if data.get("code") != "Ok" or not data.get("routes"):
            raise RoutingError("Keine Autoroute zwischen diesen Orten gefunden")
        return [
            RouteOption(
                distance_m=round(r["distance"]), duration_s=round(r["duration"]),
                summary=(r.get("legs") or [{}])[0].get("summary") or None,
                points=[(lat, lon) for lon, lat in r.get("geometry", {}).get("coordinates", [])],
            )
            for r in data["routes"]
        ]
