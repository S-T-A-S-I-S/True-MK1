"""
S.T.A.S.I.S. Camera Manager
-----------------------------
Handles webcam access, frame capture, and background watching.

Two modes:
  1. On-demand  — capture a single frame when the user asks a question
  2. Watch mode — background thread monitors the feed and flags notable changes

Uses OpenCV for capture. Frames are returned as base64 JPEG strings
so they can be sent directly to the vision API.

Dependencies:
    pip install opencv-python
"""

import cv2
import base64
import threading
import time
import queue
from pathlib import Path
from typing import Optional, Callable


SNAPSHOTS_DIR = Path(__file__).resolve().parent.parent / "data" / "snapshots"
SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)

# How often the background watcher grabs a frame (seconds)
WATCH_INTERVAL = 8.0

# How different two frames need to be to count as "notable" (0–1 scale)
# Lower = more sensitive. 0.15 means ~15% of pixels changed significantly.
CHANGE_THRESHOLD = 0.15


class CameraManager:
    """
    Controls webcam access for STASIS.

    Usage:
        cam = CameraManager()
        frame_b64 = cam.capture_frame()   # returns base64 string or None
        cam.start_watching(callback)       # background monitor
        cam.stop_watching()
    """

    def __init__(self, camera_index: int = 0):
        self.camera_index   = camera_index
        self._cap           = None
        self._watch_thread  = None
        self._watching      = False
        self._last_frame    = None          # numpy array for diff comparison
        self._notify_queue  = queue.Queue() # notable events go here
        self._on_notable: Optional[Callable] = None

        self._open_camera()

    # ─── Public API ────────────────────────────────────────────────────────────

    def capture_frame(self) -> Optional[str]:
        """
        Grab a single frame from the webcam.
        Returns base64-encoded JPEG string, or None on failure.
        """
        if not self._ensure_open():
            return None

        ret, frame = self._cap.read()
        if not ret or frame is None:
            print("[STASIS CAM] Frame capture failed.")
            return None

        return self._encode_frame(frame)

    def capture_and_save(self, label: str = "snapshot") -> Optional[tuple[str, Path]]:
        """
        Capture a frame and save it to disk.
        Returns (base64_string, file_path) or None.
        """
        b64 = self.capture_frame()
        if not b64:
            return None

        ts = time.strftime("%Y%m%d_%H%M%S")
        path = SNAPSHOTS_DIR / f"{label}_{ts}.jpg"

        try:
            img_bytes = base64.b64decode(b64)
            with open(path, "wb") as f:
                f.write(img_bytes)
        except Exception as e:
            print(f"[STASIS CAM] Save failed: {e}")

        return b64, path

    def start_watching(self, on_notable: Callable[[str], None]):
        """
        Start background thread that monitors the feed.
        on_notable: called with a base64 frame string when significant change detected.
        """
        if self._watching:
            return

        self._on_notable = on_notable
        self._watching   = True
        self._watch_thread = threading.Thread(
            target=self._watch_loop, daemon=True
        )
        self._watch_thread.start()
        print("[STASIS CAM] Watch mode active.")

    def stop_watching(self):
        """Stop the background monitor."""
        self._watching = False
        print("[STASIS CAM] Watch mode stopped.")

    def list_cameras(self) -> list[int]:
        """Scan for available camera indices (0–5)."""
        available = []
        for i in range(6):
            cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
            if cap.isOpened():
                available.append(i)
                cap.release()
        return available

    def switch_camera(self, index: int):
        """Switch to a different camera at runtime."""
        self._release()
        self.camera_index = index
        self._open_camera()

    @property
    def is_open(self) -> bool:
        return self._cap is not None and self._cap.isOpened()

    def release(self):
        """Release the camera. Call on app shutdown."""
        self.stop_watching()
        self._release()

    # ─── Internal ──────────────────────────────────────────────────────────────

    def _open_camera(self):
        """Open the webcam. CAP_DSHOW is Windows-specific and faster."""
        try:
            self._cap = cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW)
            if self._cap.isOpened():
                # Set reasonable resolution — not too high (slower encode)
                self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
                self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
                print(f"[STASIS CAM] Camera {self.camera_index} opened.")
            else:
                print(f"[STASIS CAM] Camera {self.camera_index} unavailable.")
                self._cap = None
        except Exception as e:
            print(f"[STASIS CAM] Failed to open camera: {e}")
            self._cap = None

    def _ensure_open(self) -> bool:
        if self.is_open:
            return True
        self._open_camera()
        return self.is_open

    def _release(self):
        if self._cap:
            self._cap.release()
            self._cap = None

    def _encode_frame(self, frame) -> str:
        """Convert an OpenCV frame (numpy array) to base64 JPEG."""
        _, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
        return base64.b64encode(buffer).decode("utf-8")

    def _watch_loop(self):
        """
        Background loop: capture frames every WATCH_INTERVAL seconds,
        compare to last frame, and trigger callback if notably different.
        """
        while self._watching:
            time.sleep(WATCH_INTERVAL)

            if not self._watching:
                break

            if not self._ensure_open():
                continue

            ret, frame = self._cap.read()
                
            if not ret or frame is None:
                continue

            if self._is_notable_change(frame):
                b64 = self._encode_frame(frame)
                if self._on_notable:
                    # Don't block the watch loop — fire and forget
                    threading.Thread(
                        target=self._on_notable,
                        args=(b64,),
                        daemon=True
                    ).start()

            self._last_frame = frame.copy()

    def _is_notable_change(self, current_frame) -> bool:
        """
        Compare current frame to last frame using pixel difference.
        Returns True if change exceeds CHANGE_THRESHOLD.
        """
        if self._last_frame is None:
            self._last_frame = current_frame.copy()
            return False

        try:
            import numpy as np

            # Convert both to grayscale for simpler comparison
            gray_curr = cv2.cvtColor(current_frame,  cv2.COLOR_BGR2GRAY)
            gray_last = cv2.cvtColor(self._last_frame, cv2.COLOR_BGR2GRAY)

            # Absolute difference
            diff = cv2.absdiff(gray_curr, gray_last)

            # Fraction of pixels that changed significantly (threshold >30)
            changed = np.sum(diff > 30)
            total   = diff.size
            ratio   = changed / total

            return ratio > CHANGE_THRESHOLD

        except Exception:
            return False
