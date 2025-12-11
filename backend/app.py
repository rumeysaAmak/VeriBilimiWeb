# import cv2
# import serial
# import time
# import numpy as np
# from flask import Flask, request, jsonify
# from flask_cors import CORS
# from trackers.hardhat_tracker import HardhatTracker
# from trackers.person_tracker import PersonTracker

# # -------------------- AYARLAR --------------------
# ARDUINO_PORT = "COM5"
# BAUD_RATE = 9600

# # -------------------- FLASK --------------------
# app = Flask(__name__)
# CORS(app)

# # -------------------- MODEL YÜKLE --------------------
# print("[INFO] YOLO modelleri yükleniyor...")
# hardhat_tracker = HardhatTracker(model_path='models/best.pt')
# person_tracker = PersonTracker()
# print("[INFO] Modeller yüklendi.")

# # -------------------- ARDUINO BAĞLA --------------------
# ser = None
# try:
#     ser = serial.Serial(ARDUINO_PORT, BAUD_RATE, timeout=1)
#     time.sleep(2)
#     print(f"[INFO] Arduino bağlandı -> {ARDUINO_PORT}")
# except Exception as e:
#     print("[UYARI] Arduino bağlanamadı:", e)
#     ser = None


# # ---------------------------------------------------------
# #   VIDEO UPLOAD ENDPOINT
# # ---------------------------------------------------------
# @app.route("/detect_video", methods=["POST"])
# def detect_video():
#     """
#     Kullanıcının yüklediği videodan kask tespiti yapar.
#     """
#     if "video" not in request.files:
#         return jsonify({"error": "Video file is required"}), 400

#     file = request.files["video"]
#     video_path = "uploaded_video.mp4"
#     file.save(video_path)

#     cap = cv2.VideoCapture(video_path)

#     if not cap.isOpened():
#         return jsonify({"error": "Video okunamadı"}), 500

#     total_frames = 0
#     helmet_missing_frames = 0

#     while True:
#         ret, frame = cap.read()
#         if not ret:
#             break

#         total_frames += 1

#         # YOLO tespiti
#         results = hardhat_tracker.model(frame, verbose=False)[0]
#         no_helmet = False

#         if results.boxes is not None:
#             labels = [results.names[int(cls)] for cls in results.boxes.cls.tolist()]
#             if "NO-Hardhat" in labels:
#                 no_helmet = True

#         # Arduino kontrol
#         if ser is not None:
#             ser.write(b'1' if no_helmet else b'0')

#         if no_helmet:
#             helmet_missing_frames += 1

#     cap.release()

#     result_text = (
#         "KASK YOK!" if helmet_missing_frames > 0 else "KASK TAKILI (Tüm videoda)"
#     )

#     return jsonify({
#         "total_frames": total_frames,
#         "helmet_missing_frames": helmet_missing_frames,
#         "result": result_text
#     })


# # -------------------- FLASK BAŞLAT --------------------
# if __name__ == "__main__":
#     print("[INFO] Flask server çalışıyor: http://127.0.0.1:5000")
#     app.run(host="0.0.0.0", port=5000, debug=True)

import cv2
import serial
import time
import numpy as np
import os
import subprocess
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
from trackers.hardhat_tracker import HardhatTracker
from trackers.person_tracker import PersonTracker
from threading import Timer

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
#   VIDEO UPLOAD & PREDICT ENDPOINT
# ---------------------------------------------------------
@app.route("/predict-video", methods=["POST"])
def predict_video():
    """
    Kullanıcının yüklediği videoyu alır, kare kare model ile işleyip
    üzerine bounding box + label çizer ve işlenmiş videoyu döner.
    """
    if "video" not in request.files:
        return jsonify({"error": "Video file is required"}), 400

    file = request.files["video"]
    input_path = f"uploaded_{int(time.time())}.mp4"
    output_path = f"processed_{int(time.time())}.mp4"
    file.save(input_path)

    cap = cv2.VideoCapture(input_path)
    if not cap.isOpened():
        if os.path.exists(input_path): os.remove(input_path)
        return jsonify({"error": "Video okunamadı"}), 500

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    # Önce frameleri belleğe topla; gerçek fps'i sonradan hesaplayıp o fps ile yazacağız
    frames = []
    # fallback codec/fourcc hazırla ama VideoWriter'ı gerçek fps sonrası oluştur
    fourcc_try = cv2.VideoWriter_fourcc(*"mp4v")
    fallback_fourcc = cv2.VideoWriter_fourcc(*"XVID")
    use_avi_fallback = False

    total_frames = 0
    helmet_missing_frames = 0
    last_pos_ms = 0.0

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            total_frames += 1
            frames.append(frame)
            # son geçerli zaman damgasını al (ms)
            try:
                pos = cap.get(cv2.CAP_PROP_POS_MSEC) or 0.0
                if pos and pos > last_pos_ms:
                    last_pos_ms = pos
            except Exception:
                pass

            # Model tahmini
            results = hardhat_tracker.model(frame, verbose=False)[0]

            no_helmet = False
            # boxes ve sınıfları al, varsa çiz
            if getattr(results, "boxes", None) is not None and len(results.boxes) > 0:
                # xyxy, cls, conf
                try:
                    xyxy = results.boxes.xyxy.cpu().numpy().tolist()
                    cls_idxs = results.boxes.cls.cpu().numpy().astype(int).tolist()
                    confs = results.boxes.conf.cpu().numpy().tolist()
                except Exception:
                    # fallback to tolist if cpu() yok
                    xyxy = results.boxes.xyxy.tolist()
                    cls_idxs = [int(x) for x in results.boxes.cls.tolist()]
                    confs = results.boxes.conf.tolist()

                for box, cls_idx, conf in zip(xyxy, cls_idxs, confs):
                    x1, y1, x2, y2 = map(int, box)
                    label = results.names[int(cls_idx)] if hasattr(results, "names") else str(cls_idx)
                    # tespit edilen etiket kontrolü (modelinizin isimlendirmesine göre ayarlayın)
                    if "NO" in label.upper() or "NO-HARDHAT" in label.upper() or "NO_HARDHAT" in label.upper():
                        color = (0, 0, 255)  # kırmızı
                        no_helmet = True
                    else:
                        color = (0, 255, 0)  # yeşil

                    # kutu ve etiket çiz
                    cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                    text = f"{label} {conf:.2f}"
                    cv2.putText(frame, text, (x1, max(y1 - 6, 10)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

            # Arduino'ya anlık bilgi gönder (1 = kask yok, 0 = kask var)
            if ser is not None:
                try:
                    ser.write(b'1\n' if no_helmet else b'0\n')
                except Exception as e:
                    # seri hata olursa devam et
                    print("[UYARI] Seri yazma hatası:", e)

            if no_helmet:
                helmet_missing_frames += 1

            # frame'i yaz
            # out.write(frame)
    finally:
        # cap'i bırakmadan önce son poz zamanı al
        duration_ms = cap.get(cv2.CAP_PROP_POS_MSEC) or 0
        cap.release()

    # Gerçek fps'i hesapla: öncelikle son zaman damgasını kullan
    real_fps = None
    # duration_ms olarak önce last_pos_ms kullan
    if last_pos_ms and last_pos_ms > 0:
        real_fps = total_frames / (last_pos_ms / 1000.0)
    else:
        # fallback: frame_count / reported fps veya doğrudan reported fps
        try:
            frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or total_frames
        except Exception:
            frame_count = total_frames
        if fps and fps > 0:
            real_fps = fps
        elif frame_count and total_frames:
            real_fps = total_frames / (frame_count / (fps if fps and fps>0 else 25.0))
        else:
            real_fps = 25.0

    # makul aralığa kırp (1..60)
    real_fps = float(max(1.0, min(60.0, round(real_fps, 2))))

    # VideoWriter'ı gerçek fps ile oluştur ve frameleri yaz
    out_path_final = output_path
    fourcc = fourcc_try
    out = cv2.VideoWriter(out_path_final, fourcc, real_fps, (width, height))
    if not out.isOpened():
        # mp4v açılmazsa AVI fallback (XVID)
        print("[UYARI] mp4v ile yazılamadı, XVID fallback deneniyor.")
        out_path_final = out_path_final.replace(".mp4", ".avi")
        out = cv2.VideoWriter(out_path_final, fallback_fourcc, real_fps, (width, height))
        use_avi_fallback = True
        if not out.isOpened():
            raise RuntimeError("VideoWriter açılamadı — uygun codec bulunamadı.")

    for f in frames:
        out.write(f)
    out.release()
    # eğer fallback ile uzantı değiştiyse output_path'i güncelle
    if use_avi_fallback:
        output_path = out_path_final

    # Sonuç metni
    result_text = "KASK YOK!" if helmet_missing_frames > 0 else "KASK TAKILI (Tüm videoda)"

    # çıktı dosyası oluşturulduktan sonra (out.release() sonrası) ekle:
    # output_path üzerinde geçici kontrol
    if not os.path.exists(output_path) or os.path.getsize(output_path) == 0:
        print("[HATA] İşlenmiş video oluşturulamadı veya 0 byte:", output_path)
        return jsonify({"error": "Processed video empty"}), 500

    # ffmpeg ile H.264 + AAC transcode (tarayıcı uyumluluğu için)
    transcoded_path = output_path.replace(".mp4", "_h264.mp4")
    try:
        ff_cmd = [
            r"C:\ffmpeg-8.0.1-essentials_build\bin\ffmpeg.exe", "-y",
            "-i", output_path,
            "-c:v", "libx264", "-preset", "fast", "-crf", "23",
            "-c:a", "aac", "-b:a", "128k",
            transcoded_path
        ]
        print("[INFO] ffmpeg komutu çalıştırılıyor:", " ".join(ff_cmd))
        proc = subprocess.run(ff_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        if proc.returncode != 0:
            print("[UYARI] ffmpeg dönüş kodu != 0, stderr:", proc.stderr.decode("utf-8", errors="ignore"))
            # başarısızsa orijinal output_path ile devam edebiliriz
            serve_path = output_path
        else:
            serve_path = transcoded_path
    except Exception as e:
        print("[UYARI] ffmpeg çalıştırılamadı veya hata:", e)
        serve_path = output_path

    # son kontrol
    if not os.path.exists(serve_path) or os.path.getsize(serve_path) == 0:
        print("[HATA] Sunulacak video yok veya 0 byte:", serve_path)
        return jsonify({"error": "No valid processed video"}), 500

    # dosyayı gönder ve temizleme başlıkları ekle
    try:
        mimetype = "video/mp4" if serve_path.endswith(".mp4") else "application/octet-stream"
        response = send_file(serve_path, mimetype=mimetype, as_attachment=False)

        # tarayıcıların video oynatırken Range isteği göndermesi için header
        response.headers["Accept-Ranges"] = "bytes"
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["X-Content-Type-Options"] = "nosniff"

        # geçici dosyaları temizle (5s sonra)
        def _cleanup():
            for p in (input_path, output_path, transcoded_path):
                try:
                    if p and os.path.exists(p):
                        os.remove(p)
                except Exception:
                    pass

        Timer(5.0, _cleanup).start()
        return response
    except Exception as e:
        print("[HATA] send_file sırasında hata:", e)
        # temizle dene
        for p in (input_path, output_path, transcoded_path):
            try:
                if p and os.path.exists(p):
                    os.remove(p)
            except:
                pass
        return jsonify({"error": "Failed to send file"}), 500


# ---------------------------------------------------------
#   ARDUINO NOTIFY ENDPOINT (frontend playback bildirimleri için)
# ---------------------------------------------------------
@app.route("/arduino", methods=["POST"])
def arduino_notify():
    """
    Frontend işlenmiş videoyu oynatırken/pauselerken/bitirdiğinde
    buraya action gönderir. action: playback_started|playback_paused|playback_ended
    """
    data = request.get_json(silent=True) or {}
    action = data.get("action", "")
    if not action:
        return jsonify({"error": "action required"}), 400

    payload = action.encode("utf-8") + b"\n"
    if ser is not None:
        try:
            ser.write(payload)
        except Exception as e:
            print("[UYARI] Arduino notify gönderilemedi:", e)
            return jsonify({"status": "failed", "error": str(e)}), 500

    return jsonify({"status": "ok", "action": action})


# -------------------- FLASK BAŞLAT --------------------
if __name__ == "__main__":
    print("[INFO] Flask server çalışıyor: http://127.0.0.1:5000")
    app.run(host="0.0.0.0", port=5000, debug=True)
