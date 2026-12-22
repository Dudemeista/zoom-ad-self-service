"""Flask-Webanwendung: Login per AD, danach Zoom-Account anlegen.

Jeder Vorgang wird im Audit-Log festgehalten (siehe audit.py). Nach erfolgreicher
Anlage wird zusaetzlich eine Bestaetigungsmail verschickt (siehe mailer.py).
"""
import threading
from flask import Flask, render_template, request
from flask_wtf.csrf import CSRFProtect
import config
import ad_auth
import zoom_api
import audit
import mailer

app = Flask(__name__)
app.config.update(
    SECRET_KEY=config.SECRET_KEY,
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)
CSRFProtect(app)
audit.setup()

# Sperre, damit die letzte Lizenz nicht doppelt vergeben wird.
# Hinweis: gilt pro Prozess -> gunicorn mit EINEM Worker (mehrere Threads) nutzen.
_create_lock = threading.Lock()


def _client_ip() -> str:
    """Quell-IP des Nutzers. nginx reicht sie in X-Real-IP durch (falls gesetzt)."""
    return request.headers.get("X-Real-IP") or request.remote_addr or ""


def _licenses():
    """Lizenzstatus holen; bei Zoom-Fehler None zurueckgeben."""
    try:
        return zoom_api.license_status()
    except Exception:
        return None


@app.route("/", methods=["GET", "POST"])
def index():
    message, level = None, None

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        ip = _client_ip()
        status, data = ad_auth.authenticate(username, password)

        if status == "bad_credentials":
            audit.event("BAD_CREDENTIALS", username, ip=ip)
            message, level = "Benutzername oder Passwort ist falsch.", "error"
        elif status == "not_in_group":
            audit.event("NOT_IN_GROUP", username, ip=ip)
            message, level = ("Sie sind nicht berechtigt, einen Zoom-Account "
                              "zu erhalten."), "error"
        elif status == "error":
            audit.event("ERROR", username, ip=ip, details="AD-Fehler")
            message, level = ("Technischer Fehler bei der Anmeldung. "
                              "Bitte spaeter erneut versuchen."), "error"
        elif not data["email"]:
            audit.event("NO_EMAIL", username, ip=ip)
            message, level = ("Im AD ist keine E-Mail-Adresse hinterlegt. "
                              "Bitte den Support kontaktieren."), "error"
        else:
            email = data["email"]
            with _create_lock:
                try:
                    if zoom_api.user_exists(email):
                        audit.event("ALREADY_EXISTS", username, email, ip)
                        message, level = ("Fuer Sie existiert bereits ein "
                                          "Zoom-Account."), "info"
                    else:
                        lic = zoom_api.license_status()
                        if lic["free"] <= 0:
                            audit.event("NO_LICENSE", username, email, ip)
                            message, level = ("Aktuell sind keine Zoom-Lizenzen "
                                              "mehr frei."), "error"
                        else:
                            zoom_api.create_user(data["first_name"],
                                                 data["last_name"],
                                                 email,
                                                 data["department"])
                            audit.event("CREATED", username, email, ip,
                                        f"Abteilung={data['department']}; "
                                        f"frei_vorher={lic['free']}")
                            message, level = ("Ihr Zoom-Account wurde angelegt. "
                                              "Bitte pruefen Sie Ihr E-Mail-"
                                              "Postfach."), "success"
                            # Mail ausserhalb der Fehlerlogik: scheitert der
                            # Versand, bleibt der Account trotzdem bestehen.
                            sent = mailer.send_account_created(
                                data["first_name"], data["last_name"], email)
                            if config.SMTP_ENABLED and not sent:
                                audit.event("MAIL_FAILED", username, email, ip)
                except Exception as exc:
                    audit.event("ERROR", username, email, ip,
                                f"Zoom-Fehler: {type(exc).__name__}")
                    message, level = ("Der Zoom-Account konnte nicht angelegt "
                                      "werden. Bitte spaeter erneut versuchen."), "error"

    return render_template("login.html", lic=_licenses(),
                           message=message, level=level)


if __name__ == "__main__":
    # Nur fuer lokale Tests; im Betrieb startet gunicorn die App.
    app.run(host="127.0.0.1", port=8000)
