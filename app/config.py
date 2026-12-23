"""Zentrale Konfiguration: liest alle Werte aus der .env-Datei."""
import os
from dotenv import load_dotenv

# .env aus dem Projektverzeichnis laden (eine Ebene ueber app/)
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))


def _required(name: str) -> str:
    """Liefert eine Pflichtvariable oder bricht mit klarer Meldung ab."""
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Pflicht-Umgebungsvariable {name} fehlt in der .env")
    return value


def _bool(name: str, default: bool = False) -> bool:
    """Liest einen Wahrheitswert (true/1/yes/on) aus der Umgebung."""
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


SECRET_KEY = _required("SECRET_KEY")

AD_SERVER = _required("AD_SERVER")
AD_BASE_DN = _required("AD_BASE_DN")
AD_BIND_USER = _required("AD_BIND_USER")
AD_BIND_PASSWORD = _required("AD_BIND_PASSWORD")
AD_CA_CERT = os.environ.get("AD_CA_CERT")
AD_REQUIRED_GROUP_DN = _required("AD_REQUIRED_GROUP_DN")

ZOOM_ACCOUNT_ID = _required("ZOOM_ACCOUNT_ID")
ZOOM_CLIENT_ID = _required("ZOOM_CLIENT_ID")
ZOOM_CLIENT_SECRET = _required("ZOOM_CLIENT_SECRET")
ZOOM_TOTAL_LICENSES = int(os.environ.get("ZOOM_TOTAL_LICENSES", "0"))

# --- Darstellung ------------------------------------------------------
# Optionales Logo ueber dem Anmeldeformular (Pfad relativ zu app/static/ oder absolute URL).
LOGO_PATH = os.environ.get("LOGO_PATH", "")
# Standard-Sprache: "de" oder "en". Nutzer kann oben rechts umschalten.
DEFAULT_LANGUAGE = os.environ.get("DEFAULT_LANGUAGE", "de").lower()
if DEFAULT_LANGUAGE not in ("de", "en"):
    DEFAULT_LANGUAGE = "de"

# --- Mail-Benachrichtigung (optional) --------------------------------
SMTP_ENABLED = _bool("SMTP_ENABLED", False)
SMTP_HOST = os.environ.get("SMTP_HOST", "")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
# "starttls" (Port 587), "ssl" (Port 465) oder "none" (unverschluesselt, nicht empfohlen)
SMTP_SECURITY = os.environ.get("SMTP_SECURITY", "starttls").lower()
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
SMTP_FROM = os.environ.get("SMTP_FROM", "")
SMTP_ADMIN_COPY = os.environ.get("SMTP_ADMIN_COPY", "")
SMTP_CA_CERT = os.environ.get("SMTP_CA_CERT") or None

if SMTP_ENABLED and (not SMTP_HOST or not SMTP_FROM):
    raise RuntimeError("SMTP_ENABLED=true erfordert SMTP_HOST und SMTP_FROM")

# --- Audit-Log ---------------------------------------------------------
# Leer lassen = nur journald/stderr. Sonst Pfad zur Logdatei.
AUDIT_LOG_FILE = os.environ.get("AUDIT_LOG_FILE", "")
