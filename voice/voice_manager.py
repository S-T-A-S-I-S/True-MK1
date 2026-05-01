"""
S.T.A.S.I.S. Voice Manager
----------------------------
Handles:
  - Text-to-Speech (TTS) via Coqui/XTTS v2
  - Speech-to-Text (STT) via faster-whisper or SpeechRecognition
  
Designed to be optional — if voice deps aren't installed,
the app still runs fine in text-only mode.
"""

import os
import threading
import queue
from pathlib import Path

# ─── Optional imports with graceful fallback ────────────────────────────────
try:
    import torch
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False

try:
    from TTS.api import TTS
    COQUI_AVAILABLE = True
except ImportError:
    COQUI_AVAILABLE = False

try:
    import speech_recognition as sr
    STT_AVAILABLE = True
except ImportError:
    STT_AVAILABLE = False

try:
    import pygame
    pygame.mixer.init()
    PYGAME_AVAILABLE = True
except Exception:
    PYGAME_AVAILABLE = False


BASE_DIR   = Path(__file__).resolve().parent.parent
VOICES_DIR = BASE_DIR / "data" / "voices"
VOICES_DIR.mkdir(parents=True, exist_ok=True)

TTS_OUTPUT_FILE = VOICES_DIR / "tts_output.wav"


class VoiceManager:
    """
    Manages voice I/O for STASIS.

    Designed to be non-blocking — TTS runs in a background thread
    so the UI doesn't freeze while audio plays.

    Usage:
        voice = VoiceManager()
        voice.speak("Analysis complete.")
        text = voice.listen()  # Returns transcribed string or None
    """

    def __init__(self):
        self.tts_engine   = None
        self.recognizer   = None
        self.tts_enabled  = False
        self.stt_enabled  = False
        self._tts_queue   = queue.Queue()
        self._tts_thread  = None

        self._init_tts()
        self._init_stt()

    # ─── Public API ────────────────────────────────────────────────────────────

    def speak(self, text: str, blocking: bool = False):
        """
        Convert text to speech and play it.
        Non-blocking by default — queues audio and returns immediately.
        """
        if not self.tts_enabled:
            return  # Silent no-op if TTS not available

        if blocking:
            self._speak_now(text)
        else:
            self._tts_queue.put(text)
            if self._tts_thread is None or not self._tts_thread.is_alive():
                self._tts_thread = threading.Thread(
                    target=self._tts_worker, daemon=True
                )
                self._tts_thread.start()

    def listen(self, timeout: int = 5) -> str | None:
        """
        Listen to the microphone and return transcribed text.
        Returns None if nothing is heard or STT isn't available.
        """
        if not self.stt_enabled:
            return None

        try:
            with sr.Microphone() as source:
                self.recognizer.adjust_for_ambient_noise(source, duration=0.5)
                audio = self.recognizer.listen(source, timeout=timeout)
            text = self.recognizer.recognize_google(audio)  # Online fallback
            return text.strip()
        except sr.WaitTimeoutError:
            return None
        except sr.UnknownValueError:
            return None
        except Exception as e:
            print(f"[STASIS VOICE] STT error: {e}")
            return None

    def stop_speaking(self):
        """Interrupt any current or queued audio."""
        # Clear the queue
        while not self._tts_queue.empty():
            try:
                self._tts_queue.get_nowait()
            except queue.Empty:
                break
        if PYGAME_AVAILABLE:
            try:
                pygame.mixer.music.stop()
            except Exception:
                pass

    @property
    def status(self) -> dict:
        """Return current voice system status for the UI."""
        return {
            "tts_available": self.tts_enabled,
            "stt_available": self.stt_enabled,
            "torch_available": TORCH_AVAILABLE,
            "coqui_available": COQUI_AVAILABLE,
            "stt_lib_available": STT_AVAILABLE
        }

    # ─── Init ──────────────────────────────────────────────────────────────────

    def _init_tts(self):
        if not COQUI_AVAILABLE:
            print("[STASIS VOICE] Coqui TTS not installed. Voice output disabled.")
            return
        if not TORCH_AVAILABLE:
            print("[STASIS VOICE] PyTorch not found. TTS disabled.")
            return

        try:
            # XTTS v2 — high quality, multilingual
            # This downloads the model on first run (~1.8GB)
            self.tts_engine = TTS(
                model_name="tts_models/multilingual/multi-dataset/xtts_v2",
                progress_bar=False,
                gpu=torch.cuda.is_available()
            )
            self.tts_enabled = True
            print("[STASIS VOICE] XTTS v2 loaded successfully.")
        except Exception as e:
            print(f"[STASIS VOICE] TTS init failed: {e}")
            self.tts_enabled = False

    def _init_stt(self):
        if not STT_AVAILABLE:
            print("[STASIS VOICE] SpeechRecognition not installed. STT disabled.")
            return

        try:
            self.recognizer = sr.Recognizer()
            self.stt_enabled = True
            print("[STASIS VOICE] STT initialized.")
        except Exception as e:
            print(f"[STASIS VOICE] STT init failed: {e}")
            self.stt_enabled = False

    # ─── Internal ──────────────────────────────────────────────────────────────

    def _tts_worker(self):
        """Background thread that processes the TTS queue."""
        while True:
            try:
                text = self._tts_queue.get(timeout=2)
                self._speak_now(text)
                self._tts_queue.task_done()
            except queue.Empty:
                break

    def _speak_now(self, text: str):
        """Synthesize and play audio synchronously."""
        if not self.tts_engine:
            return
        try:
            self.tts_engine.tts_to_file(
                text=text,
                speaker="Ana Florence",   # XTTS v2 speaker name — customize this
                language="en",
                file_path=str(TTS_OUTPUT_FILE)
            )
            self._play_audio(str(TTS_OUTPUT_FILE))
        except Exception as e:
            print(f"[STASIS VOICE] TTS synthesis error: {e}")

    def _play_audio(self, path: str):
        """Play a WAV file using pygame."""
        if not PYGAME_AVAILABLE:
            return
        try:
            pygame.mixer.music.load(path)
            pygame.mixer.music.play()
            while pygame.mixer.music.get_busy():
                pygame.time.Clock().tick(10)
        except Exception as e:
            print(f"[STASIS VOICE] Playback error: {e}")
