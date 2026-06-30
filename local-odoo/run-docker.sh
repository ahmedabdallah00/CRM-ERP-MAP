#!/bin/bash
# Local Odoo 18 lab — no docker-compose required
set -e
cd "$(dirname "$0")/.."

NETWORK="unido-odoo-net"
DB_CONTAINER="unido-odoo-db"
ODOO_CONTAINER="unido-odoo"
DB_NAME="textile_local"
ADDONS="$(pwd)/industrial_rfid_tracking"
PORT=8070

cmd="${1:-start}"

docker_net() {
  docker network inspect "$NETWORK" >/dev/null 2>&1 || docker network create "$NETWORK"
}

init_database() {
  echo "Initializing database ${DB_NAME} (first time, ~2 min)..."
  docker exec "$ODOO_CONTAINER" odoo \
    -d "$DB_NAME" \
    -i base,stock,mrp,mail,industrial_rfid_tracking \
    --without-demo=all \
    --stop-after-init \
    --db_host="$DB_CONTAINER" \
    --db_user=odoo \
    --db_password=odoo
  docker restart "$ODOO_CONTAINER" >/dev/null
  sleep 10
}

case "$cmd" in
  start)
    docker_net

    if ! docker ps -a --format '{{.Names}}' | grep -q "^${DB_CONTAINER}$"; then
      echo "Creating PostgreSQL..."
      docker run -d --name "$DB_CONTAINER" --network "$NETWORK" \
        -e POSTGRES_USER=odoo -e POSTGRES_PASSWORD=odoo -e POSTGRES_DB=postgres \
        -v unido-odoo-db-data:/var/lib/postgresql/data \
        postgres:16
      sleep 6
    elif ! docker ps --format '{{.Names}}' | grep -q "^${DB_CONTAINER}$"; then
      docker start "$DB_CONTAINER"
      sleep 3
    fi

    # Remove broken empty 'odoo' database if it exists
    docker exec "$DB_CONTAINER" psql -U odoo -d postgres -c "DROP DATABASE IF EXISTS odoo;" 2>/dev/null || true

    docker rm -f "$ODOO_CONTAINER" 2>/dev/null || true

    echo "Starting Odoo 18 on http://localhost:${PORT} ..."
    docker run -d --name "$ODOO_CONTAINER" --network "$NETWORK" \
      -p "${PORT}:8069" \
      -e HOST="$DB_CONTAINER" -e USER=odoo -e PASSWORD=odoo \
      -v unido-odoo-web-data:/var/lib/odoo \
      -v "${ADDONS}:/mnt/extra-addons/industrial_rfid_tracking:ro" \
      odoo:18.0 odoo --db-filter=^${DB_NAME}$

    sleep 8

    if ! docker exec "$DB_CONTAINER" psql -U odoo -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='${DB_NAME}'" | grep -q 1; then
      init_database
    fi

    echo ""
    echo "============================================"
    echo " Local Odoo RFID lab is ready!"
    echo "============================================"
    echo "  URL:    http://localhost:${PORT}"
    echo "  Login:  admin / admin"
    echo "  API:    http://localhost:${PORT}/api/rfid/health"
    echo "  Test:   local-odoo/run.sh test"
    echo "  RFID:   RFID Tracking menu in Odoo apps"
    echo "============================================"
    ;;

  stop)
    docker stop "$ODOO_CONTAINER" "$DB_CONTAINER" 2>/dev/null || true
    echo "Stopped."
    ;;

  logs)
    docker logs -f "$ODOO_CONTAINER"
    ;;

  reset)
    echo "WARNING: deletes all local Odoo data!"
    read -p "Continue? [y/N] " -n 1 -r
    echo
    [[ $REPLY =~ ^[Yy]$ ]] || exit 1
    docker rm -f "$ODOO_CONTAINER" "$DB_CONTAINER" 2>/dev/null || true
    docker volume rm unido-odoo-db-data unido-odoo-web-data 2>/dev/null || true
    echo "Reset complete. Run: $0 start"
    ;;

  status)
    docker ps --filter "name=unido-odoo" --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
    curl -s "http://localhost:${PORT}/api/rfid/health" 2>/dev/null || echo "API not responding"
    ;;

  test)
    echo "=== Health ==="
    curl -s "http://localhost:${PORT}/api/rfid/health"
    echo ""
    echo "=== Simulated Wokwi LOGIN ==="
    curl -s -X POST "http://localhost:${PORT}/api/rfid/scan" \
      -H "Content-Type: application/json" \
      -H "X-API-Key: wokwi-dev-key-change-me" \
      -d '{"machine_id":"MACHINE01","operator_id":"OP-001","event":"login","source":"wokwi"}'
    echo ""
    echo "=== Simulated Wokwi PRODUCTION ==="
    curl -s -X POST "http://localhost:${PORT}/api/rfid/scan" \
      -H "Content-Type: application/json" \
      -H "X-API-Key: wokwi-dev-key-change-me" \
      -d '{"machine_id":"MACHINE01","operator_id":"OP-001","event":"production","production_count":3,"source":"wokwi"}'
    echo ""
    echo "Open Odoo → RFID Tracking → Events to see results"
    ;;

  *)
    echo "Usage: $0 {start|stop|logs|reset|status|test}"
    exit 1
    ;;
esac
