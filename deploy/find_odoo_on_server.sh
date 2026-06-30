#!/bin/bash
# Run ON THE ODOO SERVER (ssh ahmed@34.87.103.60)
# Finds Odoo installation and prints deploy instructions.

set -e

echo "========================================"
echo " Odoo Server Diagnostic"
echo "========================================"

echo ""
echo "--- Docker containers ---"
if command -v docker >/dev/null 2>&1; then
  sudo docker ps --format "table {{.Names}}\t{{.Image}}\t{{.Ports}}" 2>/dev/null || docker ps
else
  echo "Docker not found"
fi

echo ""
echo "--- Odoo processes ---"
ps aux | grep -E '[o]doo|[o]doo-bin' || echo "No odoo process found"

echo ""
echo "--- odoo.conf locations ---"
sudo find /home /opt /var /srv /etc -name "odoo.conf" 2>/dev/null | while read -r f; do
  echo "FOUND: $f"
  echo "  addons_path=$(grep '^addons_path' "$f" 2>/dev/null || true)"
done

echo ""
echo "--- addon directories ---"
sudo find /home /opt /var /srv -type d \( -name "addons" -o -name "extra-addons" -o -name "custom-addons" \) 2>/dev/null | head -20

echo ""
echo "--- docker-compose files ---"
sudo find /home /opt /srv -name "docker-compose*.yml" -o -name "compose*.yml" 2>/dev/null | head -10

echo ""
echo "--- Test API (should be 404 until module installed) ---"
curl -s -o /dev/null -w "  /api/rfid/health → HTTP %{http_code}\n" http://localhost:8069/api/rfid/health

echo ""
echo "========================================"
echo " NEXT: copy module from your laptop:"
echo "  scp -r ~/UNIDO/industrial_rfid_tracking ahmed@34.87.103.60:~/"
echo " Then move it into the addons path found above."
echo "========================================"
