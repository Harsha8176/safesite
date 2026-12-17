"""SafeSite AI: Dual-Model PPE Compliance & Worker Tracking Backend.

Combines:
1. YOLOv11 Person Tracker (yolo11n.pt + ByteTrack) -> Accurate In-Frame & Peak Person counts + Worker IDs (W-001...)
2. Custom Trained PPE Detector (SafeGuardAI_V2_best.pt) -> Safety Helmets, Safety Vests & No-Helmet/No-Vest classes
3. Baked-in Video HUD -> Renders top-left telemetry bar AND bottom-left floating Worker ID alert cards into the MP4
"""
from __future__ import annotations

import csv
import io
import os
import shutil
import subprocess
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import cv2
import numpy as np
import torch
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse

BASE = Path(__file__).resolve().parent
STORAGE = BASE / "sessions"
STORAGE.mkdir(exist_ok=True)

PPE_WEIGHTS = Path(os.environ.get("SAFESITE_WEIGHTS", str(BASE / "SafeGuardAI_V2_best.pt")))
PERSON_WEIGHTS = Path(os.environ.get("PERSON_WEIGHTS", str(BASE / "yolo11n.pt")))
VIOLATION_COOLDOWN_SEC = 4.0

sessions: dict[str, dict] = {}
lock = threading.Lock()
MODEL_CACHE: dict = {}


def init_models_once():
    from ultralytics import YOLO

    if not PPE_WEIGHTS.is_file():
        raise FileNotFoundError(
            f"Missing trained PPE model: {PPE_WEIGHTS}. Place SafeGuardAI_V2_best.pt inside {BASE}"
        )

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"[SafeSite AI] Loading PPE model ({PPE_WEIGHTS.name}) & Person Tracker onto {device.upper()}...")

    ppe_model = YOLO(str(PPE_WEIGHTS))
    print(f"[SafeSite AI] {PPE_WEIGHTS.name} classes: {ppe_model.names}")

    person_target = str(PERSON_WEIGHTS) if PERSON_WEIGHTS.is_file() else "yolo11n.pt"
    person_model = YOLO(person_target)

    # Warm-up passes
    dummy = np.zeros((320, 320, 3), dtype=np.uint8)
    ppe_model.predict(dummy, imgsz=320, device=device, verbose=False)
    person_model.predict(dummy, classes=[0], imgsz=320, device=device, verbose=False)

    MODEL_CACHE["ppe_model"] = ppe_model
    MODEL_CACHE["person_model"] = person_model
    MODEL_CACHE["device"] = device
    print("[SafeSite AI] Both models preloaded and ready!")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_models_once()
    yield


app = FastAPI(title="SafeSite AI - PPE Helmet & Vest Compliance System", version="2.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def format_timestamp(seconds: float) -> str:
    return f"{int(seconds // 60):02d}:{int(seconds % 60):02d}"


def draw_glass_panel(frame: np.ndarray, x1: int, y1: int, x2: int, y2: int, alpha: float = 0.58, border_color=(40, 190, 250)):
    h, w = frame.shape[:2]
    x1, y1 = max(0, int(x1)), max(0, int(y1))
    x2, y2 = min(w - 1, int(x2)), min(h - 1, int(y2))
    if x2 <= x1 or y2 <= y1:
        return
    roi = frame[y1:y2, x1:x2]
    dark = np.full(roi.shape, (14, 17, 24), dtype=np.uint8)
    cv2.addWeighted(dark, alpha, roi, 1.0 - alpha, 0, roi)
    if border_color is not None:
        cv2.rectangle(frame, (x1, y1), (x2, y2), border_color, 1, cv2.LINE_AA)


def classify_label(raw_name: str) -> str:
    """Normalizes all standard PPE dataset class names into canonical categories."""
    name = raw_name.strip().lower().replace("_", "-").replace(" ", "-")
    if any(k in name for k in ("no-helmet", "no-hardhat", "no-hard-hat", "without-helmet", "nohelmet", "bare-head", "head")):
        return "no_helmet"
    if any(k in name for k in ("no-vest", "no-safety-vest", "without-vest", "novest", "no-jacket")):
        return "no_vest"
    if any(k in name for k in ("helmet", "hardhat", "hard-hat")):
        return "helmet"
    if any(k in name for k in ("vest", "safety-vest", "jacket", "reflective", "hi-vis")):
        return "vest"
    if any(k in name for k in ("person", "worker", "human")):
        return "person"
    return "other"


def draw_bottom_left_ppe_stack(
    frame: np.ndarray,
    active_violators: list[dict],
    violation_log: list[dict],
):
    """Bakes the bottom-left floating Worker ID & PPE violation alert cards directly into the video."""
    h, _ = frame.shape[:2]

    if active_violators:
        items = [
            {
                "label": f"{v['worker_id']}  |  NO {v['missing']}",
                "badge": "PPE ERROR",
                "is_active": True,
            }
            for v in active_violators[:4]
        ]
    elif violation_log:
        items = [
            {
                "label": f"{ev['worker_id']}  |  {ev['violation']}",
                "badge": format_timestamp(ev["time_sec"]),
                "is_active": False,
            }
            for ev in reversed(violation_log[-3:])
        ]
    else:
        return

    card_w = 290
    card_h = 28
    gap = 6
    x1 = 16
    x2 = x1 + card_w
    bottom_y = h - 22

    for idx, item in enumerate(reversed(items)):
        y2 = bottom_y - idx * (card_h + gap)
        y1 = y2 - card_h
        if y1 < 75:
            break

        roi = frame[y1:y2, x1:x2]
        bg_bgr = (27, 27, 153) if item["is_active"] else (24, 27, 30)
        bg = np.full(roi.shape, bg_bgr, dtype=np.uint8)
        cv2.addWeighted(bg, 0.74, roi, 0.26, 0, roi)

        accent = (68, 68, 239) if item["is_active"] else (11, 158, 245)
        cv2.rectangle(frame, (x1, y1), (x2, y2), (55, 65, 85), 1, cv2.LINE_AA)
        cv2.rectangle(frame, (x1, y1), (x1 + 4, y2), accent, -1)

        cv2.putText(
            frame, item["label"], (x1 + 12, y1 + 19),
            cv2.FONT_HERSHEY_SIMPLEX, 0.40, (248, 250, 252), 1, cv2.LINE_AA
        )

        badge_col = (202, 202, 254) if item["is_active"] else (138, 230, 253)
        (bw, _), _ = cv2.getTextSize(item["badge"], cv2.FONT_HERSHEY_SIMPLEX, 0.36, 1)
        cv2.putText(
            frame, item["badge"], (x2 - bw - 10, y1 + 18),
            cv2.FONT_HERSHEY_SIMPLEX, 0.36, badge_col, 1, cv2.LINE_AA
        )

    header_y = bottom_y - len(items) * (card_h + gap) - 4
    if header_y > 65:
        cv2.putText(
            frame, "PPE ERROR - WORKER IDs", (x1 + 2, header_y),
            cv2.FONT_HERSHEY_SIMPLEX, 0.36, (165, 165, 252), 1, cv2.LINE_AA
        )


def analyze_and_annotate_frame(
    frame: np.ndarray,
    person_result,
    ppe_result,
    t_sec: float,
    peak_workers: int,
    worker_cooldowns: dict[int, float],
    violation_log: list[dict],
):
    """Combines person tracks with PPE detections, bakes bottom-left IDs, and raises PPE ERROR."""
    h, w = frame.shape[:2]

    persons = []      # [(tid, x1, y1, x2, y2)]
    helmets = []      # [(x1, y1, x2, y2)]
    vests = []        # [(x1, y1, x2, y2)]
    no_helmets = []   # [(x1, y1, x2, y2)]
    no_vests = []     # [(x1, y1, x2, y2)]

    # 1. Extract tracked workers from person_model
    p_boxes = person_result.boxes
    if p_boxes is not None and len(p_boxes) > 0:
        xyxy_list = p_boxes.xyxy.cpu().numpy()
        id_list = p_boxes.id.int().cpu().tolist() if p_boxes.id is not None else [-1] * len(xyxy_list)
        for idx, (box, tid) in enumerate(zip(xyxy_list, id_list)):
            x1, y1, x2, y2 = map(int, box)
            track_id = tid if tid != -1 else (idx + 1)
            persons.append((track_id, x1, y1, x2, y2))

    # 2. Extract helmets, vests, and explicit violation boxes from SafeGuardAI_V2_best.pt
    ppe_names = ppe_result.names
    ppe_boxes = ppe_result.boxes
    if ppe_boxes is not None and len(ppe_boxes) > 0:
        xyxy_list = ppe_boxes.xyxy.cpu().numpy()
        cls_list = ppe_boxes.cls.int().cpu().tolist()
        for box, cls_id in zip(xyxy_list, cls_list):
            x1, y1, x2, y2 = map(int, box)
            raw_cls = ppe_names.get(cls_id, "")
            cat = classify_label(raw_cls)
            if cat == "helmet":
                helmets.append((x1, y1, x2, y2))
                cv2.rectangle(frame, (x1, y1), (x2, y2), (245, 200, 60), 2, cv2.LINE_AA)
                cv2.putText(frame, "HELMET", (x1, max(14, y1 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (245, 200, 60), 1, cv2.LINE_AA)
            elif cat == "vest":
                vests.append((x1, y1, x2, y2))
                cv2.rectangle(frame, (x1, y1), (x2, y2), (255, 165, 30), 2, cv2.LINE_AA)
                cv2.putText(frame, "VEST", (x1, max(14, y1 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (255, 165, 30), 1, cv2.LINE_AA)
            elif cat == "no_helmet":
                no_helmets.append((x1, y1, x2, y2))
                cv2.rectangle(frame, (x1, y1), (x2, y2), (60, 70, 255), 2, cv2.LINE_AA)
                cv2.putText(frame, "NO HELMET", (x1, max(14, y1 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.40, (90, 100, 255), 1, cv2.LINE_AA)
            elif cat == "no_vest":
                no_vests.append((x1, y1, x2, y2))
                cv2.rectangle(frame, (x1, y1), (x2, y2), (60, 70, 255), 2, cv2.LINE_AA)
                cv2.putText(frame, "NO VEST", (x1, max(14, y1 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.40, (90, 100, 255), 1, cv2.LINE_AA)

    # 3. Match PPE & violations to each tracked worker
    active_violators = []
    compliant_count = 0

    for tid, px1, py1, px2, py2 in persons:
        pw = max(1, px2 - px1)
        ph = max(1, py2 - py1)

        head_top = py1 - int(0.18 * ph)
        head_bot = py1 + int(0.45 * ph)
        torso_top = py1 + int(0.15 * ph)
        torso_bot = py1 + int(0.85 * ph)

        has_helmet = any(
            (px1 - 0.15 * pw) <= ((hx1 + hx2) / 2.0) <= (px2 + 0.15 * pw)
            and head_top <= ((hy1 + hy2) / 2.0) <= head_bot
            for hx1, hy1, hx2, hy2 in helmets
        )
        if any(
            (px1 - 0.15 * pw) <= ((nhx1 + nhx2) / 2.0) <= (px2 + 0.15 * pw)
            and head_top <= ((nhy1 + nhy2) / 2.0) <= head_bot
            for nhx1, nhy1, nhx2, nhy2 in no_helmets
        ):
            has_helmet = False

        has_vest = any(
            (px1 - 0.10 * pw) <= ((vx1 + vx2) / 2.0) <= (px2 + 0.10 * pw)
            and torso_top <= ((vy1 + vy2) / 2.0) <= torso_bot
            for vx1, vy1, vx2, vy2 in vests
        )
        if any(
            (px1 - 0.10 * pw) <= ((nvx1 + nvx2) / 2.0) <= (px2 + 0.10 * pw)
            and torso_top <= ((nvy1 + nvy2) / 2.0) <= torso_bot
            for nvx1, nvy1, nvx2, nvy2 in no_vests
        ):
            has_vest = False

        missing = []
        if not has_helmet:
            missing.append("HELMET")
        if not has_vest:
            missing.append("VEST")

        worker_code = f"W-{tid:03d}"

        if not missing:
            compliant_count += 1
            col = (80, 230, 130)
            cv2.rectangle(frame, (px1, py1), (px2, py2), col, 2, cv2.LINE_AA)
            tag = f"{worker_code} | PPE OK"
            cv2.rectangle(frame, (px1, max(4, py1 - 24)), (min(w - 1, px1 + 145), max(24, py1)), (14, 22, 18), -1)
            cv2.putText(frame, tag, (px1 + 5, max(18, py1 - 7)), cv2.FONT_HERSHEY_SIMPLEX, 0.43, col, 1, cv2.LINE_AA)
        else:
            col = (60, 70, 255)
            missing_str = " + ".join(missing)
            active_violators.append({
                "worker_id": worker_code,
                "missing": missing_str,
                "time_sec": round(t_sec, 1),
            })

            cv2.rectangle(frame, (px1, py1), (px2, py2), col, 3, cv2.LINE_AA)
            tag = f"{worker_code} | PPE ERROR: NO {missing_str}"
            (tw, th), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
            by1 = max(4, py1 - th - 10)
            cv2.rectangle(frame, (px1, by1), (min(w - 1, px1 + tw + 12), by1 + th + 8), (35, 12, 18), -1)
            cv2.putText(frame, tag, (px1 + 6, by1 + th + 3), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (110, 120, 255), 1, cv2.LINE_AA)

            last_logged = worker_cooldowns.get(tid, -1e6)
            if (t_sec - last_logged) >= VIOLATION_COOLDOWN_SEC:
                worker_cooldowns[tid] = t_sec
                violation_log.append({
                    "time_sec": round(t_sec, 2),
                    "worker_id": worker_code,
                    "violation": f"Missing {missing_str}",
                    "status": "PPE_ERROR",
                })

    # 4. Fallback if PPE model detected no_helmet/no_vest boxes without a tracked person box
    if len(active_violators) == 0 and (len(no_helmets) > 0 or len(no_vests) > 0):
        unassigned_missing = []
        if len(no_helmets) > 0:
            unassigned_missing.append("HELMET")
        if len(no_vests) > 0:
            unassigned_missing.append("VEST")
        active_violators.append({
            "worker_id": "W-001",
            "missing": " + ".join(unassigned_missing),
            "time_sec": round(t_sec, 1),
        })

    effective_workers = max(len(persons), len(active_violators))
    new_peak = max(peak_workers, effective_workers)

    # 5. Bake Bottom-Left Floating Worker ID Cards into the MP4 Frame
    draw_bottom_left_ppe_stack(frame, active_violators, violation_log)

    # 6. Embedded Top-Left Compact Telemetry Pill
    has_alert = len(active_violators) > 0
    border_col = (60, 70, 255) if has_alert else (40, 195, 250)
    draw_glass_panel(frame, 14, 14, 540, 50, alpha=0.60, border_color=border_col)
    cv2.circle(frame, (30, 32), 5, border_col, -1, cv2.LINE_AA)
    summary = (
        f"SAFESITE AI | IN FRAME: {effective_workers} | PEAK: {new_peak} | "
        f"HELMETS: {len(helmets)} | VESTS: {len(vests)} | {format_timestamp(t_sec)}"
    )
    cv2.putText(frame, summary, (44, 37), cv2.FONT_HERSHEY_SIMPLEX, 0.40, (242, 248, 252), 1, cv2.LINE_AA)

    if has_alert:
        cv2.rectangle(frame, (2, 2), (w - 3, h - 3), (60, 70, 255), 3)

    return {
        "workers_count": effective_workers,
        "peak_workers_count": new_peak,
        "helmets_count": len(helmets),
        "vests_count": len(vests),
        "compliant_count": compliant_count,
        "active_violators": active_violators,
    }


def find_ffmpeg() -> str | None:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return shutil.which("ffmpeg")


def encode_smooth_mp4(raw_mp4: Path, final_mp4: Path) -> bool:
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        return False
    cmd = [
        str(ffmpeg), "-y", "-loglevel", "error", "-i", str(raw_mp4),
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(final_mp4),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return res.returncode == 0 and final_mp4.exists()


def snapshot(session_id: str) -> dict:
    with lock:
        s = sessions.get(session_id)
        if s is None:
            raise HTTPException(status_code=404, detail="Session not found")
        return {
            k: v for k, v in s.items()
            if k not in ("video_source", "output_path", "stop_event", "latest_jpeg")
        }


def patch(session_id: str, **changes) -> None:
    with lock:
        if session_id in sessions:
            sessions[session_id].update(changes)


def run_video_pipeline(session_id: str):
    with lock:
        s = sessions.get(session_id)
        if s is None:
            return
        source = Path(s["video_source"])
        output_mp4 = Path(s["output_path"])
        stop_event = s["stop_event"]
        confidence = float(s["confidence"])

    raw_mp4 = output_mp4.parent / "raw_ppe.mp4"
    if not MODEL_CACHE:
        init_models_once()

    ppe_model = MODEL_CACHE["ppe_model"]
    person_model = MODEL_CACHE["person_model"]
    device = MODEL_CACHE["device"]

    if getattr(person_model, "predictor", None) is not None:
        person_model.predictor.trackers = []

    cap = cv2.VideoCapture(str(source))
    fps = cap.get(cv2.CAP_PROP_FPS)
    if not np.isfinite(fps) or not 1 <= fps <= 120:
        fps = 30.0

    total_frames = max(0, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
    sw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    sh = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    width = max(2, (min(sw, 960) // 2) * 2)
    height = max(2, (int(round(sh * width / sw)) // 2) * 2)

    writer = cv2.VideoWriter(str(raw_mp4), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))

    worker_cooldowns = {}
    violation_log = []
    frame_index = 0
    peak_workers = 0
    started_wall = time.perf_counter()

    try:
        while cap.isOpened() and not stop_event.is_set():
            ret, frame = cap.read()
            if not ret:
                break

            if frame.shape[1] != width or frame.shape[0] != height:
                frame = cv2.resize(frame, (width, height), interpolation=cv2.INTER_AREA)

            t_sec = frame_index / fps

            person_res = person_model.track(
                frame, classes=[0], persist=True, tracker="bytetrack.yaml",
                conf=confidence, imgsz=384, device=device, verbose=False
            )[0]

            ppe_res = ppe_model.predict(
                frame, conf=0.22, imgsz=416, device=device, verbose=False
            )[0]

            metrics = analyze_and_annotate_frame(
                frame, person_res, ppe_res, t_sec, peak_workers, worker_cooldowns, violation_log
            )
            peak_workers = metrics["peak_workers_count"]
            writer.write(frame)
            frame_index += 1

            if frame_index % 2 == 0:
                ok_jpg, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
                prog = round(min(96.0, 96.0 * frame_index / total_frames), 1) if total_frames else 50.0
                patch(
                    session_id,
                    processed_frames=frame_index,
                    progress=prog,
                    elapsed_sec=round(time.perf_counter() - started_wall, 1),
                    workers_count=metrics["workers_count"],
                    peak_workers_count=peak_workers,
                    helmets_count=metrics["helmets_count"],
                    vests_count=metrics["vests_count"],
                    compliant_count=metrics["compliant_count"],
                    active_violators=metrics["active_violators"],
                    violation_count=len(violation_log),
                    violations=list(violation_log),
                    latest_jpeg=buf.tobytes() if ok_jpg else None,
                    connection_status=f"LIVE PPE SCAN ({int(prog)}%)",
                )

        cap.release()
        writer.release()

        if stop_event.is_set():
            return

        patch(session_id, connection_status="ENCODING SMOOTH MP4...", progress=98.0)
        if encode_smooth_mp4(raw_mp4, output_mp4):
            raw_mp4.unlink(missing_ok=True)
            patch(
                session_id,
                status="smooth_ready",
                smooth_video_ready=True,
                smooth_video_url=f"http://127.0.0.1:8000/api/sessions/{session_id}/smooth-video",
                progress=100.0,
                connection_status="SMOOTH PLAYBACK READY",
            )
        else:
            patch(session_id, status="done", is_finished=True, connection_status="SCAN COMPLETE")

    except Exception as exc:
        patch(session_id, status="error", connection_status=f"ERROR: {exc}")
    finally:
        if cap.isOpened():
            cap.release()


def generate_live_camera_stream(session_id: str):
    with lock:
        s = sessions.get(session_id)
        if s is None:
            return
        source = s["video_source"]
        stop_event = s["stop_event"]
        confidence = float(s["confidence"])

    ppe_model = MODEL_CACHE["ppe_model"]
    person_model = MODEL_CACHE["person_model"]
    device = MODEL_CACHE["device"]

    if getattr(person_model, "predictor", None) is not None:
        person_model.predictor.trackers = []

    cap = cv2.VideoCapture(source)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    worker_cooldowns = {}
    violation_log = []
    frame_index = 0
    peak_workers = 0
    started_wall = time.perf_counter()

    try:
        while cap.isOpened() and not stop_event.is_set():
            ret, raw_frame = cap.read()
            if not ret:
                time.sleep(0.2)
                continue

            frame_index += 1
            if frame_index % 2 != 0:
                continue

            h, w = raw_frame.shape[:2]
            if w > 854:
                scale = 854 / float(w)
                frame = cv2.resize(raw_frame, (854, int(h * scale)), interpolation=cv2.INTER_LINEAR)
            else:
                frame = raw_frame

            t_sec = time.perf_counter() - started_wall
            person_res = person_model.track(
                frame, classes=[0], persist=True, tracker="bytetrack.yaml",
                conf=confidence, imgsz=384, device=device, verbose=False
            )[0]
            ppe_res = ppe_model.predict(
                frame, conf=0.22, imgsz=416, device=device, verbose=False
            )[0]

            metrics = analyze_and_annotate_frame(
                frame, person_res, ppe_res, t_sec, peak_workers, worker_cooldowns, violation_log
            )
            peak_workers = metrics["peak_workers_count"]
            patch(
                session_id,
                processed_frames=frame_index,
                elapsed_sec=round(t_sec, 1),
                workers_count=metrics["workers_count"],
                peak_workers_count=peak_workers,
                helmets_count=metrics["helmets_count"],
                vests_count=metrics["vests_count"],
                compliant_count=metrics["compliant_count"],
                active_violators=metrics["active_violators"],
                violation_count=len(violation_log),
                violations=list(violation_log),
            )

            ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
            if ok:
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + buf.tobytes() + b"\r\n"
    finally:
        cap.release()


@app.post("/api/upload-video")
async def upload_video(file: UploadFile = File(...), confidence: float = Form(0.35)):
    suffix = Path(file.filename or "video.mp4").suffix.lower()
    sid = uuid.uuid4().hex[:12]
    folder = STORAGE / sid
    folder.mkdir(parents=True)
    source = folder / f"source{suffix}"

    with source.open("wb") as out:
        while chunk := await file.read(1024 * 1024):
            out.write(chunk)
    await file.close()

    with lock:
        sessions[sid] = {
            "session_id": sid,
            "source_type": "video",
            "video_source": str(source),
            "output_path": str(folder / "safesite_annotated.mp4"),
            "filename": file.filename,
            "status": "streaming",
            "connection_status": "LIVE PPE DETECTION",
            "stream_url": f"http://127.0.0.1:8000/api/sessions/{sid}/stream",
            "smooth_video_ready": False,
            "smooth_video_url": None,
            "progress": 1.0,
            "workers_count": 0,
            "peak_workers_count": 0,
            "helmets_count": 0,
            "vests_count": 0,
            "compliant_count": 0,
            "active_violators": [],
            "violation_count": 0,
            "violations": [],
            "processed_frames": 0,
            "elapsed_sec": 0,
            "is_finished": False,
            "stop_event": threading.Event(),
            "confidence": confidence,
            "latest_jpeg": None,
        }

    threading.Thread(target=run_video_pipeline, args=(sid,), daemon=True).start()
    return snapshot(sid)


@app.post("/api/connect-live-camera")
async def connect_live_camera(camera_url: str = Form(...), confidence: float = Form(0.35)):
    clean = camera_url.strip()
    source = int(clean) if clean.isdigit() else clean
    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        cap.release()
        raise HTTPException(400, "Could not connect to CCTV camera stream.")
    cap.release()

    sid = uuid.uuid4().hex[:12]
    with lock:
        sessions[sid] = {
            "session_id": sid,
            "source_type": "live",
            "video_source": source,
            "output_path": "",
            "filename": clean,
            "status": "streaming",
            "connection_status": "LIVE CCTV STREAM",
            "stream_url": f"http://127.0.0.1:8000/api/sessions/{sid}/stream",
            "smooth_video_ready": False,
            "smooth_video_url": None,
            "progress": 100.0,
            "workers_count": 0,
            "peak_workers_count": 0,
            "helmets_count": 0,
            "vests_count": 0,
            "compliant_count": 0,
            "active_violators": [],
            "violation_count": 0,
            "violations": [],
            "processed_frames": 0,
            "elapsed_sec": 0,
            "is_finished": False,
            "stop_event": threading.Event(),
            "confidence": confidence,
            "latest_jpeg": None,
        }
    return snapshot(sid)


@app.get("/api/sessions/{sid}/stream")
def stream_session(sid: str):
    with lock:
        s = sessions.get(sid)
        if not s:
            raise HTTPException(404, "Session not found")
        is_live = s["source_type"] == "live"

    if is_live:
        return StreamingResponse(generate_live_camera_stream(sid), media_type="multipart/x-mixed-replace; boundary=frame")

    def live_preview_gen():
        last_jpg = None
        while True:
            with lock:
                cur = sessions.get(sid)
                if not cur:
                    break
                jpg = cur.get("latest_jpeg")
                done = cur.get("smooth_video_ready") or cur.get("is_finished")
            if jpg and jpg != last_jpg:
                last_jpg = jpg
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
            if done:
                break
            time.sleep(0.03)

    return StreamingResponse(live_preview_gen(), media_type="multipart/x-mixed-replace; boundary=frame")


@app.get("/api/sessions/{sid}/smooth-video")
def get_smooth_video(sid: str):
    with lock:
        s = sessions.get(sid)
        if not s or not s.get("smooth_video_ready"):
            raise HTTPException(409, "Smooth video still encoding")
        path = Path(s["output_path"])
    return FileResponse(path, media_type="video/mp4", headers={"Cache-Control": "no-store"})


@app.get("/api/sessions/{sid}")
def get_session(sid: str):
    return snapshot(sid)


@app.get("/api/sessions/{sid}/violations.csv")
def download_violations(sid: str):
    s = snapshot(sid)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=["time_sec", "worker_id", "violation", "status"])
    writer.writeheader()
    writer.writerows(s["violations"])
    return Response(
        buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="safesite_{sid}_ppe_violations.csv"'},
    )


@app.post("/api/sessions/{sid}/stop")
def stop_session(sid: str):
    with lock:
        s = sessions.get(sid)
        if s:
            s["stop_event"].set()
            s["is_finished"] = True
    return {"status": "stopped"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend:app", host="127.0.0.1", port=8000, reload=False)