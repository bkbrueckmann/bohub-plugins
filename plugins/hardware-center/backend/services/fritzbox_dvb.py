from __future__ import annotations

import httpx

from app.services.settings_service import get_settings


def _fritz_settings() -> dict:
    try:
        return get_settings("fritzbox")
    except ValueError:
        return {}


def _configured_m3u_url(cfg: dict) -> str:
    dvb = cfg.get("dvb_c", {}) or cfg.get("dvb", {}) or {}
    return str(dvb.get("m3u_url") or "").strip()


def _configured_kind_urls(cfg: dict) -> dict[str, str]:
    dvb = cfg.get("dvb_c", {}) or cfg.get("dvb", {}) or {}
    return {
        "sd": str(dvb.get("m3u_url_sd") or "").strip(),
        "hd": str(dvb.get("m3u_url_hd") or "").strip(),
        "radio": str(dvb.get("m3u_url_radio") or "").strip(),
    }


def _base_url(cfg: dict) -> str:
    return str(cfg.get("url") or "http://192.168.178.1").strip().rstrip("/")


def _default_candidates(base: str) -> list[str]:
    # FritzOS paths vary by model/feature set. Try a few common candidates.
    return [
        f"{base}/dvb/m3u/dvb.m3u",
        f"{base}/dvb/m3u/tv.m3u",
        f"{base}/dvb/m3u/tv_sd.m3u",
        f"{base}/dvb/m3u/tv_hd.m3u",
        f"{base}/dvb/m3u/tvsd.m3u",
        f"{base}/dvb/m3u/tvhd.m3u",
        f"{base}/dvb/m3u/radio.m3u",
        f"{base}/dvb/m3u/sd.m3u",
        f"{base}/dvb/m3u/hd.m3u",
    ]


def fetch_dvb_m3u(kind: str | None = None, timeout_s: float = 10.0) -> bytes:
    cfg = _fritz_settings()
    configured = _configured_m3u_url(cfg)
    kind_urls = _configured_kind_urls(cfg)
    base = _base_url(cfg)

    kind_s = str(kind or "").strip().lower()
    if kind_s in {"sd", "hd", "radio"}:
        url = kind_urls.get(kind_s) or ""
        urls = [url] if url else _default_candidates(base)
    else:
        urls = [configured] if configured else _default_candidates(base)
    tried: list[str] = []
    with httpx.Client(timeout=timeout_s, follow_redirects=True) as client:
        for url in urls:
            tried.append(url)
            try:
                resp = client.get(url)
                resp.raise_for_status()
                content = resp.content or b""
                # Lightweight sanity-check: most playlists start with #EXTM3U.
                if content.strip().startswith(b"#EXTM3U") or b"rtsp://" in content.lower():
                    return content
                # Still return the content if it looks non-empty, but prefer a valid M3U if possible.
                if len(content) > 20:
                    return content
            except Exception:
                continue

    hint = "Aktiviere in der FRITZ!Box ggf. erst DVB-C Streaming (Heimnetz -> DVB-C) und setze dann "
    if kind_s in {"sd", "hd", "radio"}:
        hint += f"fritzbox.dvb_c.m3u_url_{kind_s} (Settings) auf die exakte URL der Senderliste."
    else:
        hint += "fritzbox.dvb_c.m3u_url (Settings) auf die exakte URL der erzeugten Senderliste."
    raise RuntimeError(f"No DVB-C M3U found. Tried: {', '.join(tried)}. {hint}")
