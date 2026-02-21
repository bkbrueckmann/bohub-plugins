from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx

_STATE_LOCK = threading.Lock()

_STATE_DIR = Path(os.getenv("BOHUB_HEALTH_WIDGETS_DIR", "/app/data/health"))
_STATE_FILE = _STATE_DIR / "widget_state.json"

_DEFAULT_MEDICATIONS = [
    "Morgens: Tablette A",
    "Mittags: Tropfen B",
    "Abends: Tablette C",
]

_RSS2JSON_URL = "https://api.rss2json.com/v1/api.json"
_FOOD_FEED_URL = "https://www.produktwarnung.eu/feed"
_MEDICATION_FEED_URL = "https://www.bfarm.de/SiteGlobals/Functions/RSSFeed/DE/Pressemitteilungen/RSSNewsfeed.xml"

_DWD_WARNINGS_URL = "https://www.dwd.de/DWD/warnungen/warnapp/json/warnings.json"
_VELBERT_WARNING_KEYS = ["805158032", "105158032", "105158000"]
_VELBERT_REGION_KEYWORDS = ["Velbert", "Mettmann"]


def _today_str() -> str:
    return datetime.now().date().isoformat()


def _default_state() -> dict[str, Any]:
    return {
        "date": _today_str(),
        "water_glasses": 0,
        "meal_plan": "",
        "medications": [{"label": label, "taken": False} for label in _DEFAULT_MEDICATIONS],
    }


def _normalize_state(raw: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    state = dict(raw) if isinstance(raw, dict) else {}
    changed = False

    date_value = str(state.get("date", "")).strip()
    if not date_value:
        date_value = _today_str()
        changed = True
    state["date"] = date_value

    water = state.get("water_glasses", 0)
    if not isinstance(water, int):
        try:
            water = int(water)
        except (TypeError, ValueError):
            water = 0
        changed = True
    water = max(0, min(40, water))
    if state.get("water_glasses") != water:
        changed = True
    state["water_glasses"] = water

    meal = state.get("meal_plan", "")
    if not isinstance(meal, str):
        meal = str(meal)
        changed = True
    meal = meal.strip()[:1000]
    if state.get("meal_plan") != meal:
        changed = True
    state["meal_plan"] = meal

    meds_raw = state.get("medications")
    meds: list[dict[str, Any]] = []
    if isinstance(meds_raw, list):
        for item in meds_raw:
            if not isinstance(item, dict):
                continue
            label = str(item.get("label", "")).strip()
            if not label:
                continue
            meds.append({"label": label, "taken": bool(item.get("taken", False))})
    if not meds:
        meds = [{"label": label, "taken": False} for label in _DEFAULT_MEDICATIONS]
        changed = True
    if state.get("medications") != meds:
        changed = True
    state["medications"] = meds

    today = _today_str()
    if date_value != today:
        state["date"] = today
        state["water_glasses"] = 0
        state["meal_plan"] = ""
        state["medications"] = [{"label": str(item.get("label", "")).strip(), "taken": False} for item in meds]
        changed = True

    return state, changed


def _load_state() -> dict[str, Any]:
    with _STATE_LOCK:
        if not _STATE_FILE.exists():
            state = _default_state()
            _save_state_unlocked(state)
            return state

        try:
            raw = json.loads(_STATE_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            raw = {}

        state, changed = _normalize_state(raw if isinstance(raw, dict) else {})
        if changed:
            _save_state_unlocked(state)
        return state


def _save_state_unlocked(state: dict[str, Any]) -> None:
    _STATE_DIR.mkdir(parents=True, exist_ok=True)
    _STATE_FILE.write_text(json.dumps(state, ensure_ascii=True, indent=2), encoding="utf-8")


def _save_state(state: dict[str, Any]) -> dict[str, Any]:
    with _STATE_LOCK:
        normalized, _ = _normalize_state(state)
        _save_state_unlocked(normalized)
        return normalized


def get_widget_state() -> dict[str, Any]:
    return _load_state()


def adjust_water_glasses(delta: int) -> dict[str, Any]:
    state = _load_state()
    state["water_glasses"] = int(state.get("water_glasses", 0)) + int(delta)
    state["water_glasses"] = max(0, min(40, int(state["water_glasses"])))
    return _save_state(state)


def set_meal_plan(meal_plan: str) -> dict[str, Any]:
    state = _load_state()
    state["meal_plan"] = str(meal_plan or "").strip()[:1000]
    return _save_state(state)


def set_medication_status(index: int, taken: bool) -> dict[str, Any]:
    state = _load_state()
    meds = state.get("medications", [])
    if not isinstance(meds, list) or index < 0 or index >= len(meds):
        raise ValueError("Medication index out of range")
    item = meds[index]
    if not isinstance(item, dict):
        raise ValueError("Invalid medication item")
    item["taken"] = bool(taken)
    meds[index] = item
    state["medications"] = meds
    return _save_state(state)


def _load_rss2json(feed_url: str, timeout: float = 12.0) -> dict[str, Any]:
    with httpx.Client(timeout=timeout) as client:
        response = client.get(_RSS2JSON_URL, params={"rss_url": feed_url})
        response.raise_for_status()
    payload = response.json()
    if payload.get("status") != "ok":
        raise ValueError(str(payload.get("message", "RSS source unavailable")))
    return payload


def _map_recall_items(items: list[dict[str, Any]], source: str, limit: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in items[:limit]:
        pub_date = str(item.get("pubDate", "")).strip()
        label = pub_date
        try:
            dt = datetime.fromisoformat(pub_date.replace("Z", "+00:00"))
            label = dt.strftime("%d.%m.%Y")
        except ValueError:
            pass
        rows.append(
            {
                "title": str(item.get("title", "")).strip() or "Ohne Titel",
                "link": str(item.get("link", "")).strip(),
                "date": label,
                "source": source,
            }
        )
    return rows


def get_recalls(limit: int = 5) -> dict[str, Any]:
    food_items: list[dict[str, Any]] = []
    meds_items: list[dict[str, Any]] = []
    errors: list[str] = []

    try:
        food_payload = _load_rss2json(_FOOD_FEED_URL)
        food_items = _map_recall_items(food_payload.get("items", []), "produktwarnung.eu", limit)
    except Exception as exc:
        errors.append(f"food: {exc}")

    try:
        meds_payload = _load_rss2json(_MEDICATION_FEED_URL)
        meds_items = _map_recall_items(meds_payload.get("items", []), "bfarm.de", limit)
    except Exception as exc:
        errors.append(f"meds: {exc}")

    return {
        "food": food_items,
        "meds": meds_items,
        "errors": errors,
    }


def _parse_dwd_jsonp(payload: str) -> dict[str, Any]:
    text = payload.strip()
    prefix = "warnWetter.loadWarnings("
    if text.startswith(prefix):
        text = text[len(prefix) :]
    if text.endswith(");"):
        text = text[:-2]
    elif text.endswith(")"):
        text = text[:-1]
    return json.loads(text)


def get_dwd_warnings() -> dict[str, Any]:
    with httpx.Client(timeout=12.0) as client:
        response = client.get(_DWD_WARNINGS_URL)
        response.raise_for_status()
        payload = _parse_dwd_jsonp(response.text)

    warnings_map = payload.get("warnings", {}) if isinstance(payload, dict) else {}
    if not isinstance(warnings_map, dict):
        warnings_map = {}

    selected: list[dict[str, Any]] = []
    for key in _VELBERT_WARNING_KEYS:
        entries = warnings_map.get(key, [])
        if isinstance(entries, list):
            selected.extend(entries)

    if not selected:
        for entries in warnings_map.values():
            if not isinstance(entries, list):
                continue
            for item in entries:
                if not isinstance(item, dict):
                    continue
                region_name = str(item.get("regionName", ""))
                if any(token.lower() in region_name.lower() for token in _VELBERT_REGION_KEYWORDS):
                    selected.append(item)

    selected = sorted(selected, key=lambda item: int(item.get("start", 0)))

    mapped = [
        {
            "region_name": str(item.get("regionName", "")),
            "headline": str(item.get("headline", "")),
            "event": str(item.get("event", "")),
            "description": str(item.get("description", "")),
            "instruction": str(item.get("instruction", "")),
            "level": int(item.get("level", 0)),
            "start": int(item.get("start", 0)),
            "end": int(item.get("end", 0)),
            "state": str(item.get("state", "")),
            "state_short": str(item.get("stateShort", "")),
        }
        for item in selected
    ]

    source_time_ms = int(payload.get("time", 0)) if isinstance(payload, dict) else 0
    source_time_iso = ""
    if source_time_ms > 0:
        source_time_iso = datetime.fromtimestamp(source_time_ms / 1000).isoformat()

    return {
        "source": _DWD_WARNINGS_URL,
        "source_time": source_time_iso,
        "region_keys": _VELBERT_WARNING_KEYS,
        "warnings": mapped[:8],
    }
