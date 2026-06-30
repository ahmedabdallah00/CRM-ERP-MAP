#!/bin/bash
# Local Odoo 18 + industrial_rfid_tracking for integration testing
set -e
cd "$(dirname "$0")"

# Prefer Docker Compose V2 plugin, fall back to docker-compose
if docker compose version >/dev/null 2>&1; then
  DC="docker compose"
elif command -v docker-compose >/dev/null 2>&1; then
  DC="docker-compose"
else
  echo "ERROR: Docker Compose not found."
  echo "Install: sudo apt install docker-compose-v2"
  echo "Or use:    ./run-docker.sh start   (no compose needed)"
  exit 1
fi

CMD="${1:-start}"

case "$CMD" in
  start)
    echo "Starting local Odoo on http://localhost:8070 ..."
    $DC up -d
    echo ""
    echo "Wait ~30 seconds, then open: http://localhost:8070"
    echo "Create database: textile_local (email/password your choice)"
    echo "Install module: Apps → Update Apps List → Industrial RFID Tracking"
    echo "Test API: curl http://localhost:8070/api/rfid/health"
    ;;
  stop)
    $DC down
    echo "Stopped."
    ;;
  logs)
    $DC logs -f odoo
    ;;
  reset)
    echo "WARNING: deletes all local Odoo data!"
    read -p "Continue? [y/N] " -n 1 -r
    echo
    [[ $REPLY =~ ^[Yy]$ ]] || exit 1
    $DC down -v
    echo "Reset complete. Run: $0 start"
    ;;
  test)
    echo "=== Health ==="
    curl -s http://localhost:8070/api/rfid/health | python3 -m json.tool 2>/dev/null || curl -s http://localhost:8070/api/rfid/health
    echo ""
    echo "=== Simulated Wokwi LOGIN ==="
    curl -s -X POST http://localhost:8070/api/rfid/scan \
      -H "Content-Type: application/json" \
      -H "X-API-Key: wokwi-dev-key-change-me" \
      -d '{"machine_id":"MACHINE01","operator_id":"OP-001","event":"login","source":"wokwi"}' \
      | python3 -m json.tool 2>/dev/null || true
    echo ""
    echo "=== Simulated Wokwi PRODUCTION ==="
    curl -s -X POST http://localhost:8070/api/rfid/scan \
      -H "Content-Type: application/json" \
      -H "X-API-Key: wokwi-dev-key-change-me" \
      -d '{"machine_id":"MACHINE01","operator_id":"OP-001","event":"production","production_count":3,"machine_state":"RUNNING","source":"wokwi"}' \
      | python3 -m json.tool 2>/dev/null || true
    ;;
  *)
    echo "Usage: $0 {start|stop|logs|reset|test}"
    exit 1
    ;;
esac
