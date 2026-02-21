from __future__ import annotations

from app.services.wellbeing_system import health_risk_prediction


__all__ = ["health_risk_prediction", "predict_health_risk"]


def predict_health_risk() -> dict:
    return health_risk_prediction()
