# Zoom AD Self-Service Portal

Nutzer melden sich mit ihrem AD-Konto an. Ist das Konto Mitglied einer bestimmten Gruppe und sind Lizenzen frei, wird automatisch ein Zoom-Account angelegt (Vorname, Nachname, Abteilung, E-Mail aus dem AD). Die Login-Seite zeigt Gesamt- und freie Lizenzen mit LED (gruen = frei, rot = keine frei).

## Voraussetzungen
- Debian/Ubuntu-Server, Root/sudo-Zugriff
- DNS-Name, z.B. `zoom.example.com`
- AD mit LDAPS (Port 636) vom Server erreichbar
- Zoom-Konto mit Admin-Rechten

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

### Variante A: Let's Encrypt (Server aus dem Internet erreichbar)
```bash
sudo apt install -y certbot python3-certbot-nginx
sudo cp deploy/nginx-zoom-portal.conf /etc/nginx/sites-available/zoom-portal
sudo nano /etc/nginx/sites-available/zoom-portal   # Domain anpassen
# Zertifikat zuerst anfordern (nginx-Config noch ohne ssl-Zeilen oder standalone):
sudo certbot certonly --nginx -d zoom.example.com
sudo ln -s /etc/nginx/sites-available/zoom-portal /etc/nginx/sites-enabled/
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
In `deploy/nginx-zoom-portal.conf` die Pfade auf `/etc/ssl/zoom/zoom.crt` und `zoom.key` aendern. `ca.crt` per GPO an die Clients verteilen, damit der Browser vertraut. `ca.key` sicher offline aufbewahren.

## 6. Test
`https://zoom.example.com` aufrufen: Lizenzanzeige mit LED pruefen, dann mit einem Testkonto anmelden.

## Hinweise
- Die Gesamtzahl der Lizenzen steht in `ZOOM_TOTAL_LICENSES` und ist manuell zu pflegen.
- Als belegt zaehlen alle Nutzer vom Typ Licensed, auch ausstehende Einladungen.
- gunicorn laeuft bewusst mit einem Worker, damit die Sperre gegen doppelte Vergabe der letzten Lizenz greift.
- Logs: `journalctl -u zoom-portal -f`
- Der Code wurde noch nicht gegen ein echtes AD oder Zoom getestet. Bitte zuerst mit einem Testkonto pruefen.
