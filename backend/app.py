import cv2
import serial
import time
import numpy as np
from flask import Flask, request, jsonify
from flask_cors import CORS
from trackers.hardhat_tracker import HardhatTracker
from trackers.person_tracker import PersonTracker

# -------------------- AYARLAR --------------------
ARDUINO_PORT = "COM5"
BAUD_RATE = 9600

# -------------------- FLASK --------------------
app = Flask(__name__)
CORS(app)

# -------------------- MODEL YÜKLE --------------------
print("[INFO] YOLO modelleri yükleniyor...")
hardhat_tracker = HardhatTracker(model_path='models/best.pt')
person_tracker = PersonTracker()
print("[INFO] Modeller yüklendi.")

# -------------------- ARDUINO BAĞLA --------------------
ser = None
try:
    ser = serial.Serial(ARDUINO_PORT, BAUD_RATE, timeout=1)
    time.sleep(2)
    print(f"[INFO] Arduino bağlandı -> {ARDUINO_PORT}")
except Exception as e:
    print("[UYARI] Arduino bağlanamadı:", e)
    ser = None


# ---------------------------------------------------------
#   VIDEO UPLOAD ENDPOINT
# ---------------------------------------------------------
@app.route("/detect_video", methods=["POST"])
def detect_video():
    """
    Kullanıcının yüklediği videodan kask tespiti yapar.
    """
    if "video" not in request.files:
        return jsonify({"error": "Video file is required"}), 400

    file = request.files["video"]
    video_path = "uploaded_video.mp4"
    file.save(video_path)

    cap = cv2.VideoCapture(video_path)

    if not cap.isOpened():
        return jsonify({"error": "Video okunamadı"}), 500

    total_frames = 0
    helmet_missing_frames = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        total_frames += 1

        # YOLO tespiti
        results = hardhat_tracker.model(frame, verbose=False)[0]
        no_helmet = False

        if results.boxes is not None:
            labels = [results.names[int(cls)] for cls in results.boxes.cls.tolist()]
            if "NO-Hardhat" in labels:
                no_helmet = True

        # Arduino kontrol
        if ser is not None:
            ser.write(b'1' if no_helmet else b'0')

        if no_helmet:
            helmet_missing_frames += 1

    cap.release()

    result_text = (
        "KASK YOK!" if helmet_missing_frames > 0 else "KASK TAKILI (Tüm videoda)"
    )

    return jsonify({
        "total_frames": total_frames,
        "helmet_missing_frames": helmet_missing_frames,
        "result": result_text
    })


# -------------------- FLASK BAŞLAT --------------------
if __name__ == "__main__":
    print("[INFO] Flask server çalışıyor: http://127.0.0.1:5000")
    app.run(host="0.0.0.0", port=5000, debug=True)
