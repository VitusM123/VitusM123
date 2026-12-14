"""Verkehrs-App: Routen über TomTom (Live-Verkehr) bzw. OSRM (ohne Schlüssel), gespeicherte Strecken."""
import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app

KEY = "abcdefghijklmnopqrstuvwxyz123456"
GEO = {"flughafen": (48.353, 11.786), "augsburg": (48.371, 10.898), "münchen": (48.137, 11.575)}   # spezifisch zuerst

TOMTOM = {"routes": [
    {   # Alternative (langsamer) zuerst – muss nach Fahrzeit sortiert werden
        "summary": {"lengthInMeters": 41000, "travelTimeInSeconds": 2700, "trafficDelayInSeconds": 0,
                    "noTrafficTravelTimeInSeconds": 2700},
        "legs": [{"points": [{"latitude": 48.137, "longitude": 11.575}, {"latitude": 48.353, "longitude": 11.786}]}],
        "sections": [],
    },
    {
        "summary": {"lengthInMeters": 38512, "travelTimeInSeconds": 2340, "trafficDelayInSeconds": 540,
                    "noTrafficTravelTimeInSeconds": 1800},
        "legs": [{"points": [{"latitude": 48.137001234, "longitude": 11.575},
                             {"latitude": 48.2, "longitude": 11.6}, {"latitude": 48.353, "longitude": 11.786}]}],
        "sections": [
            {"sectionType": "TRAVEL_MODE", "startPointIndex": 0, "endPointIndex": 2},
            {"sectionType": "TRAFFIC", "startPointIndex": 1, "endPointIndex": 2, "simpleCategory": "JAM",
             "magnitudeOfDelay": 3, "delayInSeconds": 540, "effectiveSpeedInKmh": 18},
        ],
    },
]}

OSRM = {"code": "Ok", "routes": [{
    "distance": 38900.4, "duration": 1850.6, "legs": [{"summary": "A 9, Flughafentangente"}],
    "geometry": {"coordinates": [[11.575, 48.137], [11.786, 48.353]]},
}]}


PHOTON = {"features": [
    {"geometry": {"coordinates": [11.7861, 48.3537]}, "properties": {
        "name": "Flughafen München", "street": "Nordallee", "housenumber": "25", "postcode": "85356",
        "city": "München-Flughafen", "countrycode": "DE", "type": "other"}},
    {"geometry": {"coordinates": [11.7861, 48.3537]}, "properties": {   # doppelt → nur einmal
        "name": "Flughafen München", "street": "Nordallee", "housenumber": "25", "postcode": "85356",
        "city": "München-Flughafen", "countrycode": "DE", "type": "other"}},
    {"geometry": {"coordinates": [11.4, 47.26]}, "properties": {
        "name": "Innsbruck", "state": "Tirol", "country": "Österreich", "countrycode": "AT", "type": "city"}},
    {"geometry": {"coordinates": [2.35, 48.85]}, "properties": {
        "name": "Paris", "country": "Frankreich", "countrycode": "FR", "type": "city"}},
    {"geometry": {"coordinates": [11.57, 48.14]}, "properties": {
        "street": "Leopoldstraße", "housenumber": "1", "postcode": "80802", "city": "München",
        "countrycode": "DE", "type": "house"}},
]}


class FakeRouting:
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []

    def handle(self, req: httpx.Request) -> httpx.Response:
        self.requests.append(req)
        if req.url.host == "nominatim.openstreetmap.org":
            q = req.url.params.get("q", "").lower()
            for key, (lat, lon) in GEO.items():
                if key in q:
                    return httpx.Response(200, json=[{"lat": str(lat), "lon": str(lon)}])
            return httpx.Response(200, json=[])
        if req.url.host == "photon.komoot.io":
            return httpx.Response(200, json=PHOTON)
        if req.url.host == "api.tomtom.com":
            if req.url.params.get("key") != KEY:
                return httpx.Response(403, json={"detailedError": {"message": "forbidden"}})
            if "/tile/" in req.url.path:
                return httpx.Response(200, content=b"\x89PNG-tile", headers={"content-type": "image/png"})
            return httpx.Response(200, json=TOMTOM)
        if req.url.host == "router.project-osrm.org":
            return httpx.Response(200, json=OSRM)
        return httpx.Response(404)

    def count(self, host: str) -> int:
        return sum(1 for r in self.requests if r.url.host == host)


@pytest.fixture
def fake():
    return FakeRouting()


@pytest.fixture
def tclient(settings, fake):
    app = create_app(settings, start_scheduler=False, http_transport=httpx.MockTransport(fake.handle))
    app.state.sync.auto_sync = False
    app.state.activities.geo.min_interval = 0
    with TestClient(app) as c:
        yield c


def set_home(client):
    r = client.put("/api/settings", json={"home": {"address": "Marienplatz, München", "lat": 48.137, "lon": 11.575}})
    assert r.status_code == 200, r.text


def test_without_key_uses_osrm_without_traffic(tclient, fake):
    assert tclient.get("/api/traffic/config").json() == {"provider": "osrm", "key_source": None}
    r = tclient.post("/api/traffic/route", json={"origin": "München", "destination": "Flughafen München"})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["provider"] == "osrm" and data["live_traffic"] is False
    best = data["routes"][0]
    assert best["distance_m"] == 38900 and best["duration_s"] == 1851
    assert best["delay_s"] is None and best["summary"] == "A 9, Flughafentangente"
    assert best["points"] == [[48.137, 11.575], [48.353, 11.786]]
    assert fake.count("api.tomtom.com") == 0


def test_tomtom_live_traffic_sorted_and_cached(tclient, fake):
    r = tclient.put("/api/traffic/config", json={"api_key": f"  {KEY} "})
    assert r.json() == {"provider": "tomtom", "key_source": "settings"}
    set_home(tclient)

    r = tclient.post("/api/traffic/route", json={"destination": "Flughafen München"})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["provider"] == "tomtom" and data["live_traffic"] is True
    assert data["origin"]["label"] == "Marienplatz, München"   # leerer Start = Wohnort
    best, alt = data["routes"]
    assert best["duration_s"] == 2340 and best["delay_s"] == 540 and best["no_traffic_duration_s"] == 1800
    assert best["points"][0] == [48.137, 11.575]               # auf 5 Stellen gerundet
    assert best["traffic"] == [{"start": 1, "end": 2, "magnitude": 3, "delay_s": 540, "category": "jam",
                                "speed_kmh": 18.0}]
    assert alt["duration_s"] == 2700
    tomtom = [q for q in fake.requests if q.url.host == "api.tomtom.com"]
    assert "48.137,11.575:48.353,11.786" in tomtom[0].url.path
    assert tomtom[0].url.params["traffic"] == "true"

    # Zweite Anfrage innerhalb der Cache-Zeit: kein weiterer TomTom-Aufruf
    tclient.post("/api/traffic/route", json={"destination": "Flughafen München"})
    assert fake.count("api.tomtom.com") == 1

    # Schlüssel entfernen → wieder OSRM
    assert tclient.put("/api/traffic/config", json={"api_key": ""}).json()["provider"] == "osrm"


def test_key_from_config_and_invalid_key(settings, fake):
    settings.traffic.tomtom_api_key = "wrongkey1234567890"
    app = create_app(settings, start_scheduler=False, http_transport=httpx.MockTransport(fake.handle))
    app.state.activities.geo.min_interval = 0
    with TestClient(app) as c:
        assert c.get("/api/traffic/config").json() == {"provider": "tomtom", "key_source": "config"}
        r = c.post("/api/traffic/route", json={"origin": "München", "destination": "Augsburg"})
        assert r.status_code == 422
        assert "Schlüssel ungültig" in r.json()["detail"]


def test_errors(tclient):
    r = tclient.post("/api/traffic/route", json={"destination": "Flughafen"})
    assert r.status_code == 422 and "Wohnort" in r.json()["detail"]
    r = tclient.post("/api/traffic/route", json={"origin": "München", "destination": "Nirgendwo"})
    assert r.status_code == 422 and "Nirgendwo" in r.json()["detail"]
    r = tclient.put("/api/traffic/config", json={"api_key": "kurz"})
    assert r.status_code == 422


def test_saved_routes_crud(tclient):
    assert tclient.get("/api/traffic/routes").json() == []
    r = tclient.post("/api/traffic/routes", json={"name": " Arbeit ", "icon": "💼", "origin": "",
                                                  "destination": "Flughafen München"})
    assert r.status_code == 201, r.text
    route = r.json()
    assert route["name"] == "Arbeit" and route["origin"] is None
    rid = route["id"]

    r = tclient.put(f"/api/traffic/routes/{rid}", json={"name": "Oma", "destination": "Augsburg"})
    assert r.json() == {"id": rid, "name": "Oma", "icon": None, "origin": None, "destination": "Augsburg"}
    assert [x["name"] for x in tclient.get("/api/traffic/routes").json()] == ["Oma"]

    assert tclient.delete(f"/api/traffic/routes/{rid}").status_code == 204
    assert tclient.delete(f"/api/traffic/routes/{rid}").status_code == 404
    assert tclient.get("/api/traffic/routes").json() == []


def test_api_key_requires_admin(tclient):
    tclient.post("/api/auth/setup", json={"pin": "1234"})
    tclient.post("/api/auth/logout")
    assert tclient.put("/api/traffic/config", json={"api_key": KEY}).status_code == 401
    # Strecken bleiben am Wanddisplay ohne PIN änderbar
    assert tclient.post("/api/traffic/routes", json={"name": "Schule", "destination": "Augsburg"}).status_code == 201


def test_address_suggestions_and_reuse(tclient, fake):
    set_home(tclient)
    r = tclient.get("/api/geo/suggest", params={"q": "Flughafen Mün"})
    assert r.status_code == 200, r.text
    assert r.json() == [
        {"label": "Flughafen München, Nordallee 25, 85356 München-Flughafen", "lat": 48.3537, "lon": 11.7861,
         "kind": "poi"},
        {"label": "Innsbruck, Tirol, Österreich", "lat": 47.26, "lon": 11.4, "kind": "place"},
        {"label": "Leopoldstraße 1, 80802 München", "lat": 48.14, "lon": 11.57, "kind": "address"},
    ]   # Paris (FR) gefiltert, Duplikat entfernt
    photon = [q for q in fake.requests if q.url.host == "photon.komoot.io"]
    assert photon[0].url.params["lat"] == "48.137"           # Nähe zum Wohnort bevorzugt
    tclient.get("/api/geo/suggest", params={"q": "flughafen  mün"})
    assert fake.count("photon.komoot.io") == 1                # zwischengespeichert
    assert tclient.get("/api/geo/suggest", params={"q": "ab"}).json() == []

    # Ausgewählter Vorschlag: Route ohne Nominatim-Anfrage
    r = tclient.post("/api/traffic/route",
                     json={"destination": "Flughafen München, Nordallee 25, 85356 München-Flughafen"})
    assert r.status_code == 200, r.text
    assert r.json()["destination"]["lat"] == 48.3537
    assert fake.count("nominatim.openstreetmap.org") == 0


def test_tile_proxy(tclient, fake):
    assert tclient.get("/api/traffic/tiles/basic/3/4/2.png").status_code == 404     # ohne Schlüssel
    tclient.put("/api/traffic/config", json={"api_key": KEY})
    r = tclient.get("/api/traffic/tiles/flow/3/4/2.png")
    assert r.status_code == 200 and r.content == b"\x89PNG-tile"
    assert r.headers["cache-control"] == "public, max-age=60"
    tile = [q for q in fake.requests if "/tile/" in q.url.path][0]
    assert tile.url.path == "/traffic/map/4/tile/flow/relative0/3/4/2.png" and tile.url.params["key"] == KEY
    assert tclient.get("/api/traffic/tiles/basic/3/8/2.png").status_code == 404     # außerhalb des Rasters
    assert tclient.get("/api/traffic/tiles/satellite/3/4/2.png").status_code == 404
