"""Mail-Benachrichtigung ueber SMTP.

Sendet nach erfolgreicher Anlage eines Zoom-Accounts eine Bestaetigung an den
Nutzer (und optional eine Kopie an einen Admin). Ein Fehler beim Mailversand
darf NIEMALS das Anlegen des Accounts rueckgaengig machen oder dem Nutzer als
Fehler angezeigt werden: send_* faengt Fehler ab und gibt True/False zurueck.
"""
import logging
import smtplib
import ssl
from email.message import EmailMessage

import config

log = logging.getLogger("zoom_portal.mail")


def _send(msg: EmailMessage) -> None:
    """Verbindet sich mit dem SMTP-Server und versendet die Nachricht."""
    context = ssl.create_default_context()
    if config.SMTP_CA_CERT:
        # Eigene CA fuer den Mailserver (bei interner CA)
        context.load_verify_locations(config.SMTP_CA_CERT)

    if config.SMTP_SECURITY == "ssl":
        # Implizites TLS (meist Port 465)
        server = smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT,
                                  context=context, timeout=15)
    else:
        server = smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=15)
        if config.SMTP_SECURITY == "starttls":
            # Explizites TLS (meist Port 587)
            server.starttls(context=context)

    try:
        if config.SMTP_USER:
            server.login(config.SMTP_USER, config.SMTP_PASSWORD)
        server.send_message(msg)
    finally:
        server.quit()


def send_account_created(first_name: str, last_name: str, to_email: str) -> bool:
    """Schickt die Erfolgsmeldung an den Nutzer. True bei Erfolg, sonst False."""
    if not config.SMTP_ENABLED:
        return False

    msg = EmailMessage()
    msg["Subject"] = "Ihr Zoom-Account wurde angelegt"
    msg["From"] = config.SMTP_FROM
    msg["To"] = to_email
    if config.SMTP_ADMIN_COPY:
        msg["Bcc"] = config.SMTP_ADMIN_COPY
    msg.set_content(
        f"Hallo {first_name} {last_name},\n\n"
        "fuer Sie wurde ein Zoom-Account angelegt.\n"
        "Zoom sendet Ihnen zusaetzlich eine Einladungs-E-Mail. Bitte folgen "
        "Sie dem Link darin, um Ihr Passwort zu setzen und den Account zu "
        "aktivieren.\n\n"
        "Diese Nachricht wurde automatisch erstellt.\n"
    )

    try:
        _send(msg)
        log.info("Bestaetigungsmail gesendet an %s", to_email)
        return True
    except Exception:
        # Nur loggen, nicht weiterwerfen: der Account existiert ja bereits.
        log.exception("Mailversand an %s fehlgeschlagen", to_email)
        return False
