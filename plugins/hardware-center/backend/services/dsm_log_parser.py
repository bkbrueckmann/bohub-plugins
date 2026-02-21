"""DSM Log Parser with ELI5 translations."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

from app.models.dsm import DsmAlertLevel, DsmLogEntry
from app.services.settings_service import get_settings

DSM_ELI5_PATTERNS: list[dict[str, str]] = [
    {
        "pattern": r"md\d+:\s*(?:resync|recover|check|rebuild)",
        "eli5": "Dein NAS prueft gerade die Festplatten-Sicherheit (RAID-Synchronisation)",
        "emoji": "🔄",
        "tip": "Das ist normal und schuetzt deine Daten vor Verlust",
    },
    {
        "pattern": r"synoscgi_SYNO",
        "eli5": "Jemand hat das DSM-Webinterface geoeffnet",
        "emoji": "🌐",
        "tip": None,
    },
    {
        "pattern": r"smbd.*(?:share|connect)",
        "eli5": "Ein Computer greift auf einen freigegebenen Ordner zu",
        "emoji": "📁",
        "tip": None,
    },
    {
        "pattern": r"thermal.*(?:trip|exceeded|warning)",
        "eli5": "Das NAS wird warm und aktiviert den Ueberhitzungsschutz",
        "emoji": "🌡️",
        "tip": "Pruefe die Luefter und den Aufstellort",
    },
    {
        "pattern": r"fan.*(?:failure|stopped|error)",
        "eli5": "Ein Luefter funktioniert nicht mehr richtig",
        "emoji": "🚨",
        "tip": "Dringend pruefen - Ueberhitzung droht!",
    },
    {
        "pattern": r"docker.*container.*(?:start|stop|create|remove)",
        "eli5": "Ein Docker-Container wurde gestartet oder gestoppt",
        "emoji": "🐳",
        "tip": None,
    },
    {
        "pattern": r"certificate.*(?:renew|expire|update)",
        "eli5": "Ein SSL-Zertifikat wird erneuert oder laeuft bald ab",
        "emoji": "🔐",
        "tip": "Automatische Erneuerung sollte aktiv sein",
    },
    {
        "pattern": r"quota.*(?:exceeded|warning)",
        "eli5": "Ein Benutzer hat sein Speicherlimit erreicht",
        "emoji": "💾",
        "tip": "Speicherplatz freigeben oder Limit erhoehen",
    },
    {
        "pattern": r"sshd.*(?:Accepted|Failed)",
        "eli5": "Jemand hat versucht sich per SSH anzumelden",
        "emoji": "🔑",
        "tip": None,
    },
    {
        "pattern": r"synopkg.*(?:install|upgrade|remove)",
        "eli5": "Ein Paket wird installiert, aktualisiert oder entfernt",
        "emoji": "📦",
        "tip": None,
    },
    {
        "pattern": r"synologyd.*backup",
        "eli5": "Ein Backup-Job laeuft gerade",
        "emoji": "💿",
        "tip": None,
    },
    {
        "pattern": r"disk.*(?:error|failure|bad.*sector)",
        "eli5": "Es gibt ein Problem mit einer Festplatte",
        "emoji": "⚠️",
        "tip": "Festplattenzustand im Storage Manager pruefen!",
    },
    {
        "pattern": r"synoindex.*(?:scan|reindex)",
        "eli5": "Das NAS durchsucht und indexiert neue Dateien",
        "emoji": "🔍",
        "tip": None,
    },
    {
        "pattern": r"nginx.*(?:error|warn)",
        "eli5": "Der Webserver hat ein Problem gemeldet",
        "emoji": "🌐",
        "tip": None,
    },
    {
        "pattern": r"kernel.*(?:Out of memory|OOM)",
        "eli5": "Das NAS hat nicht genug Arbeitsspeicher",
        "emoji": "💥",
        "tip": "Pruefe ob zu viele Dienste laufen",
    },
]


def _dsm_settings() -> dict[str, Any]:
    return get_settings("dsm")


def _integration_mode() -> str:
    cfg = _dsm_settings()
    return cfg.get("integration", "mock")


def _mock_logs() -> list[DsmLogEntry]:
    """Generate mock log entries for development."""
    now = datetime.utcnow()
    return [
        DsmLogEntry(
            timestamp=now - timedelta(minutes=2),
            source="messages",
            service="dockerd",
            severity=DsmAlertLevel.INFO,
            raw_message="container bohub-backend started successfully",
            eli5_explanation="Ein Docker-Container wurde gestartet oder gestoppt",
            eli5_emoji="🐳",
            eli5_tip=None,
        ),
        DsmLogEntry(
            timestamp=now - timedelta(minutes=5),
            source="messages",
            service="sshd",
            severity=DsmAlertLevel.INFO,
            raw_message="Accepted publickey for bk.brueckmann from 192.168.178.50",
            eli5_explanation="Jemand hat versucht sich per SSH anzumelden",
            eli5_emoji="🔑",
            eli5_tip=None,
        ),
        DsmLogEntry(
            timestamp=now - timedelta(minutes=15),
            source="synolog",
            service="synoscgi_SYNO",
            severity=DsmAlertLevel.INFO,
            raw_message="User admin logged in from 192.168.178.50",
            eli5_explanation="Jemand hat das DSM-Webinterface geoeffnet",
            eli5_emoji="🌐",
            eli5_tip=None,
        ),
        DsmLogEntry(
            timestamp=now - timedelta(minutes=30),
            source="messages",
            service="synoindex",
            severity=DsmAlertLevel.INFO,
            raw_message="Starting media reindex for /volume1/photo",
            eli5_explanation="Das NAS durchsucht und indexiert neue Dateien",
            eli5_emoji="🔍",
            eli5_tip=None,
        ),
        DsmLogEntry(
            timestamp=now - timedelta(hours=1),
            source="messages",
            service="synologyd",
            severity=DsmAlertLevel.INFO,
            raw_message="Backup task 'Daily Backup' completed successfully",
            eli5_explanation="Ein Backup-Job laeuft gerade",
            eli5_emoji="💿",
            eli5_tip=None,
        ),
    ]


def _parse_severity(line: str) -> DsmAlertLevel:
    line_lower = line.lower()
    if any(kw in line_lower for kw in ["error", "fail", "crit", "emerg", "panic"]):
        return DsmAlertLevel.CRITICAL
    if any(kw in line_lower for kw in ["warn", "alert"]):
        return DsmAlertLevel.WARNING
    return DsmAlertLevel.INFO


def _match_eli5(message: str) -> tuple[str, str, str | None]:
    for pattern_def in DSM_ELI5_PATTERNS:
        if re.search(pattern_def["pattern"], message, re.IGNORECASE):
            return (
                pattern_def["eli5"],
                pattern_def["emoji"],
                pattern_def.get("tip"),
            )
    return ("Ein Systemeintrag wurde protokolliert", "📝", None)


def _parse_log_line(line: str, source: str) -> DsmLogEntry | None:
    if not line.strip():
        return None

    # Standard syslog format: "Mon DD HH:MM:SS hostname service: message"
    syslog_pattern = re.compile(
        r"^(\w{3}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2})\s+(\S+)\s+(\S+?)(?:\[\d+\])?:\s*(.*)$"
    )
    match = syslog_pattern.match(line)

    if match:
        timestamp_str, hostname, service, message = match.groups()
        # Parse timestamp (assume current year)
        try:
            current_year = datetime.utcnow().year
            timestamp = datetime.strptime(f"{current_year} {timestamp_str}", "%Y %b %d %H:%M:%S")
        except ValueError:
            timestamp = datetime.utcnow()
    else:
        timestamp = datetime.utcnow()
        service = "unknown"
        message = line

    severity = _parse_severity(message)
    eli5_explanation, eli5_emoji, eli5_tip = _match_eli5(message)

    return DsmLogEntry(
        timestamp=timestamp,
        source=source,
        service=service,
        severity=severity,
        raw_message=message,
        eli5_explanation=eli5_explanation,
        eli5_emoji=eli5_emoji,
        eli5_tip=eli5_tip,
        kb_url=None,
    )


def read_logs(lines: int = 100, dry_run: bool = False) -> list[DsmLogEntry]:
    """Read recent logs from DSM with ELI5 translations."""
    if _integration_mode() == "mock":
        return _mock_logs()[:lines]

    cfg = _dsm_settings()
    log_sources = cfg.get("log_sources", ["/var/log/messages"])
    results: list[DsmLogEntry] = []

    for log_source in log_sources:
        source_name = log_source.split("/")[-1]
        try:
            from app.services.dsm_monitor import _execute_dsm_cmd
            cmd = f"tail -n {lines} {log_source}"
            stdout, _ = _execute_dsm_cmd(cmd, dry_run)
            if stdout:
                for line in stdout.strip().split("\n"):
                    entry = _parse_log_line(line, source_name)
                    if entry:
                        results.append(entry)
        except Exception:
            pass

    # Sort by timestamp descending
    results.sort(key=lambda x: x.timestamp, reverse=True)
    return results[:lines]


def explain_log_text(text: str) -> list[DsmLogEntry]:
    """Parse and explain custom log text."""
    results: list[DsmLogEntry] = []
    for line in text.strip().split("\n"):
        entry = _parse_log_line(line, "custom")
        if entry:
            results.append(entry)
    return results
