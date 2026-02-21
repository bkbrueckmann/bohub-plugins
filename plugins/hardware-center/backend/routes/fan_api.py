from fastapi import APIRouter
from app.services.fan_service import FanService
from typing import List, Dict

router = APIRouter()

@router.get("/hardware/fans", response_model=List[Dict], tags=["Hardware"])
def get_fans():
    """
    Liefert aktuelle Lüfterwerte (sofern verfügbar).
    """
    return FanService.get_fan_data()
