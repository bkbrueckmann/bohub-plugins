"""
DSM Knowledge Base: Erkennt DSM-Begriffe, UI-Elemente und Konzepte
und liefert ausführliche ELI5-Erklärungen mit Synology KB-Links.

Wird verwendet wenn der User kein Syslog eingibt, sondern:
- Text von einem DSM-UI-Element (Erkläre mir)
- Eine allgemeine Frage zum NAS
- Einen DSM-Menüpunkt oder Einstellung
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import structlog

logger = structlog.get_logger("bohub.dsm_knowledge")

# Synology KB Basis-URL
KB_BASE = "https://kb.synology.com/de-de/DSM"


@dataclass
class DsmKnowledge:
    """Wissenseintrag über ein DSM-Konzept."""

    keyword: str
    title: str
    explanation: str
    emoji: str
    tip: str | None = None
    dsm_context: str | None = None
    kb_url: str | None = None
    kb_search_term: str | None = None


# -----------------------------------------------------------------------
# Synology KB URL-Mapper: Log-Thema → passende KB-Hilfeseite
# -----------------------------------------------------------------------
KB_URLS: dict[str, str] = {
    # Sicherheit
    "firewall": f"{KB_BASE}/help/DSM/AdminCenter/connection_security_firewall?version=7",
    "auto_block": f"{KB_BASE}/help/DSM/AdminCenter/connection_security_autoblock?version=7",
    "certificate": f"{KB_BASE}/help/DSM/AdminCenter/connection_certificate?version=7",
    "2fa": f"{KB_BASE}/help/DSM/AdminCenter/account_options?version=7",
    "security": f"{KB_BASE}/help/DSM/AdminCenter/connection_security_dos?version=7",
    "login": f"{KB_BASE}/help/DSM/AdminCenter/connection_login_style?version=7",
    # Speicher
    "storage": f"{KB_BASE}/help/DSM/AdminCenter/system_info_storage?version=7",
    "smart": f"{KB_BASE}/help/DSM/AdminCenter/system_info_storage?version=7",
    "raid": f"{KB_BASE}/help/DSM/StorageManager/storage_pool_what_is_storage_pool?version=7",
    "volume": f"{KB_BASE}/help/DSM/StorageManager/volume?version=7",
    "shr": f"{KB_BASE}/help/DSM/StorageManager/storage_pool_what_is_storage_pool?version=7",
    "disk": f"{KB_BASE}/help/DSM/StorageManager/disk?version=7",
    # Netzwerk
    "network": f"{KB_BASE}/help/DSM/AdminCenter/connection_network_general?version=7",
    "dns": f"{KB_BASE}/help/DSM/AdminCenter/connection_network_general?version=7",
    "ddns": f"{KB_BASE}/help/DSM/AdminCenter/connection_ddns?version=7",
    "vpn": f"{KB_BASE}/help/VPNCenter/vpn_setup?version=7",
    "quickconnect": f"{KB_BASE}/help/DSM/AdminCenter/connection_quickconnect?version=7",
    # Backup
    "backup": f"{KB_BASE}/help/HyperBackup/data_backup_create?version=7",
    "hyper_backup": f"{KB_BASE}/help/HyperBackup/data_backup_create?version=7",
    "snapshot": f"{KB_BASE}/help/SnapshotReplication/snapshots?version=7",
    # Benutzer & Rechte
    "user": f"{KB_BASE}/help/DSM/AdminCenter/file_user_create?version=7",
    "permission": f"{KB_BASE}/help/DSM/AdminCenter/file_share_privilege?version=7",
    "shared_folder": f"{KB_BASE}/help/DSM/AdminCenter/file_share_create?version=7",
    "group": f"{KB_BASE}/help/DSM/AdminCenter/file_group_create?version=7",
    # Pakete & Dienste
    "package": f"{KB_BASE}/help/DSM/PkgManApp/PackageCenter_desc?version=7",
    "docker": f"{KB_BASE}/help/ContainerManager/docker_container?version=7",
    "container": f"{KB_BASE}/help/ContainerManager/docker_container?version=7",
    # System
    "notification": f"{KB_BASE}/help/DSM/AdminCenter/system_notification_email?version=7",
    "update": f"{KB_BASE}/help/DSM/AdminCenter/system_dsmupdate?version=7",
    "task_scheduler": f"{KB_BASE}/help/DSM/AdminCenter/system_taskscheduler?version=7",
    "resource_monitor": f"{KB_BASE}/help/DSM/AdminCenter/system_info_resource?version=7",
    "log_center": f"{KB_BASE}/help/LogCenter/logcenter_desc?version=7",
    "ssh": f"{KB_BASE}/help/DSM/AdminCenter/system_terminal?version=7",
    # File Station
    "file_station": f"{KB_BASE}/help/FileStation/file_station_overall?version=7",
    # Drive
    "synology_drive": f"{KB_BASE}/help/SynologyDrive/drive_desc?version=7",
    # Surveillance
    "surveillance": f"{KB_BASE}/help/SurveillanceStation/surveillance_station?version=7",
    # Photos
    "photos": f"{KB_BASE}/help/SynologyPhotos/photos_desc?version=7",
    # Memory
    "memory": f"{KB_BASE}/help/DSM/AdminCenter/system_info_resource?version=7",
    "ram": f"{KB_BASE}/help/DSM/AdminCenter/system_info_resource?version=7",
}


def get_kb_url(topic: str) -> str | None:
    """Gibt die passende Synology KB-URL für ein Thema zurück."""
    topic_lower = topic.lower()
    for key, url in KB_URLS.items():
        if key in topic_lower:
            return url
    return None


def get_kb_search_url(query: str) -> str:
    """Generiert eine Synology KB-Suchlink für den gegebenen Term."""
    encoded = query.replace(" ", "+")
    return f"https://kb.synology.com/de-de/search?query={encoded}"


# -----------------------------------------------------------------------
# DSM-Konzept-Datenbank: Keywords → Ausführliche Erklärungen
# -----------------------------------------------------------------------
DSM_CONCEPTS: list[dict] = [
    # ── Systemsteuerung ──────────────────────────────────────────────
    {
        "patterns": [r"systemsteuerung|control\s*panel|admin\s*center"],
        "title": "Systemsteuerung (Control Panel)",
        "explanation": (
            "Die Systemsteuerung ist das Herzstück deines Synology NAS – hier "
            "verwaltest du alles: Netzwerk, Benutzer, Sicherheit, Benachrichtigungen, "
            "Updates und mehr. Du findest sie über das Hauptmenü (das Quadrat-Symbol "
            "oben links in DSM). Die Systemsteuerung ist vergleichbar mit der "
            "Systemeinstellungen-App auf deinem Computer oder Handy – nur eben für "
            "dein NAS. Jede Einstellung hier hat direkte Auswirkungen auf die "
            "Sicherheit und Funktionalität deines gesamten Netzwerk-Speichers."
        ),
        "emoji": "⚙️",
        "tip": "Gehe regelmäßig die Sicherheits-Einstellungen durch: Firewall, Auto-Block, 2-Faktor-Authentifizierung und Benachrichtigungen.",
        "dsm_context": "DSM Hauptmenü → Systemsteuerung. Hier gibt es ca. 20 Unterbereiche von Netzwerk über Benutzer bis hin zu Updates. Tipp: Im 'Erweiterten Modus' werden alle Optionen angezeigt.",
        "kb_topic": "security",
    },
    # ── Paket-Zentrum ────────────────────────────────────────────────
    {
        "patterns": [r"paket.?zentrum|package\s*center|pakete"],
        "title": "Paket-Zentrum (Package Center)",
        "explanation": (
            "Das Paket-Zentrum ist der App-Store deines Synology NAS. Hier kannst du "
            "zusätzliche Programme installieren, wie z.B. Docker/Container Manager, "
            "Surveillance Station, Synology Drive, Media Server und vieles mehr. "
            "Genau wie bei einem Smartphone-App-Store lädst du hier Software herunter "
            "und installierst sie mit einem Klick. Synology pflegt die offiziellen "
            "Pakete und stellt Sicherheitsupdates bereit. Du kannst auch Community-"
            "Quellen (wie SynoCommunity) hinzufügen für zusätzliche Software."
        ),
        "emoji": "📦",
        "tip": "Aktiviere automatische Updates für installierte Pakete. Deaktiviere Pakete die du nicht nutzt – sie verbrauchen RAM und CPU.",
        "dsm_context": "DSM Hauptmenü → Paket-Zentrum. Unter 'Installiert' siehst du alle aktiven Pakete. Unter 'Einstellungen' → 'Paketquellen' kannst du SynoCommunity hinzufügen.",
        "kb_topic": "package",
    },
    # ── Speicher-Manager ─────────────────────────────────────────────
    {
        "patterns": [r"speicher.?manager|storage\s*manager|volume|raid|shr|datentr[äa]ger|festplatte|hdd|ssd|disk"],
        "title": "Speicher-Manager (Storage Manager)",
        "explanation": (
            "Der Speicher-Manager zeigt dir alles über deine Festplatten, RAID-Verbünde "
            "und Volumes. Ein Volume ist wie eine große Partition, auf der deine Daten "
            "liegen. RAID (oder Synologys eigenes SHR) sorgt dafür, dass deine Daten "
            "geschützt sind, selbst wenn eine Festplatte kaputt geht – wie ein "
            "Sicherheitsnetz für deine Dateien. Hier siehst du den Gesundheitszustand "
            "jeder Festplatte (SMART-Werte), wie viel Speicher belegt ist, und ob "
            "es Probleme gibt. Wenn hier etwas rot leuchtet, solltest du SOFORT "
            "handeln – das betrifft die Sicherheit deiner Daten!"
        ),
        "emoji": "💾",
        "tip": "Aktiviere S.M.A.R.T.-Tests: schnell (wöchentlich) und erweitert (monatlich). Halte mindestens 10-15% freien Speicher auf jedem Volume.",
        "dsm_context": "DSM → Speicher-Manager. Überblick zeigt den Gesamtzustand. Unter HDD/SSD siehst du jede einzelne Platte mit Temperatur, Betriebsstunden und SMART-Status.",
        "kb_topic": "storage",
    },
    # ── Ressourcen-Monitor ───────────────────────────────────────────
    {
        "patterns": [r"ressourcen.?monitor|resource\s*monitor|cpu|arbeitsspeicher|ram|auslastung|performance"],
        "title": "Ressourcen-Monitor (Resource Monitor)",
        "explanation": (
            "Der Ressourcen-Monitor ist wie der Task-Manager auf deinem Computer – "
            "er zeigt dir in Echtzeit, wie stark dein NAS ausgelastet ist: CPU-Nutzung, "
            "Arbeitsspeicher (RAM), Netzwerk-Durchsatz und Festplatten-Aktivität. "
            "Wenn dein NAS langsam wird, schau hier zuerst nach welcher Dienst die "
            "meisten Ressourcen verbraucht. Docker-Container, Surveillance Station, "
            "Medienindexierung und Active Backup sind typische Ressourcenfresser."
        ),
        "emoji": "📊",
        "tip": "Wenn RAM dauerhaft über 80% liegt: Ungenutzte Pakete deaktivieren oder RAM-Upgrade in Betracht ziehen.",
        "dsm_context": "DSM → Ressourcen-Monitor. Zeigt CPU, RAM, Netzwerk und Disk als Live-Graphen. Unter 'Prozess' siehst du welche Programme wie viel verbrauchen.",
        "kb_topic": "resource_monitor",
    },
    # ── Benutzer ─────────────────────────────────────────────────────
    {
        "patterns": [r"benutzer|user|account|konto|anmeld|login|passwort|password"],
        "title": "Benutzerverwaltung",
        "explanation": (
            "Hier verwaltest du wer auf dein NAS zugreifen darf und was sie tun "
            "dürfen. Jeder Benutzer bekommt eigene Zugangsdaten und Berechtigungen – "
            "wie Schlüssel für verschiedene Räume. WICHTIG: Deaktiviere den Standard-"
            "'admin'-Account und erstelle stattdessen einen eigenen Admin mit anderem "
            "Namen. Das schützt gegen automatisierte Angriffe die immer zuerst "
            "'admin' und 'root' probieren."
        ),
        "emoji": "👤",
        "tip": "Standard-Admin deaktivieren, eigenen Admin erstellen, 2-Faktor-Authentifizierung für alle Admin-Konten aktivieren!",
        "dsm_context": "DSM → Systemsteuerung → Benutzer und Gruppe. Hier Benutzer anlegen, Rechte vergeben und 2FA erzwingen.",
        "kb_topic": "user",
    },
    # ── Gemeinsamer Ordner ───────────────────────────────────────────
    {
        "patterns": [r"gemeinsame[rs]?\s*ordner|shared\s*folder|freigabe|smb|cifs|netzlaufwerk"],
        "title": "Gemeinsame Ordner (Shared Folders)",
        "explanation": (
            "Gemeinsame Ordner sind die Hauptverzeichnisse auf deinem NAS, die du "
            "im Netzwerk freigeben kannst. Jeder gemeinsame Ordner kann eigene "
            "Berechtigungen haben – so bestimmst du wer lesen, schreiben oder gar "
            "nichts darf. Du kannst sie als Netzlaufwerk auf deinem Computer "
            "einbinden (Windows: Netzlaufwerk verbinden, Mac: Finder → Mit Server "
            "verbinden). Gemeinsame Ordner können auch verschlüsselt werden – dann "
            "sind die Daten selbst dann geschützt wenn jemand die Festplatte klaut."
        ),
        "emoji": "📁",
        "tip": "Aktiviere den Papierkorb für jeden gemeinsamen Ordner – versehentlich gelöschte Dateien können so wiederhergestellt werden.",
        "dsm_context": "DSM → Systemsteuerung → Gemeinsamer Ordner. Hier Ordner anlegen, Berechtigungen setzen. Der Pfad auf dem NAS ist /volume1/<ordnername>.",
        "kb_topic": "shared_folder",
    },
    # ── Sicherheit & Firewall ────────────────────────────────────────
    {
        "patterns": [r"sicherheit|security|firewall|schutz|auto.?block|blockier|gesperrt|ip.?block"],
        "title": "Sicherheitseinstellungen",
        "explanation": (
            "Die Sicherheitseinstellungen sind der Türsteher deines NAS. Hier "
            "konfigurierst du: Auto-Block (sperrt IPs nach X fehlgeschlagenen Anmeldungen), "
            "die Firewall (welche IPs/Länder dürfen zugreifen), DoS-Schutz, und "
            "2-Faktor-Authentifizierung. Ein richtig konfiguriertes Synology NAS "
            "ist sehr sicher – aber nur wenn du diese Einstellungen auch aktivierst! "
            "Besonders wichtig wenn dein NAS aus dem Internet erreichbar ist."
        ),
        "emoji": "🛡️",
        "tip": "Checkliste: 1) Auto-Block AN, 2) Firewall AN mit Geo-Blocking, 3) 2FA für Admin, 4) Ports 5000/5001 NICHT direkt ins Internet, 5) DSM-Updates automatisch.",
        "dsm_context": "DSM → Systemsteuerung → Sicherheit. Hier unter 'Schutz', 'Konto', 'Firewall' und 'Zertifikat' alle wichtigen Einstellungen.",
        "kb_topic": "security",
    },
    # ── Hyper Backup ─────────────────────────────────────────────────
    {
        "patterns": [r"hyper\s*backup|backup|sicherung|datensicherung|wiederherstellung|restore"],
        "title": "Hyper Backup (Datensicherung)",
        "explanation": (
            "Hyper Backup ist Synologys Backup-Lösung – damit sicherst du deine "
            "Daten auf externe Festplatten, andere NAS-Geräte, oder in die Cloud "
            "(Synology C2, AWS S3, etc.). Es unterstützt Versionierung (mehrere "
            "Zeitpunkte aufbewahren), Verschlüsselung und Integritätsprüfung. "
            "WICHTIG: Ein Backup ist nur dann gut, wenn du es auch testen kannst! "
            "Hyper Backup bietet einen 'Backup-Integrität prüfen'-Knopf – nutze ihn "
            "regelmäßig. Und denke an die 3-2-1-Regel: 3 Kopien, 2 verschiedene "
            "Medien, 1 Kopie an einem anderen Ort."
        ),
        "emoji": "💿",
        "tip": "3-2-1 Backup-Regel: NAS + externe USB-Festplatte + Cloud. Teste vierteljährlich ob die Wiederherstellung funktioniert!",
        "dsm_context": "DSM → Hyper Backup. Neue Aufgabe erstellen unter '+'. Benachrichtigungen einrichten damit du sofort weißt wenn ein Backup fehlschlägt.",
        "kb_topic": "backup",
    },
    # ── Docker / Container Manager ───────────────────────────────────
    {
        "patterns": [r"docker|container\s*manager|container|image|portainer"],
        "title": "Container Manager (Docker)",
        "explanation": (
            "Der Container Manager (früher 'Docker') ermöglicht es dir, zusätzliche "
            "Software in isolierten Containern auf deinem NAS zu betreiben – wie "
            "kleine virtuelle Computer innerhalb deines NAS. Damit kannst du "
            "Programme installieren die Synology nicht offiziell anbietet: "
            "Home Assistant, Pi-hole, Nextcloud, Plex, und vieles mehr. "
            "Container teilen sich die Ressourcen deines NAS (CPU, RAM), sind aber "
            "voneinander und vom DSM-System isoliert."
        ),
        "emoji": "🐳",
        "tip": "Achte auf RAM-Verbrauch der Container. Images regelmäßig aktualisieren (Sicherheitsupdates!). Docker Compose nutzen für komplexe Setups.",
        "dsm_context": "DSM → Container Manager. Unter 'Container' siehst du laufende Container. 'Image' zeigt heruntergeladene Images. 'Projekt' für Docker-Compose-Stacks.",
        "kb_topic": "container",
    },
    # ── Netzwerk ─────────────────────────────────────────────────────
    {
        "patterns": [r"netzwerk|network|ip.?adresse|gateway|dns|dhcp|vlan|proxy|port"],
        "title": "Netzwerk-Einstellungen",
        "explanation": (
            "Die Netzwerk-Einstellungen bestimmen wie dein NAS mit dem Rest der Welt "
            "kommuniziert. Hier konfigurierst du die IP-Adresse (fest oder per DHCP), "
            "den DNS-Server (übersetzt Webadressen in IP-Nummern), das Gateway "
            "(meistens dein Router/FritzBox), und optionale Features wie Link "
            "Aggregation (zwei Netzwerkkabel gleichzeitig nutzen) oder VLANs. "
            "Eine feste IP-Adresse ist empfohlen – sonst ändert sich die Adresse "
            "des NAS nach jedem Router-Neustart."
        ),
        "emoji": "🌐",
        "tip": "Feste IP vergeben! Beispiel: 192.168.178.200. DNS auf 1.1.1.1 oder 8.8.8.8 setzen als Fallback.",
        "dsm_context": "DSM → Systemsteuerung → Netzwerk. Unter 'Netzwerk-Interface' IP-Einstellungen, unter 'Allgemein' DNS und Gateway.",
        "kb_topic": "network",
    },
    # ── File Station ─────────────────────────────────────────────────
    {
        "patterns": [r"file\s*station|datei|dateien|ordner|explorer|dateimanager"],
        "title": "File Station (Dateimanager)",
        "explanation": (
            "File Station ist der Dateimanager deines NAS – wie der Windows Explorer "
            "oder Mac Finder, aber direkt im Browser. Hier kannst du Dateien "
            "hochladen, herunterladen, verschieben, kopieren, umbenennen und teilen. "
            "Du kannst auch Freigabelinks erstellen, die du per E-Mail verschicken "
            "kannst – mit optionalem Passwortschutz und Ablaufdatum."
        ),
        "emoji": "📂",
        "tip": "Rechtsklick auf eine Datei → 'Freigabelink erstellen' für einfaches Teilen ohne FTP-Zugang.",
        "dsm_context": "DSM → File Station. Drag & Drop funktioniert. Rechtsklick für Optionen. Papierkorb unter jedem Shared Folder findest du als #recycle.",
        "kb_topic": "file_station",
    },
    # ── Synology Drive ───────────────────────────────────────────────
    {
        "patterns": [r"synology\s*drive|drive\s*client|cloud\s*station|synchron"],
        "title": "Synology Drive",
        "explanation": (
            "Synology Drive ist deine private Dropbox/Google Drive Alternative. "
            "Installiere den Synology Drive Client auf deinem Computer und Handy – "
            "deine Dateien werden automatisch mit dem NAS synchronisiert. Anders als "
            "bei Dropbox liegen deine Daten auf DEINEM NAS, nicht bei einem fremden "
            "Anbieter. Du hast die volle Kontrolle über deine Daten und unbegrenzten "
            "Speicherplatz (so viel wie dein NAS hat)."
        ),
        "emoji": "☁️",
        "tip": "Synology Drive Admin-Konsole: Versionierung aktivieren (bis zu 32 Versionen). So kannst du versehentlich überschriebene Dateien wiederherstellen.",
        "dsm_context": "DSM → Synology Drive Admin-Konsole für Server-Einstellungen. Auf dem PC: Synology Drive Client installieren und Ordner zum Synchronisieren auswählen.",
        "kb_topic": "synology_drive",
    },
    # ── DDNS / QuickConnect ──────────────────────────────────────────
    {
        "patterns": [r"ddns|quickconnect|fernzugriff|remote|extern|von\s*au[sß]en|unterwegs"],
        "title": "Fernzugriff (DDNS & QuickConnect)",
        "explanation": (
            "Fernzugriff ermöglicht es dir, von unterwegs auf dein NAS zuzugreifen. "
            "Es gibt zwei Wege: QuickConnect (einfach, Synology leitet den Verkehr "
            "über ihre Server) und DDNS (direkter Zugriff über deine eigene Adresse "
            "wie dein-name.synology.me). QuickConnect ist einfacher einzurichten, "
            "DDNS ist schneller. WICHTIG: Fernzugriff bedeutet auch Angriffsfläche! "
            "Aktiviere unbedingt 2FA, starke Passwörter und die Firewall."
        ),
        "emoji": "🌍",
        "tip": "QuickConnect für Einsteiger. Wenn möglich: VPN (Synology VPN Server) statt Ports ins Internet freigeben – viel sicherer!",
        "dsm_context": "DSM → Systemsteuerung → Externer Zugriff. Hier DDNS und QuickConnect konfigurieren. Empfehlung: Synology VPN Server Paket für sicheren Fernzugriff.",
        "kb_topic": "quickconnect",
    },
    # ── Log-Center ───────────────────────────────────────────────────
    {
        "patterns": [r"log.?center|protokoll|systemlog|log|protokolle|verlauf"],
        "title": "Log-Center (Protokolle)",
        "explanation": (
            "Das Log-Center sammelt alle Systemereignisse deines NAS – wie ein "
            "Tagebuch das alles aufschreibt was passiert: Anmeldungen, Fehler, "
            "Warnungen, Dateiänderungen und mehr. Hier kannst du nach Problemen "
            "suchen, verdächtige Aktivitäten erkennen und den Systemzustand "
            "überwachen. Es gibt Filter nach Zeitraum, Schweregrad (Info/Warnung/"
            "Fehler) und Dienst-Typ."
        ),
        "emoji": "📋",
        "tip": "Regelmäßig die 'Verbindung'-Logs prüfen – dort siehst du wer sich wann von welcher IP angemeldet hat.",
        "dsm_context": "DSM → Log-Center. Tabs: Allgemein, Verbindung, Dateiübertragung, Drive. Der bohub ELI5-Service kann diese Logs automatisch für dich übersetzen!",
        "kb_topic": "log_center",
    },
    # ── Benachrichtigungen ───────────────────────────────────────────
    {
        "patterns": [r"benachrichtigung|notification|e-?mail|alarm|warnung|push|meldung"],
        "title": "Benachrichtigungen",
        "explanation": (
            "Benachrichtigungen informieren dich sofort wenn auf deinem NAS etwas "
            "Wichtiges passiert – per E-Mail, Push-Nachricht oder SMS. Das ist wie "
            "eine Alarmanlage für dein NAS: Du wirst gewarnt bei Festplattenfehlern, "
            "fehlgeschlagenen Backups, Sicherheitsvorfällen und mehr. UNBEDINGT "
            "einrichten – sonst merkst du Probleme erst wenn es zu spät ist!"
        ),
        "emoji": "🔔",
        "tip": "E-Mail-Benachrichtigungen sind das Minimum! Gmail funktioniert als SMTP. Push über Synology-Konto für Smartphone.",
        "dsm_context": "DSM → Systemsteuerung → Benachrichtigung. E-Mail-Server konfigurieren (z.B. Gmail SMTP), Regeln festlegen welche Events benachrichtigt werden.",
        "kb_topic": "notification",
    },
    # ── Update & Wiederherstellung ───────────────────────────────────
    {
        "patterns": [r"update|aktualisier|dsm\s*version|wiederherstellung|firmware"],
        "title": "DSM Updates",
        "explanation": (
            "DSM-Updates halten dein NAS sicher und stabil. Synology veröffentlicht "
            "regelmäßig Sicherheitspatches und neue Funktionen. WICHTIG: Vor jedem "
            "Major-Update (z.B. DSM 7.1 → 7.2) unbedingt ein vollständiges Backup "
            "machen! Sicherheitspatches (Minor-Updates) können automatisch installiert "
            "werden – das ist empfohlen. Major-Updates lieber manuell nach Erfahrungs-"
            "berichten anderer Nutzer."
        ),
        "emoji": "🔄",
        "tip": "Automatische Installation für Sicherheitsupdates aktivieren. Bei Major-Updates: 1-2 Wochen warten und Community-Feedback lesen.",
        "dsm_context": "DSM → Systemsteuerung → Update & Wiederherstellung. Hier DSM-Version prüfen, Updates installieren und den Update-Zeitplan einstellen.",
        "kb_topic": "update",
    },
    # ── Aufgabenplaner ───────────────────────────────────────────────
    {
        "patterns": [r"aufgabenplaner|task\s*scheduler|geplante?\s*aufgabe|cron|zeitplan"],
        "title": "Aufgabenplaner (Task Scheduler)",
        "explanation": (
            "Der Aufgabenplaner führt automatisch Aufgaben zu bestimmten Zeiten aus – "
            "wie ein Wecker der Skripte startet. Hier kannst du automatische "
            "Papierkorb-Leerungen, Skript-Ausführungen, Dienst-Neustarts und mehr "
            "einrichten. Synology nutzt intern auch Aufgabenplaner-Jobs für System-"
            "wartung wie die Medienindexierung."
        ),
        "emoji": "⏰",
        "tip": "Nützliche geplante Aufgaben: Papierkorb-Leerung (wöchentlich), Dienst-Neustart bei Bedarf, Benutzerdefinierte Skripte für Wartungsarbeiten.",
        "dsm_context": "DSM → Systemsteuerung → Aufgabenplaner. Task-Typ auswählen (Geplant, Durch Ereignis ausgelöst, Beim Booten), Zeitplan festlegen, Befehl eingeben.",
        "kb_topic": "task_scheduler",
    },
    # ── SSH / Terminal ───────────────────────────────────────────────
    {
        "patterns": [r"ssh|terminal|kommandozeile|shell|putty|befehl"],
        "title": "SSH / Terminal-Zugang",
        "explanation": (
            "SSH ist ein verschlüsselter Fernzugang zur Kommandozeile deines NAS. "
            "Damit kannst du direkt Linux-Befehle auf deinem NAS ausführen – wie "
            "ein Profi-Werkzeug. Die meisten DSM-Funktionen erreichst du bequemer "
            "über die Web-Oberfläche, aber für manche Aufgaben (Docker-Compose, "
            "Diagnose, Konfigurationsdateien bearbeiten) ist SSH unverzichtbar."
        ),
        "emoji": "💻",
        "tip": "SSH nur aktivieren wenn nötig. Standard-Port 22 auf einen anderen Port ändern. Nur Key-basierte Anmeldung (ohne Passwort) für maximale Sicherheit.",
        "dsm_context": "DSM → Systemsteuerung → Terminal & SNMP → Terminal aktivieren. Dann via PuTTY (Windows) oder Terminal (Mac/Linux): ssh admin@192.168.178.200",
        "kb_topic": "ssh",
    },
    # ── Zertifikat / HTTPS ───────────────────────────────────────────
    {
        "patterns": [r"zertifikat|certificate|https|ssl|tls|verschl[üu]ssel|let.?s?\s*encrypt"],
        "title": "SSL-Zertifikate & HTTPS",
        "explanation": (
            "Ein SSL-Zertifikat verschlüsselt die Verbindung zwischen deinem Browser "
            "und dem NAS – das Schloss-Symbol im Browser. Ohne Zertifikat werden "
            "deine Zugangsdaten unverschlüsselt übertragen! Synology unterstützt "
            "kostenlose Let's Encrypt Zertifikate, die sich automatisch erneuern. "
            "WICHTIG für jeden der sein NAS aus dem Internet erreichbar macht."
        ),
        "emoji": "🔐",
        "tip": "Let's Encrypt einrichten: DSM → Systemsteuerung → Sicherheit → Zertifikat → Hinzufügen → Let's Encrypt. Voraussetzung: Port 80 muss erreichbar sein.",
        "dsm_context": "DSM → Systemsteuerung → Sicherheit → Zertifikat. Hier Zertifikate verwalten, erneuern und Diensten zuweisen.",
        "kb_topic": "certificate",
    },
]

# Vorkompilierte Patterns
_COMPILED_CONCEPTS: list[tuple[list[re.Pattern[str]], dict]] = [
    (
        [re.compile(p, re.IGNORECASE) for p in entry["patterns"]],
        entry,
    )
    for entry in DSM_CONCEPTS
]


def lookup_dsm_concept(text: str) -> DsmKnowledge | None:
    """
    Sucht nach DSM-Konzepten im gegebenen Text.

    Args:
        text: Beliebiger Text (UI-Element, Frage, Menüpunkt)

    Returns:
        DsmKnowledge oder None wenn kein Konzept erkannt.
    """
    text_lower = text.lower()

    for patterns, entry in _COMPILED_CONCEPTS:
        for pattern in patterns:
            if pattern.search(text_lower):
                kb_topic = entry.get("kb_topic", "")
                kb_url = KB_URLS.get(kb_topic)
                search_term = entry.get("title", text[:50])

                return DsmKnowledge(
                    keyword=search_term,
                    title=entry["title"],
                    explanation=entry["explanation"],
                    emoji=entry["emoji"],
                    tip=entry.get("tip"),
                    dsm_context=entry.get("dsm_context"),
                    kb_url=kb_url,
                    kb_search_term=search_term,
                )

    # Fallback: Kein Konzept erkannt, aber KB-Suchlink generieren
    return None


def lookup_or_search(text: str) -> DsmKnowledge:
    """
    Sucht nach DSM-Konzepten oder generiert einen KB-Suchlink.

    Gibt immer ein Ergebnis zurück – im Worst Case mit einem
    KB-Suchlink für den gegebenen Text.
    """
    result = lookup_dsm_concept(text)
    if result:
        return result

    # Fallback: Generische Erklärung mit KB-Suchlink
    search_term = text.strip()[:80]
    return DsmKnowledge(
        keyword=search_term,
        title="DSM Element",
        explanation=(
            f'Du hast nach "{search_term}" gefragt. Das konnte ich nicht direkt '
            f"in meiner Wissensdatenbank finden, aber ich habe einen Link zur "
            f"Synology-Hilfe erstellt wo du mehr Informationen findest. "
            f"Die Synology Knowledge Base enthält ausführliche Anleitungen zu "
            f"allen DSM-Funktionen – oft mit Schritt-für-Schritt-Screenshots."
        ),
        emoji="🔍",
        tip="Versuche es auch mit dem genauen DSM-Menünamen (z.B. 'Systemsteuerung', 'Speicher-Manager', 'Hyper Backup').",
        dsm_context="Synology Knowledge Center: Die offizielle Hilfe-Datenbank für alle DSM-Funktionen, Pakete und Fehlerbehebung.",
        kb_url=get_kb_search_url(search_term),
        kb_search_term=search_term,
    )
