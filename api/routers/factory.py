"""
Factory router: what needs the user across the factory's Works, and who works on what.

Endpoints:
  GET /factory/view   read-only; served from the last answers of the commands that
                      services.factory_sources runs in the background, each with its age
"""

from fastapi import APIRouter, Response

from services import factory_sources
from services.factory_models import FactoryView

router = APIRouter(prefix="/factory", tags=["factory"])


@router.get("/view", response_model=FactoryView)
def get_factory_view(response: Response) -> FactoryView:
    response.headers["Cache-Control"] = "no-store"
    return factory_sources.current_view()
