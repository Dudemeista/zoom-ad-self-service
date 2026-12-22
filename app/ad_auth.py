"""AD-Anbindung: Anmeldung des Nutzers, Gruppenpruefung, Attribute lesen."""
import ssl
from ldap3 import Server, Connection, Tls, SUBTREE
from ldap3.utils.conv import escape_filter_chars
import config

# Matching-Rule-Filter fuer verschachtelte Gruppenmitgliedschaft (AD-spezifisch)
LDAP_MATCHING_RULE_IN_CHAIN = "1.2.840.113556.1.4.1941"


def _server() -> Server:
    """LDAPS-Server mit Zertifikatspruefung."""
    tls = Tls(validate=ssl.CERT_REQUIRED, ca_certs_file=config.AD_CA_CERT)
    return Server(config.AD_SERVER, use_ssl=True, tls=tls)


def authenticate(username: str, password: str):
    """Prueft die Anmeldung und liefert ein Dict mit Nutzerdaten.

    Rueckgabe:
      (status, daten)
      status: 'ok' | 'bad_credentials' | 'not_in_group' | 'error'
    """
    if not username or not password:
        return "bad_credentials", None

    try:
        # 1) Mit Service-Konto den Nutzer suchen (sAMAccountName)
        with Connection(_server(), config.AD_BIND_USER,
                        config.AD_BIND_PASSWORD, auto_bind=True) as svc:
            safe_user = escape_filter_chars(username)
            svc.search(
                config.AD_BASE_DN,
                f"(&(objectClass=user)(sAMAccountName={safe_user}))",
                search_scope=SUBTREE,
                attributes=["givenName", "sn", "department", "mail",
                            "distinguishedName"],
            )
            if not svc.entries:
                return "bad_credentials", None
            entry = svc.entries[0]
            user_dn = str(entry.distinguishedName)

            # 2) Passwort pruefen: Bind als der Nutzer selbst
            try:
                Connection(_server(), user_dn, password, auto_bind=True).unbind()
            except Exception:
                return "bad_credentials", None

            # 3) Gruppenmitgliedschaft (auch verschachtelt) pruefen
            safe_dn = escape_filter_chars(user_dn)
            svc.search(
                config.AD_BASE_DN,
                f"(&(distinguishedName={safe_dn})"
                f"(memberOf:{LDAP_MATCHING_RULE_IN_CHAIN}:="
                f"{escape_filter_chars(config.AD_REQUIRED_GROUP_DN)}))",
                search_scope=SUBTREE,
                attributes=["distinguishedName"],
            )
            if not svc.entries:
                return "not_in_group", None

            data = {
                "first_name": str(entry.givenName) if entry.givenName else "",
                "last_name": str(entry.sn) if entry.sn else "",
                "department": str(entry.department) if entry.department else "",
                "email": str(entry.mail) if entry.mail else "",
            }
            return "ok", data
    except Exception:
        return "error", None
