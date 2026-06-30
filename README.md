# CRM-ERP-MAP

**UNIDO Textile Digital Twin** — RFID edge devices → Odoo 18 (ERP/MRP/CRM) → geo map, movement graph, and Kafka stream.

Track factory stations, customer malls/shops, manufacturing orders, and deliveries in one pipeline.

---

## Repository layout

| Path | Purpose |
|------|---------|
| [`industrial_rfid_tracking/`](industrial_rfid_tracking/) | Odoo 18 module (API, CRM, MRP, map, Kafka) |
| [`local-odoo/`](local-odoo/) | Docker lab — Odoo + PostgreSQL + Kafka scripts |
| [`wokwi/`](wokwi/) | ESP-IDF firmware for **Wokwi** ESP32 simulation |
| [`MVP/`](MVP/) | PlatformIO ESP32 + PN532 RFID + MQTT (hardware path) |
| [`deploy/`](deploy/) | Server deployment helper scripts |
| [`scripts/`](scripts/) | Utility scripts |

---

## Architecture

```text
┌─────────────────┐     HTTP POST        ┌──────────────────────────────┐
│  Edge device    │  /api/rfid/scan      │  Odoo 18                     │
│  Wokwi / ESP32  │ ──────────────────►  │  industrial_rfid_tracking    │
│  MFRC522/PN532  │  X-API-Key header    │  Events · Tags · MRP · CRM   │
└─────────────────┘                      └──────────────┬───────────────┘
                                                          │
                    ┌─────────────────────────────────────┼─────────────────────┐
                    ▼                     ▼               ▼                     ▼
             Movement Graph          Leaflet map      CRM Pipeline         Kafka topics
             (road distance)         (OSRM routes)    (opportunities)      rfid.geo.events
```

---

## Quick start (local lab)

### 1. Start Odoo

```bash
cd local-odoo
./run-docker.sh start
```

- URL: http://localhost:8070  
- Login: `admin` / `admin`  
- Database: `textile_local` (created automatically)

### 2. Test API (simulated Wokwi)

```bash
./run-docker.sh test
```

### 3. Full Kafka demo

```bash
./run-kafka.sh demo
```

### 4. Open map

http://localhost:8070/industrial_rfid_tracking/static/factory_map.html

---

## Odoo module features

| Feature | Menu / API |
|---------|------------|
| RFID events | RFID Tracking → Events · `GET /api/rfid/health` |
| Tags & readers | RFID Tracking → Tags / Readers |
| Movement graph | RFID Tracking → Movement Graph |
| Customer sites | RFID Tracking → Customer Locations |
| CRM deliveries | RFID Tracking → CRM Deliveries |
| Manufacturing | Manufacturing → Manufacturing Orders (auto from scans) |
| Geo map | `GET /api/rfid/map` · Leaflet HTML |
| Road routing | `GET /api/rfid/route` (OSRM proxy) |
| Customers API | `GET /api/rfid/customers` |

**Default API key:** `wokwi-dev-key-change-me`  
Change in: Inventory → Configuration → Settings → Industrial RFID API

---

## Developer guide: Wokwi integration

Wokwi runs in the browser and **cannot reach `localhost`** on your PC. Use one of these options:

### Option A — curl simulation (no Wokwi network)

```bash
cd local-odoo && ./run-docker.sh test
```

### Option B — cloudflared tunnel (real Wokwi → local Odoo)

```bash
# Terminal 1 — keep running
cd local-odoo && ./run-docker.sh start

# Terminal 2 — keep running
cloudflared tunnel --url http://localhost:8070
```

Copy the `https://xxxx.trycloudflare.com` URL into [`wokwi/main.c`](wokwi/main.c):

```c
#define ODOO_SCAN_URL "https://YOUR-TUNNEL.trycloudflare.com/api/rfid/scan"
#define ODOO_API_KEY  "wokwi-dev-key-change-me"
```

For HTTPS tunnels, `wokwi/sdkconfig.defaults` enables the ESP certificate bundle.

### Option C — Production Odoo server

After the module is installed on the server:

```c
#define ODOO_SCAN_URL "http://YOUR-SERVER:8069/api/rfid/scan"
#define ODOO_API_KEY  "your-production-api-key"
```

### Wokwi project settings

| Constant | Value | Notes |
|----------|-------|-------|
| `machine_id` | `MACHINE01` | Must match `rfid.reader` in Odoo |
| `operator_id` | `OP001` | Simulated badge until real RFID wired |
| `WIFI_SSID` | `Wokwi-GUEST` | Built-in Wokwi WiFi |
| `FACTORY_ID` | `factory` | Stored in event payload |
| `LINE_ID` | `line1` | Stored in event payload |

### HTTP payload (POST `/api/rfid/scan`)

```json
{
  "tag_uid": "OP001",
  "reader_id": "MACHINE01",
  "event": "production",
  "operator": "OP-001",
  "production_count": 3,
  "factory_id": "factory",
  "line_id": "line1",
  "source": "wokwi"
}
```

**Event names** (field `event` or `event_type`):

| Edge value | Odoo event | Effect |
|------------|------------|--------|
| `login` / `operator_login` | operator_login | Operator at station, starts MRP MO |
| `start` / `machine_start` | machine_start | Machine running |
| `production` | production | Increments MO `qty_producing` |
| `stop` / `machine_stop` | machine_stop | May close MO when qty complete |
| `delivery` + `customer_location` | delivery | Warehouse → customer, CRM opportunity |

**Delivery example:**

```json
{
  "tag_uid": "BATCH-001",
  "reader_id": "WH-01",
  "event_type": "delivery",
  "customer_location": "MALL-01"
}
```

### Verify connection

```bash
curl -s -H "X-API-Key: wokwi-dev-key-change-me" http://localhost:8070/api/rfid/health
```

Expected: `"status": "ok"`

---

## Developer guide: real microcontroller (ESP32 + RFID)

Two firmware paths exist in this repo:

### Path 1 — Wokwi / ESP-IDF (`wokwi/main.c`)

- Copy `wokwi/main.c` into your Wokwi project  
- Uses **HTTP** to Odoo (same API as above)  
- RFID is **simulated** via `operator_id` until you wire a reader  

**To add real MFRC522 / PN532:**

1. Read UID from the RFID chip (hex string, e.g. `A1B2C3D4`)  
2. Send it as `tag_uid` in the JSON body (not `operator_id`)  
3. Remove hardcoded `operator_id = "OP001"`  
4. See comment in `wokwi/odoo_http_snippet.c` — Milestone 4  

```c
// Replace simulated operator with real UID:
snprintf(payload, sizeof(payload),
  "{\"tag_uid\":\"%s\",\"reader_id\":\"%s\",\"event\":\"%s\"}",
  rfid_uid_hex, machine_id, event_name);
```

### Path 2 — PlatformIO hardware MVP (`MVP/`)

- ESP32 + **PN532** (I2C) + TFT + MQTT  
- See [`MVP/README.md`](MVP/README.md) for wiring and pins  
- Currently publishes to **MQTT**, not Odoo HTTP directly  

**To connect MVP → Odoo:**

1. Add HTTP client (or bridge MQTT → Odoo)  
2. POST to `/api/rfid/scan` with the same JSON schema as Wokwi  
3. Set `reader_id` to a configured Odoo reader (e.g. `MACHINE01`)

| MVP pin | GPIO |
|---------|------|
| PN532 SDA/SCL | 21 / 22 |
| Machine button | 32 |

---

## Developer guide: GPS & customer map

### Factory & customer coordinates

Coordinates are stored on:

- `rfid.reader` — factory stations (`latitude`, `longitude`)  
- `rfid.customer.location` — malls/shops linked to **CRM partners**

Default demo locations (edit in Odoo UI or code):

| Site | Code | Approx. coordinates |
|------|------|---------------------|
| Sewing (Wokwi) | MACHINE01 | 30.990319, 31.162320 |
| Warehouse | WH-01 | 30.990416, 31.162430 |
| Mall 1 | MALL-01 | 30.978184, 31.168496 |
| Shop 1 | SHOP-01 | 30.979606, 31.175667 |

**Update coordinates:**

1. RFID Tracking → Configuration → Readers (or Customer Locations)  
2. Geo / Maps tab → set lat/lng  
3. Or edit `industrial_rfid_tracking/data/factory_geo_update.xml` and upgrade module  

### Map (no Google API key)

- **Leaflet + OpenStreetMap** — `industrial_rfid_tracking/static/factory_map.html`  
- **Road routes** — OSRM via Odoo server (`/api/rfid/route` and embedded geometry in `/api/rfid/map`)  

### Add a new customer site

1. Contacts → create partner (CRM customer)  
2. RFID Tracking → Customer Locations → New  
3. Set `code` (e.g. `MALL-02`), lat/lng, link partner  
4. Delivery scan with `"customer_location": "MALL-02"` creates movement edge + CRM opportunity  

---

## Manufacturing (MRP) integration

Enabled by default. Sewing-line scans at `MACHINE01` automatically:

1. Create manufacturing order `RFID/<tag_uid>` (default qty: 10)  
2. Confirm and start MO on operator login  
3. Update `qty_producing` from Wokwi `production_count`  
4. Close MO when target quantity reached  

**Settings:** Inventory → Configuration → Settings → Manufacturing (MRP) → RFID → Manufacturing Orders

**Product:** `RFID-GARMENT-01` (auto-created demo product)

---

## CRM integration

On **delivery** scans to a customer location:

- Creates **CRM opportunity** linked to partner  
- Shows road distance from factory  
- View: RFID Tracking → CRM Deliveries  

**Settings:** Inventory → Configuration → Settings → CRM on Delivery

---

## Kafka (optional local stream)

```bash
cd local-odoo
./run-kafka.sh demo      # full pipeline
./run-kafka.sh consume   # read rfid.geo.events
```

Topics: `rfid.geo.events`, `rfid.graph.edges`

Odoo connects to Kafka at `unido-kafka:29092` inside Docker network.

---

## Production server deployment

1. Zip the module: `cd industrial_rfid_tracking && zip -r ../industrial_rfid_tracking.zip .`  
2. Copy to server addons path — see [`industrial_rfid_tracking/INSTALL.txt`](industrial_rfid_tracking/INSTALL.txt)  
3. Restart Odoo, install **Industrial RFID Tracking**  
4. Verify: `curl http://YOUR-SERVER:8069/api/rfid/health`  
5. Point Wokwi/firmware to production URL  

Helper scripts: [`deploy/`](deploy/)

---

## API reference

| Method | Endpoint | Auth |
|--------|----------|------|
| POST | `/api/rfid/scan` | `X-API-Key` |
| GET | `/api/rfid/health` | optional |
| GET | `/api/rfid/events` | `X-API-Key` |
| GET | `/api/rfid/tag/<uid>` | `X-API-Key` |
| GET | `/api/rfid/map` | `X-API-Key` |
| GET | `/api/rfid/graph` | `X-API-Key` |
| GET | `/api/rfid/customers` | `X-API-Key` |
| GET | `/api/rfid/route?from_lat=&from_lng=&to_lat=&to_lng=` | `X-API-Key` |

---

## Requirements

| Component | Version |
|-----------|---------|
| Odoo | 18 |
| Odoo modules | base, contacts, crm, stock, mrp, mail |
| Docker | for local lab |
| Wokwi | ESP32 simulation |
| PlatformIO | optional, for MVP hardware |

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| API 404 | Module not installed on Odoo |
| Wokwi SSL error | Use cloudflared HTTPS + `sdkconfig.defaults` cert bundle |
| Wokwi cannot reach localhost | Use cloudflared tunnel or `./run-docker.sh test` |
| Map shows straight lines | Hard-refresh map; routes computed server-side via OSRM |
| CRM Pipeline empty | Remove "My Pipeline" filter or open RFID → CRM Deliveries |
| Kafka 0 messages | Run `./run-kafka.sh demo` only (don't restart Odoo after) |
| MRP not updating | Check MACHINE01 station_type is `sewing`, MRP setting enabled |

---

## License

LGPL-3 (Odoo module). See [`industrial_rfid_tracking/__manifest__.py`](industrial_rfid_tracking/__manifest__.py).

## Author

UNIDO Digital Twin Project
