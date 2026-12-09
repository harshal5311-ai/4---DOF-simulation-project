# QR Object Tracker

Scan QR codes attached to objects with your webcam and collect their data
into a database (SQLite) with CSV export.

## Setup
    pip install -r requirements.txt

## 1. Make QR codes for your objects
    python generate_qr.py --csv objects_sample.csv
    python generate_qr.py --id OBJ-004 --name "Printer" --category Office --location "Room 5"
Print the PNGs in `qr_codes/` and stick them on the objects.

## 2. Run the web UI (recommended)
    python web_scanner.py      # opens http://localhost:5000
(or double-click start_scanner.bat on Windows)

Optional desktop-window version:
    python scanner.py            # use --camera 1 for an external webcam
Hold a QR code up to the camera. Each scan is logged automatically.
Keys: `q` quit, `e` export CSV (objects_export.csv, scans_export.csv), `s` snapshot.

## Data
- `objects` table: one row per object (name, category, location, first/last seen, scan_count)
- `scans` table: every scan event with a timestamp

QR content can be JSON (`{"id":"OBJ-001","name":"Laptop"}`) – any extra fields are kept –
or plain text, which is used as the object ID.

## Ideas to extend
Check-in/check-out tracking, a Flask dashboard, barcode support, Google Sheets sync.
