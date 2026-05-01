"""
S.T.A.S.I.S. — Main Entry Point
---------------------------------
Run this file to launch the application.
No command line knowledge required — double-click or run via PyInstaller.

Wires together:
  - MemoryManager  (remembers everything)
  - AIEngine       (talks to Ollama)
  - VoiceManager   (optional voice I/O)
  - STASISApp      (the UI)
"""

import sys
import os
from pathlib import Path

# Add project root to path so imports work from any directory
PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.memory_manager import MemoryManager
from core.ai_engine import AIEngine
from voice.voice_manager import VoiceManager
from ui.app import STASISApp


def main():
    print("=" * 50)
    print("  S.T.A.S.I.S. — Initializing Systems...")
    print("=" * 50)

    # Boot order matters:
    # 1. Memory first (AI engine depends on it)
    # 2. AI engine (needs memory for context injection)
    # 3. Voice (optional, independent)
    # 4. UI last (needs everything else ready)

    print("[1/4] Loading memory systems...")
    memory = MemoryManager()

    print("[2/4] Connecting to local AI engine...")
    engine = AIEngine(memory)
    if engine.is_online():
        print(f"      ✓ Ollama connected. Model: {engine.model}")
    else:
        print("      ⚠ Ollama offline. Running in limited mode.")

    print("[3/4] Initializing voice systems...")
    voice = VoiceManager()
    v_status = voice.status
    print(f"      TTS: {'✓' if v_status['tts_available'] else '✗'}  |  STT: {'✓' if v_status['stt_available'] else '✗'}")

    print("[4/4] Launching UI...")
    print("=" * 50)

    app = STASISApp(memory=memory, engine=engine, voice=voice)
    app.run()


if __name__ == "__main__":
    main()
