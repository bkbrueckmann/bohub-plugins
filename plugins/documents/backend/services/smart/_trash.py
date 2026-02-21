from __future__ import annotations


def estimate_cleanup(size_mb: float, reclaim_ratio: float = 0.35) -> dict:
    safe_size = max(0.0, float(size_mb))
    ratio = max(0.0, min(1.0, float(reclaim_ratio)))
    reclaimed = round(safe_size * ratio, 2)
    return {"size_mb": safe_size, "reclaim_ratio": ratio, "estimated_reclaimed_mb": reclaimed}
