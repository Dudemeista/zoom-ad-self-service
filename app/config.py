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
