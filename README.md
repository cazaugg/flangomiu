# Flangomiu

Familentagebuch und Planung. Frontend auf Deutsch

Features

- Tagebuch: Rückblick auf vergangene Jahre mit Bildern und Beschreibungen
- Wissen: Bereiche mit Markdown-Beiträgen (Rezepte, Administration, Heimnetz)
- Pinwand: Notizen, Zitate und lustige Bilder mit Tags, Suche und Filtern
- Erlebnisse: Ausflüge, Ferien, Feste und Familienprojekte
- Bilder: Fotos mit Beschreibung, Titelbild und Sortierung pro Erlebnis
- Personen: Freunde und Familie, Geburtstage und Jubiläen
- Kalender: Termine, Feste und Ausflüge, primär zur Planung
- Aufgaben: Pflichten und Notwendiges
- Einkaufen: frei anlegbare Listen mit Stammartikeln, Reihenfolge und Erledigt-Status

## Database

Database and code (frontend and backend) in english

- people: name, description, picture, birthday, username, password_hash, role (admin/write/read — ohne Login-Felder = Person ohne Zugang)
- events: title, kind, description, start_date_time, stop_date_time, cover_picture_id
- pictures: name, path, thumb_path, description
- picture_event: join (+ position für die Reihenfolge)
- people_event: join
- pins: person_id, author, text, image_id
- tag: name
- pin_tag: join
- subject: name, description, position
- knowledge: subject_id, title, content (Markdown)
- shopping_list: name, position
- shopping_item: list_id, name, quantity, note, position, is_done, is_regular
- shopping_template: list_id, name (Stammartikel)

### Event kinds

- event — Erlebnis (allgemein)
- event_excursion — Ausflug
- event_vacation — Ferien
- event_festival — Fest
- event_project — Familienprojekt
- event_birthday — Geburtstag (pro Person und Jahr automatisch angelegt)
- appointment — Termin
- task — Aufgabe (erledigt, sobald die Zeit vorbei ist)

## Backend

- /api/events
- /api/people
- /api/calendar
- /api/tasks
- /api/pins
- /api/knowledge
- /api/shopping
- /api/health
- /api/version (öffentlich: `version` und `commit`)

Versionshistorie: [CHANGELOG.md](CHANGELOG.md)

## Techstack

- SQlite
- Flask
- Vue

Frontend mobile (PWA) and Desktop

## Design

Use flamingo color palette in light red. Avoid makting it too pink/girliy, use more earthy red tones to contrast the light red.

Keep the ux simple and modern. Make the design artistic and beatiful.

## Entwicklung

Aus dem Repo-Root stehen Kurzbefehle bereit (npm leitet sie ins `frontend/` bzw.
`backend/` weiter):

```bash
npm run dev        # Flask + Vite zusammen, freie Ports ab 5000 / 5173
npm run backend    # nur Flask-API (Port 5000 oder PORT=…)
npm run seed       # Datenbank zurücksetzen und Demo-Daten anlegen
npm run build      # Produktions-Build des Frontends
npm run typecheck  # TypeScript prüfen
npm run test       # Backend-Tests (uv run pytest)
```

`npm run dev` startet beide Prozesse, sucht sich freie Ports und proxied `/api`
automatisch auf den tatsächlich gewählten API-Port. Die benutzten URLs werden
beim Start ausgegeben. Mit `--api` bzw. `--web` lässt sich nur ein Prozess
starten, mit `--api-port N` / `--web-port N` ein Wunschport angeben:

```bash
npm run dev -- --api-port 5001 --web-port 5180
npm run dev -- --api       # oder kurz: npm run dev:api
npm run dev -- --web       # oder kurz: npm run dev:web
```

Voraussetzung für die Backend-Befehle: [uv](https://docs.astral.sh/uv/) ist
installiert (`pacman -S uv`); die virtuelle Umgebung wird automatisch verwaltet.
Fehlende Abhängigkeiten werden beim ersten `npm run dev` installiert (`uv sync`
bzw. `npm install`).

### Backend (Flask + SQLite)

Abhängigkeiten und virtuelle Umgebung werden mit [uv](https://docs.astral.sh/uv/)
verwaltet (`backend/pyproject.toml` + `backend/uv.lock`):

```bash
cd backend
uv sync                         # .venv anlegen/aktualisieren (inkl. Dev-Abhängigkeiten)
uv run python seed_db.py        # Demo-Daten und Benutzer anlegen
uv run python run.py            # http://localhost:5000
```

Der Dev-Server startet standardmäßig **ohne** Debugger (sicherer Default);
`npm run dev` bzw. `FLASK_DEBUG=1` schaltet ihn bewusst ein.

Demo-Benutzer: `admin` / `flamingo` (Admin, Person Lukas) und `gast` / `flamingo` (nur Lesen, Person Oma Rosa).

Rollen: **Admin** verwaltet Zugänge und Rollen (auf der Personen-Seite), **Schreiben**
darf alles erfassen und bearbeiten, **Lesen** sieht nur. Personen ohne Login-Felder
haben keinen Zugang. Zugänge verwaltet ein Admin pro Person unter «Personen → 🔑».

Personen mit Inhalten (Erlebnis-Beteiligung, Geburtstagsfotos, Pins) können nicht
gelöscht werden — Vergangenes bleibt unverändert. Stattdessen den Zugang deaktivieren
(🔑 → «Zugang deaktivieren»): kein Login mehr, Inhalte bleiben vollständig erhalten.

Nach Änderungen an den Abhängigkeiten `uv add <paket>` bzw. `uv add --dev <paket>`
verwenden (statt `pip install`); `uv sync` aktualisiert danach die Umgebung.

Tests:

```bash
cd backend
uv run pytest
```

### Versionierung

Die App-Version wird zentral in `VERSION` im Repo-Root gepflegt. Für ein Release
dort die Version erhöhen, in `CHANGELOG.md` den Abschnitt `Unreleased` unter die
neue Version mit Datum verschieben und ein Git-Tag setzen. Die
`package.json`-Dateien und `backend/pyproject.toml` sind private
Platzhalter (`0.0.0`) und werden nicht mitgezählt; im Docker-Build können
`APP_VERSION` und `GIT_SHA` die Werte überschreiben.

### Frontend (Vue 3 + Vite + Tailwind)

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173, /api wird auf 127.0.0.1:5000 geproxied
```

Alternativ aus dem Repo-Root: `npm run dev` startet Backend und Frontend
zusammen und wählt freie Ports.

Weitere Skripte: `npm run build`, `npm run typecheck`, `npm run preview`.

## Deployment (Coolify)

Die App läuft als **ein** Container: Gunicorn liefert die Flask-API unter `/api`
und das gebaute Vue-Frontend (inkl. PWA) aus. Alle veränderlichen Daten liegen
in `/data/flagomiu` (SQLite-Datenbank und Uploads), das ist der einzige Pfad, der
gesichert werden muss.

### Voraussetzungen auf dem Host

Der Container läuft als UID/GID `10001`. Bei einem Bind-Mount müssen die
Rechte vor dem ersten Deploy gesetzt werden:

```bash
sudo mkdir -p /data/flagomiu
sudo chown -R 10001:10001 /data/flagomiu
```

### Coolify

1. Neues Projekt → Resource aus dem Git-Repository.
2. Build Pack **Dockerfile**, Base Directory `/`, Dockerfile `/Dockerfile`.
3. Port `8000`, Domain mit HTTPS (Let's Encrypt) verbinden.
4. Healthcheck-Pfad: `/api/health`.
5. Persistent Storage als **Bind Mount**: `/data/flagomiu` → `/data/flagomiu`.
6. Umgebungsvariablen setzen (siehe `.env.example`):
   - `SECRET_KEY` — Pflicht, z. B. `python -c 'import secrets; print(secrets.token_hex(32))'`
   - `ADMIN_USERNAME` / `ADMIN_PASSWORD_FILE` — legt beim ersten Start den
     Schreib-Account an (idempotent, überschreibt nichts). Passwort als Datei,
     nicht als Env-Var (`docker inspect` wäre sonst lesbar):
     `printf 'geheim' > /data/flagomiu/admin_password.txt` — nach dem ersten
     Start kann die Datei gelöscht werden.
   - optional `GUEST_USERNAME` / `GUEST_PASSWORD_FILE` für einen Lese-Account
   - `SESSION_COOKIE_SECURE=true` (Standard, wenn `APP_ENV=production`)
   - `TZ=Europe/Zurich` (wichtig: die App rechnet mit lokaler Zeit)
   - optional `MAX_UPLOAD_MB` (Standard 32)
   - optional `IMMICH_URL` / `IMMICH_API_KEY` bzw. `IMMICH_API_KEY_FILE` für
     die Immich-Integration (siehe unten)
   - optional Build-Args `APP_VERSION` / `GIT_SHA` (oder gleichnamige
     Runtime-Env-Vars) für `GET /api/version`; ohne `APP_VERSION` gilt die
     Version aus der `VERSION`-Datei im Repo-Root, ohne `GIT_SHA` steht dort
     `unknown`. Die `docker-compose.yml` setzt keine Build-Args; für einen
     Commit-Hash z. B. `GIT_SHA=$(git rev-parse --short HEAD) docker compose
     build` oder in Coolify als Build-Arg setzen.
7. Deployen. Beim ersten Start werden Tabellen und Admin-Account automatisch
   angelegt; Demo-Daten werden **nicht** eingespielt.

Alternativ kann `docker-compose.yml` direkt als Coolify-Compose-Ressource
verwendet werden; sie enthält denselben Bind-Mount.

### Lokal testen

```bash
docker compose up --build
# http://localhost:8000
```

`SECRET_KEY` vorher in `.env` setzen; das Admin-Passwort einmalig unter
`/data/flagomiu/admin_password.txt` ablegen (siehe `.env.example`) — die
Datei kann nach dem ersten Start gelöscht werden.

### Backup

Zu sichern ist ausschließlich `/data/flagomiu`:

```bash
# Konsistenter SQLite-Snapshot (funktioniert auch mit WAL)
sqlite3 /data/flagomiu/flagomiu.db \
  ".backup '/backup/flagomiu-$(date +%F).db'"
# Bilder
rsync -a /data/flagomiu/uploads/ /backup/uploads/
```

Coolifys eingebaute Datenbank-Backups greifen bei SQLite nicht — dafür einen
Host-Cronjob oder einen Coolify Scheduled Task verwenden und das Backup
zusätzlich extern (z. B. restic) sichern.

### Immich-Integration (optional)

Mit `IMMICH_URL` (Basis-URL, z. B. `https://immich.example.com`) und
`IMMICH_API_KEY` (oder `IMMICH_API_KEY_FILE`) erscheint überall, wo Bilder
hochgeladen werden (Erlebnisse, Wissen/Markdown, Pinwand), für Schreib- und
Admin-Accounts der Button «Aus Immich wählen». Dort kann man per Zeitstrahl
oder Suche Bilder aus einer zentralen Immich-Instanz auswählen. Beim lokalen
`npm run dev` werden die `IMMICH_*`-Einträge automatisch aus der `.env` im
Repo-Root gelesen.

- **API-Key:** In Immich unter *Account Settings → API Keys* anlegen, nur mit
  Leserechten `asset.read`, `asset.view`, `asset.download`. Der Key sieht nur
  die Bibliothek seines Users (plus geteilte Partner-Inhalte) und bleibt im
  Backend — das Frontend lädt alle Bilder über einen Proxy.
- **TLS:** Standardmässig wird das Immich-Zertifikat geprüft. Bei einer
  Instanz mit selbstsigniertem bzw. lokalem CA-Zertifikat (z. B. mkcert) kann
  `IMMICH_VERIFY_SSL=false` gesetzt werden.
- **Keine Kopien:** Flangomiu speichert nur eine Referenz auf das Immich-Asset.
  Bilder werden weder kopiert noch umformatiert; Immich muss aus dem Container
  erreichbar sein. Ist Immich nicht erreichbar, funktionieren Picker und neue
  Bilder nicht mehr; bereits geladene Bilder bleiben über den Browser-Cache
  verfügbar.
- **Löschen:** Das Entfernen eines Bildes in Flangomiu löscht nur die Referenz,
  niemals das Bild in Immich. Wird ein Asset in Immich gelöscht, bleibt in
  Flangomiu ein Platzhalter zurück.
- **Backup:** Bilder liegen weiterhin in Immich — Immich muss separat gesichert
  werden.

> **Achtung:** `npm run seed` bzw. `uv run python seed_db.py` löscht alle
> Tabellen. Nur lokal für Demo-Daten verwenden, niemals auf der
> Produktions-Instanz.

## PWA

Flangomiu ist eine installierbare PWA: „Zum Startbildschirm hinzufügen" bzw.
„Installieren" im Browser ergibt eine eigenständige App. Der Service Worker
(`vite-plugin-pwa`, `autoUpdate`) cached die App-Shell; zusätzlich bleiben
bereits angesehene Bilder offline verfügbar (`CacheFirst`, begrenzt auf 200
Einträge / 30 Tage). Alle anderen Inhalte (Tagebuch, Kalender, …) benötigen
eine Verbindung — die API wird nie aus dem Cache beantwortet. Der Service
Worker ist nur im Produktions-Build aktiv, nicht im Vite-Dev-Server.

Die Icon-Quelle liegt in `frontend/icons/icon-source.jpg`, die gerenderten PNGs
in `frontend/public/icons/` (quadratischer Mittelkropf). Nach einer
Icon-Änderung neu generieren (`pacman -S imagemagick`):

```bash
cd frontend
for size in 192 512; do
  magick icons/icon-source.jpg -gravity center -resize ${size}x${size}^ \
    -gravity center -extent ${size}x${size} public/icons/pwa-$size.png
  magick icons/icon-source.jpg -gravity center -resize ${size}x${size}^ \
    -gravity center -extent ${size}x${size} public/icons/pwa-maskable-$size.png
done
magick icons/icon-source.jpg -gravity center -resize 180x180^ \
  -gravity center -extent 180x180 public/icons/apple-touch-icon.png
```

## Projektstruktur

```
backend/    Flask-API, SQLAlchemy-Modelle, Tests
frontend/   Vue 3 + TypeScript + Pinia + Tailwind (PWA)
```

## UI-Komponenten

Wiederverwendbare Bausteine liegen in `frontend/src/components/ui/` und werden in
allen Ansichten verwendet, damit das Design konsistent bleibt:

- `BaseButton`, `BaseIconButton` — Aktionen und Varianten
- `BaseCard`, `BasePageHeader`, `BaseEmptyState` — Layout-Bausteine
- `BaseInput`, `BaseTextarea`, `BaseSelect`, `BaseField` — Formularfelder
- `BaseModal`, `BaseChip`, `SegmentedControl` — Dialoge und Filter
- `BaseBadge`, `KindBadge`, `BaseAvatar`, `BaseSpinner`, `ToastHost` — Feedback
- `ImageUploader`, `PictureGallery`, `ImageLightbox` — Bilder mit Beschreibung und Reihenfolge
- `MarkdownView`, `MarkdownEditor` — Markdown-Darstellung und -Editor (mit Bild-Upload)

Design-Tokens (Flamingo-Palette, Schriften) stehen in `frontend/src/style.css`.