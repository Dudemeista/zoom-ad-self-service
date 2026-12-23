> **Hinweis:** Dieses Projekt (Code, Skripte und Dokumentation) wurde mit Unterstützung von KI erstellt, speziell mit **Claude** (Anthropic). Vor dem Produktivbetrieb bitte gründlich prüfen und mit einem Testkonto testen.

# Zoom AD Self-Service Portal

Nutzer melden sich mit ihrem AD-Konto an. Ist das Konto Mitglied einer bestimmten Gruppe und sind Lizenzen frei, wird automatisch ein Zoom-Account angelegt (Vorname, Nachname, Abteilung, E-Mail aus dem AD). Die Login-Seite zeigt Gesamt- und freie Lizenzen mit LED (gruen = frei, rot = keine frei). Nach erfolgreicher Anlage kann das Portal zusaetzlich eine Bestaetigungsmail senden; alle Vorgaenge werden in einem Audit-Log festgehalten.

## Voraussetzungen
- Debian/Ubuntu-Server, Root/sudo-Zugriff
- DNS-Name, z.B. `zoom.example.com`
- AD mit LDAPS (Port 636) vom Server erreichbar
- Zoom-Konto mit Admin-Rechten
- Optional: SMTP-Server bzw. Mail-Relay fuer die Benachrichtigung

## 1. Zoom vorbereiten
1. Im Zoom App Marketplace eine **Server-to-Server OAuth App** erstellen.
2. Scopes vergeben: `user:read:admin`, `user:write:admin` (bzw. die granularen Varianten `user:read:list_users:admin`, `user:read:user:admin`, `user:write:user:admin`, `user:update:user:admin`).
3. Account ID, Client ID und Client Secret notieren und die App aktivieren.

## 2. Active Directory vorbereiten
1. Service-Konto `svc-zoomportal` anlegen (nur Leserecht, Passwort laeuft nicht ab).
2. Gruppe `Zoom-Berechtigte` anlegen und berechtigte Nutzer aufnehmen.
3. Den Distinguished Name der Gruppe notieren.
4. Das CA-Zertifikat, das dem DC-Zertifikat vertraut, als PEM exportieren (-> `/etc/ssl/certs/ad-ca.pem`).
5. Pflege der AD-Attribute `givenName`, `sn`, `department` und `mail` sicherstellen.

## 3. Server einrichten
```bash
sudo apt update
sudo apt install -y python3 python3-venv git nginx
sudo useradd --system --home /opt/zoom-portal --shell /usr/sbin/nologin zoomportal
sudo git clone https://github.com/Dudemeista/zoom-ad-self-service.git /opt/zoom-portal
cd /opt/zoom-portal
sudo python3 -m venv venv
sudo venv/bin/pip install -r requirements.txt
sudo cp .env.example .env
sudo nano .env            # Platzhalter ersetzen
sudo chown -R zoomportal:zoomportal /opt/zoom-portal
sudo chmod 600 /opt/zoom-portal/.env
```

## 4. Dienst starten
```bash
sudo cp deploy/zoom-portal.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now zoom-portal
sudo systemctl status zoom-portal
```

## 5. nginx und Zertifikat

Die nginx-Konfiguration liegt im Repository unter `deploy/nginx-zoom-portal.conf`. Sie muss unter `/etc/nginx/sites-available/zoom-portal` vorhanden sein und ueber einen Symlink in `/etc/nginx/sites-enabled/` aktiviert werden.

### Variante A: Let's Encrypt (Server aus dem Internet erreichbar)
```bash
sudo apt install -y certbot python3-certbot-nginx
# Konfiguration in sites-available ablegen (Kopie aus dem Repo)
sudo cp /opt/zoom-portal/deploy/nginx-zoom-portal.conf /etc/nginx/sites-available/zoom-portal
sudo nano /etc/nginx/sites-available/zoom-portal   # Domain anpassen
# Zertifikat anfordern
sudo certbot certonly --nginx -d zoom.example.com
# Site aktivieren (Symlink sites-enabled -> sites-available)
sudo ln -s /etc/nginx/sites-available/zoom-portal /etc/nginx/sites-enabled/zoom-portal
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
```
Certbot erneuert automatisch (`systemctl list-timers | grep certbot`).

### Variante B: Eigene (interne) CA
```bash
# CA einmalig erstellen
openssl genrsa -aes256 -out ca.key 4096
openssl req -x509 -new -key ca.key -sha256 -days 3650 -out ca.crt -subj "/CN=Interne CA"

# Serverzertifikat
openssl genrsa -out zoom.key 2048
openssl req -new -key zoom.key -out zoom.csr -subj "/CN=zoom.example.com"
printf "subjectAltName=DNS:zoom.example.com" > san.ext
openssl x509 -req -in zoom.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
  -out zoom.crt -days 825 -sha256 -extfile san.ext

sudo mkdir -p /etc/ssl/zoom
sudo cp zoom.crt zoom.key /etc/ssl/zoom/ && sudo chmod 600 /etc/ssl/zoom/zoom.key
```
In `deploy/nginx-zoom-portal.conf` die Pfade auf `/etc/ssl/zoom/zoom.crt` und `zoom.key` aendern. Danach sites-available/sites-enabled wie bei Variante A verlinken:
```bash
sudo cp /opt/zoom-portal/deploy/nginx-zoom-portal.conf /etc/nginx/sites-available/zoom-portal
sudo ln -s /etc/nginx/sites-available/zoom-portal /etc/nginx/sites-enabled/zoom-portal
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
```
`ca.crt` per GPO an die Clients verteilen, damit der Browser vertraut. `ca.key` sicher offline aufbewahren.

## 6. Mail-Benachrichtigung (optional)
In der `.env` die Werte im Abschnitt `Mail-Benachrichtigung` setzen und `SMTP_ENABLED=true` eintragen:
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY` (`starttls` = 587, `ssl` = 465, `none` = unverschluesselt, nicht empfohlen)
- `SMTP_USER` / `SMTP_PASSWORD` (leer lassen, wenn der Relay ohne Anmeldung arbeitet)
- `SMTP_FROM` als Absenderadresse; optional `SMTP_ADMIN_COPY` fuer eine Blindkopie an einen Admin
- `SMTP_CA_CERT` nur, wenn der Mailserver ein Zertifikat einer internen CA nutzt

Danach `sudo systemctl restart zoom-portal`. Schlaegt der Mailversand fehl, bleibt der Zoom-Account bestehen; der Nutzer sieht weiterhin die Erfolgsmeldung, und der Fehler wird im Log als `MAIL_FAILED` bzw. mit Stacktrace vermerkt.

## 7. Logging der Anlegevorgaenge
Jeder Vorgang erzeugt eine Zeile: `Zeitstempel | Ergebnis | Benutzer | E-Mail | IP | Details`. Passwoerter werden nie geloggt.

| Ergebnis | Bedeutung |
|---|---|
| `CREATED` | Zoom-Account angelegt |
| `ALREADY_EXISTS` | Account existierte schon |
| `NO_LICENSE` | keine Lizenz mehr frei |
| `NOT_IN_GROUP` | Nutzer nicht in der berechtigten Gruppe |
| `BAD_CREDENTIALS` | Login fehlgeschlagen |
| `NO_EMAIL` | im AD fehlt die E-Mail-Adresse |
| `MAIL_FAILED` | Account angelegt, Mailversand gescheitert |
| `ERROR` | technischer Fehler (AD oder Zoom) |

Ansehen: `journalctl -u zoom-portal -f` und, falls `AUDIT_LOG_FILE` gesetzt ist, `sudo tail -f /var/log/zoom-portal/audit.log`. Die Datei rotiert selbst (5 MB, 5 Sicherungen). `deploy/logrotate-zoom-portal` ist nur eine optionale Alternative.

**Hinweis Quell-IP:** Das Log zeigt die IP aus dem Header `X-Real-IP`. Pruefen Sie, dass `deploy/nginx-zoom-portal.conf` diesen Header setzt (`proxy_set_header X-Real-IP $remote_addr;`), sonst steht dort die Adresse des Proxys.

**Datenschutz:** Das Log enthaelt Benutzernamen, E-Mail-Adressen und IPs. Legen Sie Aufbewahrungsdauer und Zugriff mit Ihrem Datenschutzbeauftragten bzw. Betriebsrat fest.

## 8. Test
`https://zoom.example.com` aufrufen: Lizenzanzeige mit LED pruefen, dann mit einem Testkonto anmelden und danach das Audit-Log sowie (falls aktiv) den Posteingang pruefen.

## 9. Aktualisieren
Bei einer neuen Version des Portals auf dem Server:
```bash
cd /opt/zoom-portal
sudo -u zoomportal git status          # keine lokalen Aenderungen erwartet
sudo -u zoomportal git pull origin main
sudo -u zoomportal venv/bin/pip install -r requirements.txt   # nur falls requirements.txt geaendert wurde
```
Danach `.env` mit `.env.example` vergleichen und neue Variablen ergaenzen, z.B. `LOGO_PATH` (optional, leer lassen wenn kein Logo) und `DEFAULT_LANGUAGE` (`de` oder `en`). Die `.env` wird durch `git pull` nicht ueberschrieben.

Zum Schluss den Dienst neu starten und pruefen:
```bash
sudo systemctl restart zoom-portal
sudo systemctl status zoom-portal
```
Bei Aenderungen an `deploy/nginx-zoom-portal.conf` zusaetzlich `sudo nginx -t && sudo systemctl reload nginx` ausfuehren und die Konfiguration mit der in `sites-available` vergleichen. Die Konfiguration wird nicht automatisch kopiert, weil lokale Anpassungen (Domain, Zertifikatspfade) sonst verloren gingen.

Nach dem Update kurz pruefen: Login-Seite laedt, Sprachumschalter funktioniert, Testanmeldung mit einem Testkonto. Fehler lassen sich mit `journalctl -u zoom-portal -n 50` eingrenzen.

## Hinweise
- Die Gesamtzahl der Lizenzen steht in `ZOOM_TOTAL_LICENSES` und ist manuell zu pflegen.
- Als belegt zaehlen alle Nutzer vom Typ Licensed, auch ausstehende Einladungen.
- gunicorn laeuft bewusst mit einem Worker, damit die Sperre gegen doppelte Vergabe der letzten Lizenz greift.
- Der Code wurde noch nicht gegen ein echtes AD, Zoom oder einen Mailserver getestet. Bitte zuerst mit einem Testkonto pruefen.
