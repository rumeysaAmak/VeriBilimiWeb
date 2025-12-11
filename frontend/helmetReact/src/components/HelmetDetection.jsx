import React, { useEffect, useRef, useState } from "react";

function HelmetDetection() {
  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const drawCanvasRef = useRef(null);
  const processedVideoRef = useRef(null);

  const mediaStreamRef = useRef(null);
  const mediaRecorderRef = useRef(null);
  const recordedChunksRef = useRef([]);

  const [loading, setLoading] = useState(false);
  const [isCameraOn, setIsCameraOn] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [recordedBlob, setRecordedBlob] = useState(null);
  const [processedVideoUrl, setProcessedVideoUrl] = useState(null);
  const [sending, setSending] = useState(false);

  // --------------------- KAMERA AÇ / KAPAT ---------------------
  const startCamera = async () => {
    try {
      setLoading(true);
      const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
      mediaStreamRef.current = stream;
      // setIsCameraOn önce yapılır; srcObject useEffect ile atanacak
      setIsCameraOn(true);
    } catch (err) {
      console.error("Camera error:", err);
      setIsCameraOn(false);
    } finally {
      setLoading(false);
    }
  };

  const stopCamera = () => {
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((t) => t.stop());
      mediaStreamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setIsCameraOn(false);
  };

  // videoRef atamasını garantilemek için useEffect ekle
  useEffect(() => {
    if (isCameraOn && videoRef.current && mediaStreamRef.current) {
      try {
        videoRef.current.srcObject = mediaStreamRef.current;
      } catch (e) {
        console.warn("srcObject ataması başarısız:", e);
      }
    }
  }, [isCameraOn]);

  // ------------------- KAYIT BAŞLAT / DURDUR -------------------
  const startRecording = () => {
    if (!mediaStreamRef.current) return;
    recordedChunksRef.current = [];
    const options = { mimeType: "video/webm;codecs=vp9" };
    try {
      const mr = new MediaRecorder(mediaStreamRef.current, options);
      mediaRecorderRef.current = mr;

      mr.ondataavailable = (e) => {
        if (e.data && e.data.size > 0) recordedChunksRef.current.push(e.data);
      };

      mr.onstop = () => {
        const blob = new Blob(recordedChunksRef.current, { type: "video/webm" });
        setRecordedBlob(blob);
      };

      mr.start();
      setIsRecording(true);
    } catch (err) {
      console.error("MediaRecorder error:", err);
    }
  };

  const stopRecording = () => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
      setIsRecording(false);
    }
  };

  // ------------------- KAYDEDİLEN VİDEOYU BACKEND'E GÖNDER -------------------
  const sendRecordedVideo = async () => {
    if (!recordedBlob) {
      alert("Önce bir video kaydetmelisiniz.");
      return;
    }

    setSending(true);
    try {
      const form = new FormData();
      form.append("video", recordedBlob, "recorded.webm");

      const res = await fetch("http://127.0.0.1:5000/predict-video", {
        method: "POST",
        body: form,
      });

      console.log("predict-video status:", res.status, res.statusText);
      // header'ları logla
      console.log("response headers:");
      for (const pair of res.headers.entries()) console.log(pair[0], ":", pair[1]);

      if (!res.ok) {
        const txt = await res.text().catch(() => null);
        console.error("Backend error body:", txt);
        throw new Error("Sunucudan video alınamadı: " + res.status);
      }

      const contentType = res.headers.get("content-type") || "video/mp4";
      const processedBlob = await res.blob();
      console.log("Processed blob size:", processedBlob.size, "type:", processedBlob.type, "inferred content-type:", contentType);

      if (!processedBlob || processedBlob.size === 0) {
        alert("Sunucudan boş/bozuk video dönüldü. Backend loglarını kontrol edin.");
        setSending(false);
        return;
      }

      // Eğer sunucu yanlış content-type verdiyse, içerik-tipini header'a göre düzelt
      const blobToUse = processedBlob.type ? processedBlob : new Blob([processedBlob], { type: contentType });

      const url = URL.createObjectURL(blobToUse);
      if (processedVideoUrl) URL.revokeObjectURL(processedVideoUrl);
      setProcessedVideoUrl(url);

      // opsiyonel: video otomatik oynatmayı dene (kontrollü)
      // setTimeout(()=> processedVideoRef.current?.play?.(), 300);
    } catch (err) {
      console.error("Predict error:", err);
      alert("Tahmin sırasında hata oluştu. Konsolu ve backend loglarını kontrol et.");
    } finally {
      setSending(false);
    }
  };

  // ------------------- PROSESED VIDEO OYNATILDIĞINDA ARDUINO'YA BİLGİ GÖNDER -------------------
  const notifyArduino = async (action) => {
    try {
      await fetch("http://127.0.0.1:5000/arduino", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action }),
      });
    } catch (err) {
      console.error("Arduino notify error:", err);
    }
  };

  // -------------------- HER 200ms'DE (OPSİYONEL) KARE GÖNDERME (KULLANILMIYOR) --------------------
  // Not: artık kaydedilen video backend'e gönderiliyor; canlı frame gönderimi kaldırıldı.

  // -------------------- TEMİZLİK --------------------
  useEffect(() => {
    return () => {
      // cleanup stream
      if (mediaStreamRef.current) {
        mediaStreamRef.current.getTracks().forEach((t) => t.stop());
      }
      if (processedVideoUrl) URL.revokeObjectURL(processedVideoUrl);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div style={{ display: "flex", gap: "20px" }}>
      <div style={{ position: "relative", width: "640px" }}>
        {/* Kamera açık/kapalı durumuna bakılmaksızın video element her zaman render ediliyor.
            isCameraOn ile butonlar ve görünürlük kontrolü yapılıyor. */}
        <video
          ref={videoRef}
          autoPlay
          playsInline
          muted
          style={{
            width: "640px",
            borderRadius: "10px",
            display: isCameraOn ? "block" : "none"
          }}
        />

        {!isCameraOn && (
          <button onClick={startCamera} style={{ marginBottom: 10 }}>
            Kamerayı Başlat
          </button>
        )}
        {isCameraOn && (
          <>
            <button onClick={stopCamera} style={{ marginRight: 8 }}>
              Kamerayı Kapat
            </button>
            {!isRecording ? (
              <button onClick={startRecording}>Kaydı Başlat</button>
            ) : (
              <button onClick={stopRecording}>Kaydı Durdur</button>
            )}
            <div style={{ marginTop: 10 }}>
              {loading && <p>Kamera açılıyor...</p>}
            </div>
          </>
        )}

        {/* Backend'e gönderilen frame için canvas (gerekirse kullanılabilir) */}
        <canvas ref={canvasRef} style={{ display: "none" }} />

        {/* Çizim yapılan overlay canvas (canlı overlay isteniyorsa backend yerine burada yapılabilir) */}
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
        <div style={{ marginTop: 10 }}>
          <button onClick={sendRecordedVideo} disabled={sending || !recordedBlob}>
            {sending ? "Gönderiliyor..." : "Tahmin Yap (Kaydedilen Videoyu Gönder)"}
          </button>
          {recordedBlob && (
            <a
              href={URL.createObjectURL(recordedBlob)}
              download="kayit.webm"
              style={{ marginLeft: 10 }}
            >
              Kaydı İndir
            </a>
          )}
        </div>
      </div>

      <div style={{ width: "640px" }}>
        <h4>Modelin Ürettiği Video</h4>
        {processedVideoUrl ? (
          <video
            ref={processedVideoRef}
            src={processedVideoUrl}
            controls
            style={{ width: "640px", borderRadius: "10px" }}
            onPlay={() => notifyArduino("playback_started")}
            onPause={() => notifyArduino("playback_paused")}
            onEnded={() => notifyArduino("playback_ended")}
          />
        ) : (
          <p>İşlenmiş video burada görünecek.</p>
        )}
      </div>
    </div>
  );
}

export default HelmetDetection;