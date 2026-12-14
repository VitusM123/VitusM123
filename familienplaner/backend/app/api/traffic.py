"""Verkehrs-App: Strecken, Fahrzeit und aktuelle Verkehrslage."""
from fastapi import APIRouter, Depends, Request, Response, status
from sqlmodel import Session

from app.core.db import get_session
from app.core.deps import require_admin
from app.schemas import RouteOut, RouteRequest, SavedRoute, SavedRouteIn, TrafficConfig, TrafficConfigIn
from app.services.traffic_service import TrafficService

router = APIRouter(prefix="/api/traffic", tags=["traffic"])


def _svc(request: Request) -> TrafficService:
    return request.app.state.traffic


@router.post("/route", response_model=RouteOut)
async def route(body: RouteRequest, request: Request, session: Session = Depends(get_session)):
    return await _svc(request).route(session, body)


@router.get("/config", response_model=TrafficConfig)
def get_config(request: Request, session: Session = Depends(get_session)):
    return _svc(request).config(session)


@router.put("/config", response_model=TrafficConfig, dependencies=[Depends(require_admin)])
def set_config(body: TrafficConfigIn, request: Request, session: Session = Depends(get_session)):
    return _svc(request).set_api_key(session, body.api_key)


@router.get("/tiles/{layer}/{z}/{x}/{y}.png")
async def tile(layer: str, z: int, x: int, y: int, request: Request, session: Session = Depends(get_session)):
    """TomTom-Kartenkacheln über den Pi (der API-Schlüssel gelangt nicht in den Browser)."""
    content, media_type, max_age = await _svc(request).tile(session, layer, z, x, y)
    return Response(content, media_type=media_type, headers={"Cache-Control": f"public, max-age={max_age}"})


# Gespeicherte Strecken: wie Termine ohne Admin-PIN änderbar (am Wanddisplay)

@router.get("/routes", response_model=list[SavedRoute])
def list_routes(request: Request, session: Session = Depends(get_session)):
    return _svc(request).list_routes(session)


@router.post("/routes", response_model=SavedRoute, status_code=201)
async def create_route(body: SavedRouteIn, request: Request, session: Session = Depends(get_session)):
    route = _svc(request).create_route(session, body)
    await request.app.state.bus.publish("traffic.changed", {})
    return route


@router.put("/routes/{route_id}", response_model=SavedRoute)
async def update_route(route_id: str, body: SavedRouteIn, request: Request, session: Session = Depends(get_session)):
    route = _svc(request).update_route(session, route_id, body)
    await request.app.state.bus.publish("traffic.changed", {})
    return route


@router.delete("/routes/{route_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_route(route_id: str, request: Request, session: Session = Depends(get_session)):
    _svc(request).delete_route(session, route_id)
    await request.app.state.bus.publish("traffic.changed", {})
    return Response(status_code=status.HTTP_204_NO_CONTENT)
