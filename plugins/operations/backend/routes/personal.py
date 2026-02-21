"""Personal management endpoints (from app/api/personal.py)

Provides favorites management and person profile operations for administrative use.
These endpoints support user preference management and profile data persistence.
"""
from fastapi import APIRouter, Body, Depends, HTTPException, Request

from app.core.limiting import limiter, rate_limits
from app.middleware.auth import require_role
from app.models.auth import Role
from app.models.personal import FavoriteItem, PersonProfile
from app.services.favorites_manager import add_favorite, list_favorites, remove_favorite
from app.services.person_profile import load_profile, save_profile

router = APIRouter(
    prefix="/api/personal",
    tags=["personal"],
    dependencies=[Depends(require_role(Role.readonly))],
)


@router.get("/favorites")
@limiter.limit(rate_limits.read_endpoints)
async def get_favorites(request: Request) -> dict:
    """List all saved favorites."""
    items = list_favorites()
    return {"total": len(items), "items": [item.model_dump() for item in items]}


@router.post("/favorites")
@limiter.limit(rate_limits.write_endpoints)
async def create_favorite(
    request: Request,
    payload: FavoriteItem = Body(...),
    _user=Depends(require_role(Role.admin)),
) -> FavoriteItem:
    """Create a new favorite item."""
    return add_favorite(payload)


@router.delete("/favorites/{item_id}")
@limiter.limit(rate_limits.write_endpoints)
async def delete_favorite(
    request: Request,
    item_id: str,
    _user=Depends(require_role(Role.admin)),
) -> dict:
    """Delete a favorite item by ID."""
    deleted = remove_favorite(item_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Favorite not found")
    return {"deleted": True}


@router.post("/profiles")
@limiter.limit(rate_limits.write_endpoints)
async def upsert_profile(
    request: Request,
    payload: PersonProfile = Body(...),
    _user=Depends(require_role(Role.admin)),
) -> dict:
    """Create or update a person profile."""
    profile = save_profile(payload)
    return profile.model_dump()


@router.get("/profiles/{person_id}")
@limiter.limit(rate_limits.read_endpoints)
async def get_profile(request: Request, person_id: str) -> dict:
    """Get a person profile by ID."""
    profile = load_profile(person_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    return profile.model_dump()
