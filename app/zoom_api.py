"""Zoom-Anbindung ueber Server-to-Server-OAuth."""
import time
import requests
import config

TOKEN_URL = "https://zoom.us/oauth/token"
API = "https://api.zoom.us/v2"

_token = {"value": None, "expires": 0.0}


def _get_token() -> str:
    """Holt (und cached) ein Access-Token."""
    if _token["value"] and time.time() < _token["expires"] - 30:
        return _token["value"]
    r = requests.post(
        TOKEN_URL,
        params={"grant_type": "account_credentials",
                "account_id": config.ZOOM_ACCOUNT_ID},
        auth=(config.ZOOM_CLIENT_ID, config.ZOOM_CLIENT_SECRET),
        timeout=15,
    )
    r.raise_for_status()
    j = r.json()
    _token["value"] = j["access_token"]
    _token["expires"] = time.time() + int(j.get("expires_in", 3600))
    return _token["value"]


def _headers() -> dict:
    return {"Authorization": f"Bearer {_get_token()}"}


def count_licensed_users() -> int:
    """Zaehlt Nutzer vom Typ 'Licensed' (type=2), inkl. ausstehender."""
    total, token = 0, None
    for status in ("active", "pending"):
        token = None
        while True:
            params = {"status": status, "page_size": 300}
            if token:
                params["next_page_token"] = token
            r = requests.get(f"{API}/users", headers=_headers(),
                             params=params, timeout=20)
            r.raise_for_status()
            j = r.json()
            total += sum(1 for u in j.get("users", []) if u.get("type") == 2)
            token = j.get("next_page_token")
            if not token:
                break
    return total


def license_status() -> dict:
    """Liefert gesamt/frei/belegt fuer die Anzeige mit LED."""
    used = count_licensed_users()
    total = config.ZOOM_TOTAL_LICENSES
    free = max(total - used, 0)
    return {"total": total, "used": used, "free": free}


def user_exists(email: str) -> bool:
    """Prueft, ob der Nutzer bereits in Zoom existiert."""
    r = requests.get(f"{API}/users/{email}", headers=_headers(), timeout=15)
    return r.status_code == 200


def create_user(first: str, last: str, email: str, department: str) -> None:
    """Legt den Account an (Einladungsmail) und setzt die Abteilung."""
    body = {
        "action": "create",
        "user_info": {"email": email, "first_name": first,
                      "last_name": last, "type": 2},
    }
    r = requests.post(f"{API}/users", headers=_headers(), json=body, timeout=20)
    r.raise_for_status()
    # Abteilung nachtragen
    if department:
        p = requests.patch(f"{API}/users/{email}", headers=_headers(),
                           json={"dept": department}, timeout=20)
        p.raise_for_status()
