import React, { useEffect, useRef, useState } from "react";

function HelmetDetection() {
  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const drawCanvasRef = useRef(null);
  const [loading, setLoading] = useState(true);

  // --------------------- KAMERA AÇ ---------------------
  useEffect(() => {
    navigator.mediaDevices.getUserMedia({ video: true })
      .then((stream) => {
        videoRef.current.srcObject = stream;
        setLoading(false);
      })
      .catch((err) => {
        console.error("Camera error:", err);
      });
  }, []);

  // ------------------- BACKEND'E FRAME GÖNDER -------------------
  const sendFrame = async () => {
    if (!videoRef.current) return;

    const canvas = canvasRef.current;
    const video = videoRef.current;

    // Video boyutunu canvas boyutuna ayarla
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;

    const ctx = canvas.getContext("2d");
    ctx.drawImage(video, 0, 0);

    // Base64 formatına çevir
    const base64Image = canvas.toDataURL("image/jpeg");

    try {
      const res = await fetch("http://127.0.0.1:5000/detect", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ image: base64Image }),
      });

      const data = await res.json();
      drawDetections(data); // sonuçları ekranda çiz
    } catch (err) {
      console.error("Backend error:", err);
    }
  };

  // -------------------- TESPİT SONUCUNU ÇİZ --------------------
  const drawDetections = (data) => {
    const canvas = drawCanvasRef.current;
    const video = videoRef.current;
    const ctx = canvas.getContext("2d");

    // video boyutuna eşitle
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;

    // Temizle
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    // Eğer backend NO-HARDHAT dediyse ekrana uyarı yaz
    if (data.no_helmet) {
      ctx.fillStyle = "red";
      ctx.font = "40px Arial";
      ctx.fillText("⚠ KASK YOK!", 20, 50);
    }

    // BBOX çiz
    data.detections.forEach(det => {
      const [x1, y1, x2, y2] = det.bbox;

      ctx.strokeStyle = det.label === "NO-Hardhat" ? "red" : "lime";
      ctx.lineWidth = 3;
      ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);

      ctx.font = "20px Arial";
      ctx.fillStyle = "yellow";
      ctx.fillText(det.label, x1, y1 - 5);
    });
  };

  // -------------------- HER 200ms'DE FRAME GÖNDER --------------------
  useEffect(() => {
    const interval = setInterval(() => {
      sendFrame();
    }, 200);

    return () => clearInterval(interval);
  }, []);

  return (
    <div style={{ position: "relative", width: "640px" }}>
      {loading && <p>Kamera açılıyor...</p>}

      <video
        ref={videoRef}
        autoPlay
        playsInline
        style={{ width: "640px", borderRadius: "10px" }}
      />

      {/* Backend'e gönderilen frame için canvas */}
      <canvas ref={canvasRef} style={{ display: "none" }} />

      {/* Çizim yapılan overlay canvas */}
      <canvas
        ref={drawCanvasRef}
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          width: "640px",
          pointerEvents: "none",
        }}
      />
    </div>
  );
}

export default HelmetDetection;
