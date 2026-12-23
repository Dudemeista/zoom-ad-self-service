"""Flask-Webanwendung: Login per AD, danach Zoom-Account anlegen.

Jeder Vorgang wird im Audit-Log festgehalten (siehe audit.py). Nach erfolgreicher
Anlage wird zusaetzlich eine Bestaetigungsmail verschickt (siehe mailer.py).
"""
import threading
from flask import Flask, render_template, request, session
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

# Texte fuer die Oberflaeche. Schluessel werden in login.html verwendet.
TEXTS = {
    "de": {
        "title": "Zoom-Account beantragen",
        "info_summary": "Was ist dieses Portal?",
        "info_text": ("Ueber dieses Portal koennen Sie sich mit Ihrem AD-Konto "
                      "anmelden und einen Zoom-Account erhalten, sofern Sie "
                      "berechtigt sind und noch eine Lizenz frei ist."),
        "licenses_total": "Lizenzen gesamt",
        "licenses_free": "frei",
        "license_unavailable": "Lizenzstatus derzeit nicht verfuegbar.",
        "label_username": "AD-Benutzername",
        "label_password": "Passwort",
        "button_submit": "Anmelden & Account anlegen",
        "msg_bad_credentials": "Benutzername oder Passwort ist falsch.",
        "msg_not_in_group": "Sie sind nicht berechtigt, einen Zoom-Account zu erhalten.",
        "msg_ad_error": "Technischer Fehler bei der Anmeldung. Bitte spaeter erneut versuchen.",
        "msg_no_email": "Im AD ist keine E-Mail-Adresse hinterlegt. Bitte den Support kontaktieren.",
        "msg_already_exists": "Fuer Sie existiert bereits ein Zoom-Account.",
        "msg_no_license": "Aktuell sind keine Zoom-Lizenzen mehr frei.",
        "msg_created": "Ihr Zoom-Account wurde angelegt. Bitte pruefen Sie Ihr E-Mail-Postfach.",
        "msg_zoom_error": "Der Zoom-Account konnte nicht angelegt werden. Bitte spaeter erneut versuchen.",
    },
    "en": {
        "title": "Request Zoom account",
        "info_summary": "What is this portal?",
        "info_text": ("With this portal you can sign in with your AD account and "
                      "receive a Zoom account, provided you are authorized and "
                      "a license is still available."),
        "licenses_total": "Licenses total",
        "licenses_free": "free",
        "license_unavailable": "License status currently unavailable.",
        "label_username": "AD username",
        "label_password": "Password",
        "button_submit": "Sign in & create account",
        "msg_bad_credentials": "Username or password is incorrect.",
        "msg_not_in_group": "You are not authorized to receive a Zoom account.",
        "msg_ad_error": "Technical error during sign-in. Please try again later.",
        "msg_no_email": "No email address is stored in AD. Please contact support.",
        "msg_already_exists": "A Zoom account already exists for you.",
        "msg_no_license": "Currently no Zoom licenses are free.",
        "msg_created": "Your Zoom account has been created. Please check your email inbox.",
        "msg_zoom_error": "The Zoom account could not be created. Please try again later.",
    },
}


def _current_lang() -> str:
    """Sprache aus ?lang= (wird in der Session gespeichert), sonst Standard."""
    lang = request.args.get("lang", "").lower()
    if lang in TEXTS:
        session["lang"] = lang
    return session.get("lang", config.DEFAULT_LANGUAGE)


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
    lang = _current_lang()
    t = TEXTS[lang]
    message, level = None, None

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        ip = _client_ip()
        status, data = ad_auth.authenticate(username, password)

        if status == "bad_credentials":
            audit.event("BAD_CREDENTIALS", username, ip=ip)
            message, level = t["msg_bad_credentials"], "error"
        elif status == "not_in_group":
            audit.event("NOT_IN_GROUP", username, ip=ip)
            message, level = t["msg_not_in_group"], "error"
        elif status == "error":
            audit.event("ERROR", username, ip=ip, details="AD-Fehler")
            message, level = t["msg_ad_error"], "error"
        elif not data["email"]:
            audit.event("NO_EMAIL", username, ip=ip)
            message, level = t["msg_no_email"], "error"
        else:
            email = data["email"]
            with _create_lock:
                try:
                    if zoom_api.user_exists(email):
                        audit.event("ALREADY_EXISTS", username, email, ip)
                        message, level = t["msg_already_exists"], "info"
                    else:
                        lic = zoom_api.license_status()
                        if lic["free"] <= 0:
                            audit.event("NO_LICENSE", username, email, ip)
                            message, level = t["msg_no_license"], "error"
                        else:
                            zoom_api.create_user(data["first_name"],
                                                 data["last_name"],
                                                 email,
                                                 data["department"])
                            audit.event("CREATED", username, email, ip,
                                        f"Abteilung={data['department']}; "
                                        f"frei_vorher={lic['free']}")
                            message, level = t["msg_created"], "success"
                            # Mail ausserhalb der Fehlerlogik: scheitert der
                            # Versand, bleibt der Account trotzdem bestehen.
                            sent = mailer.send_account_created(
                                data["first_name"], data["last_name"], email)
                            if config.SMTP_ENABLED and not sent:
                                audit.event("MAIL_FAILED", username, email, ip)
                except Exception as exc:
                    audit.event("ERROR", username, email, ip,
                                f"Zoom-Fehler: {type(exc).__name__}")
                    message, level = t["msg_zoom_error"], "error"

    return render_template("login.html", lic=_licenses(),
                           message=message, level=level,
                           lang=lang, t=t, logo_path=config.LOGO_PATH)


if __name__ == "__main__":
    # Nur fuer lokale Tests; im Betrieb startet gunicorn die App.
    app.run(host="127.0.0.1", port=8000)
