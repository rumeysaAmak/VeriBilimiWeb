import React, { useState } from "react";

function HelmetVideo() {
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);

  const uploadVideo = async (e) => {
    const file = e.target.files[0];
    if (!file) return;

    setLoading(true);

    const formData = new FormData();
    formData.append("video", file);

    const res = await fetch("http://127.0.0.1:5000/detect_video", {
      method: "POST",
      body: formData,
    });

    const data = await res.json();
    setResult(data);
    setLoading(false);
  };

  return (
    <div style={{ padding: "20px" }}>
      <h2>Video Yükleyerek Kask Tespiti</h2>

      <input type="file" accept="video/*" onChange={uploadVideo} />

      {loading && <p>Video işleniyor... Lütfen bekleyin.</p>}

      {result && (
        <div style={{ marginTop: "20px", padding: "15px", background: "#eee" }}>
          <h3>SONUÇ:</h3>
          <p><strong>{result.result}</strong></p>
          <p>Toplam Frame: {result.total_frames}</p>
          <p>Kask Yok Frame Sayısı: {result.helmet_missing_frames}</p>
        </div>
      )}
    </div>
  );
}

export default HelmetVideo;
