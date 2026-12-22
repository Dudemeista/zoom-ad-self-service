"""Logging der Anlegevorgaenge (Audit-Log).

Schreibt jeden Vorgang als eine Zeile in eine rotierende Logdatei, zusaetzlich
auf stderr (landet dadurch im journald). Passwoerter werden NIE geloggt.

Format (eine Zeile pro Ereignis, Felder durch | getrennt):
  Zeitstempel | Ergebnis | Benutzername | E-Mail | Quell-IP | Details
"""
import logging
from logging.handlers import RotatingFileHandler

import config

_logger = logging.getLogger("zoom_portal.audit")
_logger.setLevel(logging.INFO)
_logger.propagate = False


def _clean(value) -> str:
    """Entfernt Zeilenumbrueche und Trennzeichen (Schutz vor Log-Injection)."""
    text = "" if value is None else str(value)
    return text.replace("\r", " ").replace("\n", " ").replace("|", "/")[:200]


def setup() -> None:
    """Richtet die Handler ein. Wird einmal beim Start der App aufgerufen."""
    if _logger.handlers:
        return
    fmt = logging.Formatter("%(asctime)s | %(message)s")

    # Immer auf stderr -> journalctl -u zoom-portal
    stream = logging.StreamHandler()
    stream.setFormatter(fmt)
    _logger.addHandler(stream)

    # Zusaetzlich in Datei (max. 5 MB, 5 Sicherungen), falls konfiguriert
    if config.AUDIT_LOG_FILE:
        try:
            fh = RotatingFileHandler(config.AUDIT_LOG_FILE, maxBytes=5_000_000,
                                     backupCount=5, encoding="utf-8")
            fh.setFormatter(fmt)
            _logger.addHandler(fh)
        except OSError:
            _logger.error("FEHLER | Logdatei %s nicht beschreibbar",
                          config.AUDIT_LOG_FILE)

    # Allgemeines Logging (z.B. Mailfehler) ebenfalls auf stderr
    logging.basicConfig(level=logging.INFO)


def event(result: str, username="", email="", ip="", details="") -> None:
    """Schreibt einen Audit-Eintrag.

    result: z.B. CREATED, ALREADY_EXISTS, NO_LICENSE, NOT_IN_GROUP,
            BAD_CREDENTIALS, NO_EMAIL, ERROR
    """
    _logger.info("%s | %s | %s | %s | %s", _clean(result), _clean(username),
                 _clean(email), _clean(ip), _clean(details))
