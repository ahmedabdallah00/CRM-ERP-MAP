LOCAL ODOO — RFID Integration Test Lab
=====================================

Run your OWN Odoo on your laptop. No manager needed.

QUICK START
-----------
  cd /home/ahmed/UNIDO/local-odoo
  chmod +x run.sh
  ./run.sh start

  Open: http://localhost:8070
  Create database: textile_local
  Apps → Update Apps List → Install "Industrial RFID Tracking"

  Test:
  ./run.sh test

  Stop:
  ./run.sh stop


WHAT YOU CAN DEMO (without manager)
-----------------------------------
  1. Odoo UI: RFID Tracking → Events / Tags / Readers
  2. curl simulated Wokwi scans: ./run.sh test
  3. Full integration proof before manager meeting


WOKWI + LOCAL ODOO
------------------
  Wokwi (browser) CANNOT reach localhost:8070 directly.

  Option A — curl simulation (easiest):
    ./run.sh test

  Option B — ngrok tunnel for real Wokwi:
    ngrok http 8070
    Copy https URL into wokwi/main.c:
      #define ODOO_SCAN_URL "https://xxxx.ngrok-free.app/api/rfid/scan"

  Option C — Demo in meeting:
    Screen 1: Odoo Events list (localhost:8070)
    Screen 2: Run ./run.sh test in terminal
    Events appear live in Odoo


PORTS
-----
  Local Odoo:  http://localhost:8070
  Manager Odoo: http://34.87.103.60:8069  (unchanged)


TROUBLESHOOTING
---------------
  Module not in Apps:
    - Wait 30s after start
    - Apps → Update Apps List (enable Developer Mode: ?debug=1)

  API 404:
    - Module not installed yet

  Docker permission denied:
    sudo usermod -aG docker $USER
    (log out and back in)

  Reset everything:
    ./run.sh reset
