#!/bin/bash
# Run FROM YOUR LAPTOP — copies module to Odoo server home directory
set -e

SERVER="ahmed@34.87.103.60"
MODULE_SRC="/home/ahmed/UNIDO/industrial_rfid_tracking"

echo "Copying industrial_rfid_tracking to $SERVER:~/"
scp -o StrictHostKeyChecking=accept-new -r "$MODULE_SRC" "$SERVER:~/"

echo ""
echo "Done. Now SSH to server and run:"
echo "  ssh $SERVER"
echo "  bash ~/industrial_rfid_tracking/../deploy/find_odoo_on_server.sh"
echo ""
echo "Or if Odoo runs in Docker with ~/odoo/addons volume:"
echo "  sudo cp -r ~/industrial_rfid_tracking /path/to/addons/"
echo "  sudo docker restart <odoo_container>"
echo "  curl http://localhost:8069/api/rfid/health"
