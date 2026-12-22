"""Flask-Webanwendung: Login per AD, danach Zoom-Account anlegen."""
import threading
from flask import Flask, render_template, request
from flask_wtf.csrf import CSRFProtect
import config
import ad_auth
import zoom_api

app = Flask(__name__)
app.config.update(
    SECRET_KEY=config.SECRET_KEY,
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)
CSRFProtect(app)

# Sperre, damit die letzte Lizenz nicht doppelt vergeben wird.
# Hinweis: gilt pro Prozess -> gunicorn mit EINEM Worker (mehrere Threads) nutzen.
_create_lock = threading.Lock()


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
        status, data = ad_auth.authenticate(username, password)

        if status == "bad_credentials":
            message, level = "Benutzername oder Passwort ist falsch.", "error"
        elif status == "not_in_group":
            message, level = ("Sie sind nicht berechtigt, einen Zoom-Account "
                              "zu erhalten."), "error"
        elif status == "error":
            message, level = ("Technischer Fehler bei der Anmeldung. "
                              "Bitte spaeter erneut versuchen."), "error"
        elif not data["email"]:
            message, level = ("Im AD ist keine E-Mail-Adresse hinterlegt. "
                              "Bitte den Support kontaktieren."), "error"
        else:
            with _create_lock:
                try:
                    if zoom_api.user_exists(data["email"]):
                        message, level = ("Fuer Sie existiert bereits ein "
                                          "Zoom-Account."), "info"
                    else:
                        lic = zoom_api.license_status()
                        if lic["free"] <= 0:
                            message, level = ("Aktuell sind keine Zoom-Lizenzen "
                                              "mehr frei."), "error"
                        else:
                            zoom_api.create_user(data["first_name"],
                                                 data["last_name"],
                                                 data["email"],
                                                 data["department"])
                            message, level = ("Ihr Zoom-Account wurde angelegt. "
                                              "Bitte pruefen Sie Ihr E-Mail-"
                                              "Postfach."), "success"
                except Exception:
                    message, level = ("Der Zoom-Account konnte nicht angelegt "
                                      "werden. Bitte spaeter erneut versuchen."), "error"

    return render_template("login.html", lic=_licenses(),
                           message=message, level=level)


if __name__ == "__main__":
    # Nur fuer lokale Tests; im Betrieb startet gunicorn die App.
    app.run(host="127.0.0.1", port=8000)
