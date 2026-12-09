"""Webcam QR scanner that logs object data to SQLite.

Keys:  q = quit   e = export CSV   s = save snapshot
"""
import argparse
import json
import time

import cv2
import numpy as np

import db


def decode_frame(frame, detector):
    """Return a list of (text, points) for every QR code found in the frame."""
    results = []
    try:
        ok, texts, points, _ = detector.detectAndDecodeMulti(frame)
        if ok and points is not None:
            for t, p in zip(texts, points):
                if t:
                    results.append((t, p))
            if results:
                return results
    except (cv2.error, Exception):
        pass

    try:
        text, p, _ = detector.detectAndDecode(frame)  # single-code fallback
        if text and p is not None:
            results.append((text, p[0]))
            return results
    except (cv2.error, Exception):
        pass

    # Fallback with quiet zone border for tightly cropped images
    try:
        padded = cv2.copyMakeBorder(frame, 30, 30, 30, 30, cv2.BORDER_CONSTANT, value=[255, 255, 255])
        text, p, _ = detector.detectAndDecode(padded)
        if text and p is not None:
            results.append((text, p[0] - [30, 30]))
            return results
    except (cv2.error, Exception):
        pass

    return results


def parse_payload(text):
    """QR content may be JSON ({"id": ...}) or plain text (used as the ID)."""
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            data.setdefault("id", text)
            return data
    except json.JSONDecodeError:
        pass
    return {"id": text}


def draw_box(frame, pts, label, color=(0, 220, 0)):
    pts = np.int32(pts).reshape(-1, 2)
    cv2.polylines(frame, [pts], True, color, 3)
    x, y = pts[0]
    cv2.putText(frame, label, (int(x), max(20, int(y) - 10)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--camera", type=int, default=0, help="webcam index")
    ap.add_argument("--cooldown", type=float, default=3.0,
                    help="seconds before the same object can be logged again")
    ap.add_argument("--image", help="path to a static image file to scan")
    args = ap.parse_args()

    db.init_db()
    detector = cv2.QRCodeDetector()

    if args.image:
        frame = cv2.imread(args.image)
        if frame is None:
            raise SystemExit(f"Could not load image: {args.image}")
        codes = decode_frame(frame, detector)
        if not codes:
            print("No QR code detected in", args.image)
            return
        for text, pts in codes:
            data = parse_payload(text)
            oid = str(data["id"])
            label = data.get("name") or oid
            count = db.log_scan(data, text)
            print(f"Logged: {label} (scan #{count})", data)
        return

    # Try DirectShow first on Windows for instant response and better stability
    cap = cv2.VideoCapture(args.camera, cv2.CAP_DSHOW)
    if not cap.isOpened():
        cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        raise SystemExit("Could not open webcam. Try --camera 1")

    last_logged = {}      # object_id -> timestamp
    status = "Show a QR code to the camera"
    status_until = 0
    failed_frames = 0

    print("Scanner started. Press 'q' in the camera window to quit.")

    while True:
        ok, frame = cap.read()
        if not ok:
            failed_frames += 1
            if failed_frames > 50:
                print("Lost webcam stream.")
                break
            time.sleep(0.02)
            continue
        failed_frames = 0

        for text, pts in decode_frame(frame, detector):
            data = parse_payload(text)
            oid = str(data["id"])
            label = data.get("name") or oid
            draw_box(frame, pts, label)

            now = time.time()
            if now - last_logged.get(oid, 0) > args.cooldown:
                count = db.log_scan(data, text)
                last_logged[oid] = now
                status = f"Logged: {label} (scan #{count})"
                status_until = now + 3
                print(status, data)

        if time.time() > status_until:
            status = "Show a QR code to the camera"
        cv2.rectangle(frame, (0, 0), (frame.shape[1], 32), (0, 0, 0), -1)
        cv2.putText(frame, f"{status} | objects: {db.total_objects()}", (8, 22),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
        cv2.imshow("QR Object Tracker  (q quit, e export, s snapshot)", frame)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        elif key == ord("e"):
            out, n = db.export_csv("objects")
            db.export_csv("scans")
            status, status_until = f"Exported {n} objects to {out}", time.time() + 3
        elif key == ord("s"):
            name = f"snapshot_{int(time.time())}.png"
            cv2.imwrite(name, frame)
            status, status_until = f"Saved {name}", time.time() + 3

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
