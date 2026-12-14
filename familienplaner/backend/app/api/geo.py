"""Adressvorschläge beim Tippen (für alle Adress- und Ortsfelder)."""
from fastapi import APIRouter, Depends, Query, Request
from sqlmodel import Session

from app.core.db import get_session
from app.providers.activities.base import GeoPoint
from app.schemas import AddressSuggestion
from app.services.settings_service import SettingsService

router = APIRouter(prefix="/api/geo", tags=["geo"])


@router.get("/suggest", response_model=list[AddressSuggestion])
async def suggest(request: Request, q: str = Query(min_length=1, max_length=200),
                  limit: int = Query(default=6, ge=1, le=10), session: Session = Depends(get_session)):
    """Vorschläge in der Nähe des gespeicherten Wohnorts bevorzugen."""
    home = SettingsService(session, request.app.state.settings).get().home
    near = GeoPoint(home.lat, home.lon) if home.lat is not None and home.lon is not None else None
    activities = request.app.state.activities
    async with activities.http_client() as http:
        return await activities.geo.suggest(http, q, near, limit)
