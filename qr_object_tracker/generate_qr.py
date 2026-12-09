"""Create QR code images to print and stick on your objects.

Examples:
  python generate_qr.py --id OBJ-001 --name Laptop --category Electronics --location "Lab 1"
  python generate_qr.py --csv objects.csv      (columns: id,name,category,location,...)
"""
import argparse
import csv
import json
import os

import qrcode

OUT_DIR = "qr_codes"


def make(data: dict):
    os.makedirs(OUT_DIR, exist_ok=True)
    img = qrcode.make(json.dumps(data, ensure_ascii=False))
    path = os.path.join(OUT_DIR, f"{data['id']}.png")
    img.save(path)
    print("Saved", path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id")
    ap.add_argument("--name")
    ap.add_argument("--category")
    ap.add_argument("--location")
    ap.add_argument("--csv", help="bulk-generate from a CSV file")
    a = ap.parse_args()

    if a.csv:
        with open(a.csv, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                make({k: v for k, v in row.items() if v})
    elif a.id:
        make({k: v for k, v in vars(a).items() if v and k != "csv"})
    else:
        ap.error("provide --id or --csv")


if __name__ == "__main__":
    main()
