from __future__ import annotations

import ftplib
import io
import os
import tempfile
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Iterator

from app.core.settings import read_secret_file
from app.services.settings_service import get_settings


def _fritz_settings() -> dict:
    try:
        return get_settings("fritzbox")
    except ValueError:
        return {}


@dataclass(frozen=True)
class FtpConfig:
    host: str
    port: int
    username: str
    password: str
    base_dir: str
    tls: bool


def _ftp_config() -> FtpConfig:
    cfg = _fritz_settings()
    nas = cfg.get("nas_ftp", {}) or {}
    host = str(nas.get("host") or "192.168.178.1").strip()
    port = int(nas.get("port") or 21)
    username = str(nas.get("username") or "").strip()
    password_secret = str(nas.get("password_secret") or "").strip()
    password = str(read_secret_file(password_secret) or "").strip() if password_secret else ""
    base_dir = str(nas.get("base_dir") or "/").strip() or "/"
    tls = bool(nas.get("tls") or False)
    if not host or not username or not password:
        raise RuntimeError("Fritz NAS FTP requires nas_ftp.host + username + password_secret")
    return FtpConfig(
        host=host,
        port=port,
        username=username,
        password=password,
        base_dir=base_dir,
        tls=tls,
    )


def _join_base(path: str) -> str:
    cfg = _ftp_config()
    base = PurePosixPath(cfg.base_dir)
    rel = PurePosixPath("/" + (path or "").lstrip("/"))
    joined = base.joinpath(rel.relative_to("/"))
    # Normalize and ensure we never escape base_dir.
    joined_str = str(joined)
    base_str = str(base)
    if not joined_str.startswith(base_str.rstrip("/") + "/") and joined_str != base_str:
        raise ValueError("Invalid path")
    return joined_str


def _connect() -> ftplib.FTP:
    cfg = _ftp_config()
    if cfg.tls:
        ftp: ftplib.FTP = ftplib.FTP_TLS()
    else:
        ftp = ftplib.FTP()
    ftp.connect(cfg.host, cfg.port, timeout=10.0)
    ftp.login(cfg.username, cfg.password)
    if cfg.tls and isinstance(ftp, ftplib.FTP_TLS):
        ftp.prot_p()
    return ftp


def list_dir(path: str = "/") -> list[dict]:
    target = _join_base(path)
    ftp = _connect()
    try:
        ftp.cwd(target)
        entries: list[dict] = []
        try:
            for name, facts in ftp.mlsd():
                kind = str(facts.get("type", "file"))
                entries.append(
                    {
                        "name": name,
                        "type": kind,
                        "size": int(facts.get("size") or 0) if kind == "file" else None,
                    }
                )
        except Exception:
            # Fallback for servers without MLSD.
            names = ftp.nlst()
            entries = [{"name": name, "type": "unknown", "size": None} for name in names]
        entries.sort(key=lambda e: (e["type"] != "dir", str(e["name"]).lower()))
        return entries
    finally:
        try:
            ftp.quit()
        except Exception:
            ftp.close()


def download_file(path: str) -> tuple[str, Iterator[bytes]]:
    target = _join_base(path)
    filename = os.path.basename(target.rstrip("/")) or "download.bin"
    ftp = _connect()

    # Stream via a spooled temp file to avoid holding everything in RAM.
    tmp = tempfile.SpooledTemporaryFile(max_size=5 * 1024 * 1024, mode="w+b")

    def _write(chunk: bytes) -> None:
        tmp.write(chunk)

    try:
        ftp.retrbinary(f"RETR {target}", _write, blocksize=64 * 1024)
        tmp.seek(0)
    finally:
        try:
            ftp.quit()
        except Exception:
            ftp.close()

    def _iter() -> Iterator[bytes]:
        try:
            while True:
                data = tmp.read(128 * 1024)
                if not data:
                    break
                yield data
        finally:
            tmp.close()

    return filename, _iter()


def upload_file(dest_dir: str, filename: str, content: bytes) -> dict:
    target_dir = _join_base(dest_dir)
    ftp = _connect()
    try:
        ftp.cwd(target_dir)
        bio = io.BytesIO(content)
        ftp.storbinary(f"STOR {filename}", bio, blocksize=64 * 1024)
        return {"uploaded": True, "path": f"{target_dir.rstrip('/')}/{filename}"}
    finally:
        try:
            ftp.quit()
        except Exception:
            ftp.close()

