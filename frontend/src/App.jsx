import React, { useState, useEffect } from "react";
import "./App.css";

function App() {
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loginError, setLoginError] = useState("");

  const [sourceMode, setSourceMode] = useState("upload");
  const [cameraUrl, setCameraUrl] = useState("");
  const [selectedFile, setSelectedFile] = useState(null);

  const [streamUrl, setStreamUrl] = useState(null);
  const [smoothVideoUrl, setSmoothVideoUrl] = useState(null);
  const [sessionId, setSessionId] = useState(null);
  const [confidence, setConfidence] = useState(0.35);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [cleanRecordMode, setCleanRecordMode] = useState(false);

  // Press 'H' anytime to toggle clean Screen-Record Mode
  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.key.toLowerCase() === "h" && isAuthenticated) {
        setCleanRecordMode((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isAuthenticated]);

  useEffect(() => {
    let pollTimer;
    if (sessionId && isAuthenticated) {
      pollTimer = setInterval(async () => {
        try {
          const res = await fetch(`http://127.0.0.1:8000/api/sessions/${sessionId}`);
          if (res.ok) {
            const data = await res.json();
            setResult(data);
            if (data.smooth_video_ready && data.smooth_video_url) {
              setSmoothVideoUrl(data.smooth_video_url);
              clearInterval(pollTimer);
            } else if (data.is_finished) {
              clearInterval(pollTimer);
            }
          }
        } catch (err) {
          console.error("Telemetry polling error:", err);
        }
      }, 300);
    }
    return () => clearInterval(pollTimer);
  }, [sessionId, isAuthenticated]);

  const handleLogin = (e) => {
    e.preventDefault();
    if (
      (username === "admin" && password === "ppe123") ||
      (username === "safety" && password === "site2026")
    ) {
      setIsAuthenticated(true);
      setLoginError("");
    } else {
      setLoginError("Invalid credentials. Click Quick Site Access below.");
    }
  };

  const stopActiveSession = async () => {
    if (sessionId) {
      try {
        await fetch(`http://127.0.0.1:8000/api/sessions/${sessionId}/stop`, { method: "POST" });
      } catch (e) {}
    }
    setStreamUrl(null);
    setSmoothVideoUrl(null);
    setSessionId(null);
    setResult(null);
    setError(null);
    setCleanRecordMode(false);
  };

  const handleFileUploadAndStream = async (file) => {
    if (!file) return;
    await stopActiveSession();
    setSelectedFile(file);
    setLoading(true);
    setError(null);

    const formData = new FormData();
    formData.append("file", file);
    formData.append("confidence", confidence);

    try {
      const response = await fetch("http://127.0.0.1:8000/api/upload-video", {
        method: "POST",
        body: formData,
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Upload failed.");
      setSessionId(data.session_id);
      setStreamUrl(data.stream_url);
      setResult(data);
    } catch (err) {
      setError(err.message || "Backend connection error.");
    } finally {
      setLoading(false);
    }
  };

  const handleConnectLiveCamera = async (e) => {
    if (e) e.preventDefault();
    if (!cameraUrl.trim()) {
      setError("Enter an RTSP/HTTP CCTV link or local webcam ID (0).");
      return;
    }
    await stopActiveSession();
    setLoading(true);
    setError(null);

    const formData = new FormData();
    formData.append("camera_url", cameraUrl.trim());
    formData.append("confidence", confidence);

    try {
      const response = await fetch("http://127.0.0.1:8000/api/connect-live-camera", {
        method: "POST",
        body: formData,
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Camera connection failed.");
      setSessionId(data.session_id);
      setStreamUrl(data.stream_url);
      setResult(data);
    } catch (err) {
      setError(err.message || "Camera connection failed.");
    } finally {
      setLoading(false);
    }
  };

  const formatTime = (sec) => {
    const m = Math.floor(sec / 60);
    const s = Math.floor(sec % 60);
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  };

  // ============================================================================
  // 1. SAFESITE AI OPENING GATE (INDUSTRIAL AMBER & HAZARD SLATE)
  // ============================================================================
  if (!isAuthenticated) {
    return (
      <div
        style={{
          minHeight: "100vh",
          background: "radial-gradient(circle at 50% 0%, #2d1e07 0%, #090b10 60%, #040508 100%)",
          color: "#f8fafc",
          fontFamily: "'Inter', system-ui, sans-serif",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          padding: "24px",
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: "10px",
            padding: "6px 16px",
            borderRadius: "999px",
            background: "rgba(245, 158, 11, 0.12)",
            border: "1px solid rgba(245, 158, 11, 0.35)",
            color: "#fbbf24",
            fontSize: "0.74rem",
            fontWeight: "800",
            letterSpacing: "1px",
            marginBottom: "22px",
          }}
        >
          <span>🦺</span> INDUSTRIAL PPE COMPLIANCE & WORKER TRACKING
        </div>

        <div
          style={{
            width: "100%",
            maxWidth: "460px",
            background: "rgba(15, 18, 26, 0.85)",
            backdropFilter: "blur(18px)",
            border: "1px solid rgba(245, 158, 11, 0.25)",
            borderRadius: "24px",
            padding: "36px",
            boxShadow: "0 25px 70px rgba(0, 0, 0, 0.8)",
          }}
        >
          <div style={{ textAlign: "center", marginBottom: "26px" }}>
            <div
              style={{
                width: "54px",
                height: "54px",
                margin: "0 auto 14px auto",
                borderRadius: "16px",
                background: "linear-gradient(135deg, #d97706, #fbbf24)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                fontSize: "1.6rem",
                boxShadow: "0 0 25px rgba(245, 158, 11, 0.4)",
              }}
            >
              ⛑️
            </div>
            <h1 style={{ margin: "0 0 6px 0", fontSize: "1.8rem", fontWeight: "900" }}>
              SafeSite <span style={{ color: "#fbbf24" }}>AI</span>
            </h1>
            <p style={{ margin: 0, fontSize: "0.84rem", color: "#94a3b8" }}>
              Peak Person Tracking • Safety Helmet & Vest Counting • Non-Compliant Worker ID Alerts
            </p>
          </div>

          <div style={{ display: "flex", gap: "10px", marginBottom: "22px" }}>
            <button
              type="button"
              onClick={() => setIsAuthenticated(true)}
              style={{
                flex: 1,
                padding: "12px",
                borderRadius: "12px",
                border: "1px solid #f59e0b",
                background: "rgba(245, 158, 11, 0.16)",
                color: "#fcd34d",
                fontWeight: "700",
                fontSize: "0.82rem",
                cursor: "pointer",
              }}
            >
              ⚡ HSE Safety Officer
            </button>
            <button
              type="button"
              onClick={() => setIsAuthenticated(true)}
              style={{
                flex: 1,
                padding: "12px",
                borderRadius: "12px",
                border: "1px solid #334155",
                background: "rgba(30, 41, 59, 0.5)",
                color: "#cbd5e1",
                fontWeight: "700",
                fontSize: "0.82rem",
                cursor: "pointer",
              }}
            >
              🏗️ Site Supervisor
            </button>
          </div>

          <form onSubmit={handleLogin}>
            <input
              type="text"
              placeholder="Site Operator ID (admin)"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              style={{
                width: "100%",
                boxSizing: "border-box",
                padding: "12px 14px",
                background: "#080a0f",
                border: "1px solid #27272a",
                borderRadius: "10px",
                color: "#f8fafc",
                marginBottom: "12px",
              }}
            />
            <input
              type="password"
              placeholder="Passcode (ppe123)"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              style={{
                width: "100%",
                boxSizing: "border-box",
                padding: "12px 14px",
                background: "#080a0f",
                border: "1px solid #27272a",
                borderRadius: "10px",
                color: "#f8fafc",
                marginBottom: "16px",
              }}
            />
            {loginError && <div style={{ color: "#fb7185", fontSize: "0.78rem", marginBottom: "12px" }}>{loginError}</div>}
            <button
              type="submit"
              style={{
                width: "100%",
                padding: "13px",
                borderRadius: "12px",
                border: "none",
                background: "linear-gradient(90deg, #d97706, #fbbf24)",
                color: "#181002",
                fontWeight: "800",
                cursor: "pointer",
              }}
            >
              Launch SafeSite PPE Monitor
            </button>
          </form>
        </div>
      </div>
    );
  }

  // Live PPE Telemetry State
  const workersCount = result?.workers_count ?? 0;
  const peakWorkersCount = result?.peak_workers_count ?? 0;
  const helmetsCount = result?.helmets_count ?? 0;
  const vestsCount = result?.vests_count ?? 0;
  const activeViolators = result?.active_violators ?? [];
  const violationsLog = result?.violations ?? [];
  const missingHelmetCount = Math.max(0, workersCount - helmetsCount);
  const hasViolation = activeViolators.length > 0 || missingHelmetCount > 0;
  const hasActiveMedia = Boolean(smoothVideoUrl || streamUrl);

  // ============================================================================
  // 2. FULL-SCREEN PPE MONITOR (IN FRAME, PEAK PERSONS, HELMETS, VESTS, PPE ERROR)
  // ============================================================================
  return (
    <div
      style={{
        position: "relative",
        width: "100vw",
        height: "100vh",
        background: "#040508",
        overflow: "hidden",
        fontFamily: "'Inter', system-ui, sans-serif",
        color: "#f8fafc",
      }}
    >
      {/* FULL-SCREEN VIDEO PLAYER */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          background: "radial-gradient(circle at center, #18140c 0%, #040508 100%)",
        }}
      >
        {!hasActiveMedia ? (
          <div
            style={{
              width: "100%",
              maxWidth: "490px",
              background: "rgba(15, 18, 26, 0.82)",
              backdropFilter: "blur(16px)",
              border: "1px solid rgba(245, 158, 11, 0.28)",
              borderRadius: "22px",
              padding: "30px",
              boxShadow: "0 25px 60px rgba(0,0,0,0.75)",
              zIndex: 20,
            }}
          >
            <h2 style={{ margin: "0 0 6px 0", fontSize: "1.35rem", textAlign: "center" }}>
              Connect Site CCTV or Upload Footage
            </h2>
            <p style={{ margin: "0 0 20px 0", fontSize: "0.82rem", color: "#94a3b8", textAlign: "center" }}>
              Tracks Peak Persons, Helmet & Vest counts, and raises PPE Error alerts
            </p>

            <div
              style={{
                display: "grid",
                gridTemplateColumns: "1fr 1fr",
                gap: "8px",
                background: "#080a0f",
                padding: "5px",
                borderRadius: "12px",
                marginBottom: "18px",
              }}
            >
              <button
                type="button"
                onClick={() => setSourceMode("upload")}
                style={{
                  padding: "9px",
                  borderRadius: "8px",
                  border: "none",
                  background: sourceMode === "upload" ? "#f59e0b" : "transparent",
                  color: sourceMode === "upload" ? "#181002" : "#94a3b8",
                  fontWeight: "800",
                  fontSize: "0.8rem",
                  cursor: "pointer",
                }}
              >
                📁 Upload Site Video
              </button>
              <button
                type="button"
                onClick={() => setSourceMode("live_url")}
                style={{
                  padding: "9px",
                  borderRadius: "8px",
                  border: "none",
                  background: sourceMode === "live_url" ? "#f59e0b" : "transparent",
                  color: sourceMode === "live_url" ? "#181002" : "#94a3b8",
                  fontWeight: "800",
                  fontSize: "0.8rem",
                  cursor: "pointer",
                }}
              >
                📡 Live Site Camera
              </button>
            </div>

            {sourceMode === "upload" ? (
              <label
                style={{
                  display: "block",
                  border: "2px dashed #453211",
                  borderRadius: "14px",
                  padding: "28px 16px",
                  cursor: "pointer",
                  background: "#080a0f",
                  textAlign: "center",
                }}
              >
                <div style={{ fontSize: "2rem", marginBottom: "8px" }}>🦺</div>
                <div style={{ fontSize: "0.9rem", fontWeight: "700", color: "#fbbf24" }}>
                  {loading ? "Starting PPE Scan..." : "Choose Video File (.mp4 / .avi / .mov)"}
                </div>
                <div style={{ fontSize: "0.73rem", color: "#64748b", marginTop: "4px" }}>
                  Streams live immediately & locks into smooth full-FPS loop
                </div>
                <input
                  type="file"
                  accept="video/*"
                  onChange={(e) => handleFileUploadAndStream(e.target.files[0])}
                  hidden
                />
              </label>
            ) : (
              <form onSubmit={handleConnectLiveCamera}>
                <input
                  type="text"
                  placeholder="rtsp://user:pass@192.168.1.50:554/stream1 or 0"
                  value={cameraUrl}
                  onChange={(e) => setCameraUrl(e.target.value)}
                  style={{
                    width: "100%",
                    boxSizing: "border-box",
                    padding: "12px 14px",
                    background: "#080a0f",
                    border: "1px solid #453211",
                    borderRadius: "10px",
                    color: "#f8fafc",
                    fontSize: "0.85rem",
                    fontFamily: "monospace",
                    marginBottom: "12px",
                  }}
                />
                <button
                  type="submit"
                  disabled={loading}
                  style={{
                    width: "100%",
                    padding: "13px",
                    background: "linear-gradient(90deg, #d97706, #fbbf24)",
                    color: "#181002",
                    border: "none",
                    borderRadius: "10px",
                    fontWeight: "800",
                    cursor: "pointer",
                  }}
                >
                  {loading ? "Connecting..." : "📡 Connect Live Camera"}
                </button>
              </form>
            )}
          </div>
        ) : smoothVideoUrl ? (
          <video
            src={smoothVideoUrl}
            autoPlay
            loop
            muted
            playsInline
            style={{ width: "100%", height: "100%", objectFit: "fill" }}
          />
        ) : (
          <img
            src={streamUrl}
            alt="SafeSite Live PPE Feed"
            style={{ width: "100%", height: "100%", objectFit: "fill" }}
          />
        )}
      </div>

      {/* ========================================================================
          TOP-CENTER PPE INVENTORY RIBBON
         ======================================================================== */}
      {hasActiveMedia && (
        <div
          style={{
            position: "absolute",
            top: "14px",
            left: "50%",
            transform: "translateX(-50%)",
            zIndex: 30,
            display: "flex",
            alignItems: "center",
            gap: "16px",
            background: hasViolation ? "rgba(127, 29, 29, 0.65)" : "rgba(10, 12, 18, 0.45)",
            backdropFilter: "blur(8px)",
            border: `1px solid ${hasViolation ? "#ef4444" : "rgba(245, 158, 11, 0.4)"}`,
            borderRadius: "999px",
            padding: "8px 22px",
            boxShadow: hasViolation ? "0 0 28px rgba(239, 68, 68, 0.5)" : "0 8px 30px rgba(0, 0, 0, 0.45)",
            textShadow: "0 1px 4px rgba(0,0,0,0.95)",
          }}
        >
          <div style={{ textAlign: "center" }}>
            <div style={{ fontSize: "0.58rem", color: "#cbd5e1", fontWeight: "700" }}>👷 IN FRAME</div>
            <div style={{ fontSize: "1.1rem", fontWeight: "900", color: "#f8fafc" }}>{workersCount}</div>
          </div>

          <div style={{ width: "1px", height: "26px", background: "rgba(255,255,255,0.16)" }} />

          <div style={{ textAlign: "center" }}>
            <div style={{ fontSize: "0.58rem", color: "#7dd3fc", fontWeight: "700" }}>📈 PEAK PERSONS</div>
            <div style={{ fontSize: "1.1rem", fontWeight: "900", color: "#38bdf8" }}>{peakWorkersCount}</div>
          </div>

          <div style={{ width: "1px", height: "26px", background: "rgba(255,255,255,0.16)" }} />

          <div style={{ textAlign: "center" }}>
            <div style={{ fontSize: "0.58rem", color: "#fde68a", fontWeight: "700" }}>⛑️ HELMETS</div>
            <div style={{ fontSize: "1.1rem", fontWeight: "900", color: "#fbbf24" }}>{helmetsCount}</div>
          </div>

          <div style={{ width: "1px", height: "26px", background: "rgba(255,255,255,0.16)" }} />

          <div style={{ textAlign: "center" }}>
            <div style={{ fontSize: "0.58rem", color: "#fed7aa", fontWeight: "700" }}>🦺 VESTS</div>
            <div style={{ fontSize: "1.1rem", fontWeight: "900", color: "#fb923c" }}>{vestsCount}</div>
          </div>

          <div style={{ width: "1px", height: "26px", background: "rgba(255,255,255,0.16)" }} />

          <div style={{ textAlign: "center" }}>
            <div style={{ fontSize: "0.58rem", color: "#fca5a5", fontWeight: "700" }}>🚨 PPE STATUS</div>
            <div style={{ fontSize: "0.92rem", fontWeight: "900", color: hasViolation ? "#fca5a5" : "#4ade80" }}>
              {hasViolation
                ? `PPE ERROR (${Math.max(activeViolators.length, missingHelmetCount)})`
                : "COMPLIANT"}
            </div>
          </div>
        </div>
      )}

      {/* ========================================================================
          BOTTOM-LEFT NON-COMPLIANT WORKER ID ALERT FEED
         ======================================================================== */}
      {(activeViolators.length > 0 || violationsLog.length > 0) && (
        <div
          style={{
            position: "absolute",
            bottom: cleanRecordMode ? "20px" : "74px",
            left: "20px",
            zIndex: 30,
            width: "295px",
            display: "flex",
            flexDirection: "column",
            gap: "6px",
          }}
        >
          <div style={{ fontSize: "0.66rem", fontWeight: "800", color: "#fca5a5", letterSpacing: "0.8px", textShadow: "0 1px 3px #000" }}>
            ⚠️ PPE ERROR — WORKER IDs
          </div>

          {activeViolators.map((v, idx) => (
            <div
              key={`active-${idx}`}
              style={{
                background: "rgba(153, 27, 27, 0.72)",
                backdropFilter: "blur(8px)",
                borderLeft: "4px solid #ef4444",
                borderRadius: "8px",
                padding: "7px 12px",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                fontSize: "0.76rem",
              }}
            >
              <span>
                <strong style={{ color: "#ffffff" }}>{v.worker_id}</strong> • NO {v.missing}
              </span>
              <span style={{ fontSize: "0.68rem", fontWeight: "800", color: "#fecaca" }}>PPE ERROR</span>
            </div>
          ))}

          {activeViolators.length === 0 &&
            violationsLog.slice(-3).reverse().map((ev, idx) => (
              <div
                key={`log-${idx}`}
                style={{
                  background: "rgba(30, 27, 24, 0.58)",
                  backdropFilter: "blur(8px)",
                  borderLeft: "4px solid #f59e0b",
                  borderRadius: "8px",
                  padding: "6px 12px",
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  fontSize: "0.73rem",
                }}
              >
                <span>
                  <strong>{ev.worker_id}</strong> • {ev.violation}
                </span>
                <span style={{ color: "#fde68a", fontFamily: "monospace" }}>{formatTime(ev.time_sec)}</span>
              </div>
            ))}
        </div>
      )}

      {/* ========================================================================
          BOTTOM-RIGHT COMPACT CONTROL PILL (HIDDEN IN RECORD MODE — PRESS 'H')
         ======================================================================== */}
      {!cleanRecordMode && (
        <div
          style={{
            position: "absolute",
            bottom: "18px",
            right: "20px",
            zIndex: 30,
            display: "flex",
            alignItems: "center",
            gap: "8px",
            background: "rgba(10, 12, 18, 0.75)",
            backdropFilter: "blur(10px)",
            border: "1px solid rgba(245, 158, 11, 0.28)",
            padding: "7px 14px",
            borderRadius: "999px",
          }}
        >
          <label
            style={{
              background: "rgba(245, 158, 11, 0.18)",
              color: "#fcd34d",
              padding: "5px 12px",
              borderRadius: "999px",
              fontSize: "0.74rem",
              fontWeight: "700",
              cursor: "pointer",
            }}
          >
            📁 {selectedFile ? "New Video" : "Upload"}
            <input
              type="file"
              accept="video/*"
              onChange={(e) => handleFileUploadAndStream(e.target.files[0])}
              hidden
            />
          </label>

          {hasActiveMedia && (
            <button
              onClick={() => setCleanRecordMode(true)}
              style={{
                background: "rgba(16, 185, 129, 0.2)",
                color: "#6ee7b7",
                border: "1px solid rgba(16, 185, 129, 0.4)",
                padding: "5px 11px",
                borderRadius: "999px",
                fontSize: "0.74rem",
                fontWeight: "700",
                cursor: "pointer",
              }}
              title="Hides bottom controls for clean screen recording (Press H to restore)"
            >
              🎥 Record Mode
            </button>
          )}

          {smoothVideoUrl && (
            <a
              href={smoothVideoUrl}
              download="SafeSite_PPE_Demo.mp4"
              style={{
                background: "rgba(245, 158, 11, 0.22)",
                color: "#fbbf24",
                padding: "5px 11px",
                borderRadius: "999px",
                fontSize: "0.74rem",
                fontWeight: "700",
                textDecoration: "none",
              }}
            >
              ⬇ MP4
            </a>
          )}

          {sessionId && (
            <a
              href={`http://127.0.0.1:8000/api/sessions/${sessionId}/violations.csv`}
              style={{
                background: "rgba(255,255,255,0.08)",
                color: "#e2e8f0",
                padding: "5px 11px",
                borderRadius: "999px",
                fontSize: "0.74rem",
                fontWeight: "700",
                textDecoration: "none",
              }}
            >
              📥 CSV
            </a>
          )}

          {hasActiveMedia && (
            <button
              onClick={stopActiveSession}
              style={{
                background: "rgba(239, 68, 68, 0.22)",
                color: "#fca5a5",
                border: "none",
                padding: "5px 11px",
                borderRadius: "999px",
                fontSize: "0.74rem",
                fontWeight: "700",
                cursor: "pointer",
              }}
            >
              ■ Clear
            </button>
          )}

          <button
            onClick={() => {
              stopActiveSession();
              setIsAuthenticated(false);
            }}
            style={{
              background: "transparent",
              color: "#94a3b8",
              border: "1px solid rgba(255,255,255,0.15)",
              padding: "5px 10px",
              borderRadius: "999px",
              fontSize: "0.72rem",
              cursor: "pointer",
            }}
          >
            Exit
          </button>
        </div>
      )}

      {error && (
        <div
          style={{
            position: "absolute",
            bottom: "70px",
            right: "20px",
            zIndex: 40,
            background: "rgba(185, 28, 28, 0.9)",
            color: "#fff",
            padding: "8px 14px",
            borderRadius: "10px",
            fontSize: "0.78rem",
          }}
        >
          {error}
        </div>
      )}
    </div>
  );
}

export default App;