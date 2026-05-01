"""
S.T.A.S.I.S. Setup Engine
---------------------------
All installation logic lives here, cleanly separated from the GUI.
The GUI calls these functions and receives progress updates via callbacks.

Steps performed:
  1.  Verify Python version (3.10+)
  2.  Create / verify virtual environment
  3.  Upgrade pip
  4.  Install core Python packages
  5.  Install vision packages (opencv, anthropic)
  6.  Install voice packages (TTS, torch, etc.)
  7.  Check if Ollama is installed → if not, download + run installer
  8.  Pull the Mistral model via Ollama
  9.  Create required data directories
  10. Write default config if missing
  11. Create desktop shortcut to LAUNCH.bat
  12. Mark install as complete (install.lock)
"""

import os
import sys
import json
import shutil
import subprocess
import platform
import urllib.request
import tempfile
import time
from pathlib import Path
from typing import Callable, Optional


# ─── Package lists ─────────────────────────────────────────────────────────────

CORE_PACKAGES = [
    "requests>=2.31.0",
    "ttkbootstrap>=1.10.1",
    "anthropic>=0.25.0",
]

VISION_PACKAGES = [
    "opencv-python>=4.8.0",
    "numpy>=1.24.0",
]

VOICE_PACKAGES = [
    # torch CPU — no CUDA required. GPU users can upgrade separately.
    "torch==2.2.2+cpu",
    "torchaudio==2.2.2+cpu",
    "TTS>=0.22.0",
    "SpeechRecognition>=3.10.0",
    "pygame>=2.5.0",
]

# torch CPU wheels need a special index URL
TORCH_INDEX_URL = "https://download.pytorch.org/whl/cpu"

OLLAMA_WINDOWS_URL = "https://ollama.com/download/OllamaSetup.exe"
DEFAULT_MODEL      = "mistral"

# ─── Setup Engine ──────────────────────────────────────────────────────────────

class SetupEngine:
    """
    Runs the full installation sequence.

    progress_cb(step: str, percent: int, detail: str)
      Called whenever something happens. The GUI subscribes to this.

    log_cb(line: str)
      Called for every log line. GUI appends to its log box.
    """

    def __init__(
        self,
        stasis_root: Path,
        progress_cb: Callable = None,
        log_cb: Callable = None,
        include_voice: bool = True,
    ):
        self.root         = Path(stasis_root)
        self.venv         = self.root / "venv"
        self.venv_python  = self.venv / "Scripts" / "python.exe"
        self.venv_pip     = self.venv / "Scripts" / "pip.exe"
        self.include_voice = include_voice

        self._progress = progress_cb or (lambda *a: None)
        self._log      = log_cb      or (lambda x: print(x))

        self.errors: list[str] = []

    def run(self) -> bool:
        """
        Execute all install steps in order.
        Returns True on full success, False if any step failed.
        """
        steps = [
            (self._check_python,           "Verifying Python",          5),
            (self._ensure_venv,            "Setting up environment",    12),
            (self._upgrade_pip,            "Upgrading pip",             18),
            (self._install_core,           "Installing core packages",  30),
            (self._install_vision,         "Installing vision packages", 45),
            (self._install_voice,          "Installing voice packages",  68),
            (self._install_ollama,         "Installing Ollama",         78),
            (self._pull_model,             "Downloading AI model",      90),
            (self._create_directories,     "Creating data folders",     93),
            (self._write_default_config,   "Writing configuration",     95),
            (self._create_shortcut,        "Creating desktop shortcut", 97),
            (self._write_lock,             "Finalizing",               100),
        ]

        for fn, label, pct in steps:
            self._progress(label, pct, "")
            self._log(f"\n── {label} ──")
            try:
                ok = fn()
                if not ok:
                    self.errors.append(label)
                    self._log(f"  ✗ {label} failed — see details above")
                    # Non-fatal steps: continue. Fatal steps return False immediately.
                    if label in ("Verifying Python", "Setting up environment", "Upgrading pip"):
                        return False
                else:
                    self._log(f"  ✓ {label} complete")
            except Exception as e:
                self._log(f"  ✗ Exception in {label}: {e}")
                self.errors.append(f"{label}: {e}")

        return len(self.errors) == 0

    # ─── Steps ─────────────────────────────────────────────────────────────────

    def _check_python(self) -> bool:
        version = sys.version_info
        self._log(f"  Python {version.major}.{version.minor}.{version.micro}")
        if version.major < 3 or (version.major == 3 and version.minor < 10):
            self._log("  ✗ Python 3.10+ required.")
            return False
        return True

    def _ensure_venv(self) -> bool:
        if self.venv_python.exists():
            self._log("  Virtual environment already exists.")
            return True
        self._log("  Creating virtual environment...")
        result = subprocess.run(
            [sys.executable, "-m", "venv", str(self.venv)],
            capture_output=True, text=True
        )
        if result.returncode != 0:
            self._log(f"  venv error: {result.stderr}")
            return False
        self._log("  Virtual environment created.")
        return True

    def _upgrade_pip(self) -> bool:
        return self._pip_install(["--upgrade", "pip"], label="pip upgrade")

    def _install_core(self) -> bool:
        return self._pip_install(CORE_PACKAGES, label="core packages")

    def _install_vision(self) -> bool:
        return self._pip_install(VISION_PACKAGES, label="vision packages")

    def _install_voice(self) -> bool:
        if not self.include_voice:
            self._log("  Voice install skipped (not selected).")
            return True

        self._log("  Installing PyTorch CPU (this may take several minutes)...")
        # Torch needs a special index URL for CPU-only wheels
        ok = self._pip_install(
            ["torch==2.2.2+cpu", "torchaudio==2.2.2+cpu"],
            extra_args=["--index-url", TORCH_INDEX_URL],
            label="torch"
        )
        if not ok:
            self._log("  PyTorch install failed. Voice may not work.")
            return False

        self._log("  Installing Coqui TTS and audio packages...")
        remaining = [p for p in VOICE_PACKAGES if "torch" not in p]
        return self._pip_install(remaining, label="TTS + audio")

    def _install_ollama(self) -> bool:
        """Check if Ollama is installed. If not, download and run its installer."""
        if self._ollama_is_installed():
            self._log("  Ollama already installed.")
            self._start_ollama_server()
            return True

        self._log("  Ollama not found. Downloading installer...")
        try:
            tmp = Path(tempfile.gettempdir()) / "OllamaSetup.exe"
            self._download_with_progress(OLLAMA_WINDOWS_URL, tmp)
            self._log("  Running Ollama installer (follow any prompts)...")
            subprocess.run([str(tmp)], check=True)
            # Give it a moment to finish
            time.sleep(3)
            self._start_ollama_server()
            return True
        except Exception as e:
            self._log(f"  Ollama install error: {e}")
            self._log("  You can install Ollama manually from https://ollama.ai")
            return False

    def _pull_model(self) -> bool:
        """Pull the Mistral model. Shows progress in log."""
        if not self._ollama_is_installed():
            self._log("  Skipping model pull — Ollama not installed.")
            return False

        self._log(f"  Pulling {DEFAULT_MODEL} model (this is a ~4GB download)...")
        self._log("  This will take a while on first install. Please wait.")

        try:
            # ollama pull streams output — we capture and relay it
            proc = subprocess.Popen(
                ["ollama", "pull", DEFAULT_MODEL],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1
            )
            for line in proc.stdout:
                line = line.strip()
                if line:
                    self._log(f"    {line}")
            proc.wait()

            if proc.returncode == 0:
                self._log(f"  {DEFAULT_MODEL} ready.")
                return True
            else:
                self._log(f"  Model pull failed (exit {proc.returncode}).")
                return False
        except FileNotFoundError:
            self._log("  'ollama' command not found. Restart may be needed after install.")
            return False
        except Exception as e:
            self._log(f"  Model pull error: {e}")
            return False

    def _create_directories(self) -> bool:
        dirs = [
            "data/memory",
            "data/logs",
            "data/voices",
            "data/knowledge",
            "data/snapshots",
            "config",
            "assets",
        ]
        for d in dirs:
            (self.root / d).mkdir(parents=True, exist_ok=True)
            self._log(f"  Created: {d}")
        return True

    def _write_default_config(self) -> bool:
        config_path = self.root / "config" / "settings.json"
        if config_path.exists():
            self._log("  settings.json already exists, skipping.")
            return True

        default = {
            "user": {"name": None, "twitch_username": None, "preferred_tone": "sarcastic"},
            "ai": {"model": "mistral", "ollama_url": "http://localhost:11434"},
            "apps": {"chrome": None, "discord": None, "steam": None, "obs": None, "spotify": None, "vscode": None},
            "stream": {"default_game": "siege", "open_twitch_dashboard": True, "launch_obs_on_stream": False},
            "voice": {"enabled": False, "tts_speaker": "Ana Florence", "tts_language": "en"},
            "vision": {"api_key": None, "watch_mode_on_startup": False, "watch_interval_seconds": 8},
            "games": {"Rainbow Six Siege": "359550", "CS2": "730", "Apex Legends": "1172470"}
        }
        try:
            with open(config_path, "w") as f:
                json.dump(default, f, indent=2)
            self._log("  Default config written.")
            return True
        except Exception as e:
            self._log(f"  Config write error: {e}")
            return False

    def _create_shortcut(self) -> bool:
        """Create a desktop shortcut to LAUNCH.bat using PowerShell."""
        try:
            desktop = Path(os.environ.get("USERPROFILE", "~")) / "Desktop"
            shortcut_path = desktop / "STASIS.lnk"
            launch_bat = self.root / "LAUNCH.bat"

            ps_script = f"""
$ws = New-Object -ComObject WScript.Shell
$s = $ws.CreateShortcut('{shortcut_path}')
$s.TargetPath = '{launch_bat}'
$s.WorkingDirectory = '{self.root}'
$s.Description = 'Launch S.T.A.S.I.S.'
$s.Save()
"""
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                capture_output=True, check=True
            )
            self._log(f"  Desktop shortcut created: {shortcut_path.name}")
            return True
        except Exception as e:
            self._log(f"  Shortcut creation failed (non-fatal): {e}")
            return True  # Non-fatal — shortcut is a convenience, not required

    def _write_lock(self) -> bool:
        """Write install.lock so we know install completed successfully."""
        lock = self.root / "install.lock"
        try:
            import datetime
            with open(lock, "w") as f:
                json.dump({
                    "installed_at": datetime.datetime.now().isoformat(),
                    "python": sys.version,
                    "voice_included": self.include_voice,
                    "model": DEFAULT_MODEL,
                }, f, indent=2)
            return True
        except Exception as e:
            self._log(f"  Lock write error: {e}")
            return False

    # ─── Helpers ───────────────────────────────────────────────────────────────

    def _pip_install(self, packages: list, extra_args: list = None, label: str = "") -> bool:
        cmd = [str(self.venv_pip), "install", "--quiet"] + (extra_args or []) + packages
        self._log(f"  Running: pip install {' '.join(packages[:3])}{'...' if len(packages) > 3 else ''}")
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            if result.returncode != 0:
                self._log(f"  pip error:\n{result.stderr[-800:]}")
                return False
            return True
        except subprocess.TimeoutExpired:
            self._log("  pip timed out (600s). Check internet connection.")
            return False
        except Exception as e:
            self._log(f"  pip exception: {e}")
            return False

    def _ollama_is_installed(self) -> bool:
        return shutil.which("ollama") is not None

    def _start_ollama_server(self):
        """Start Ollama server in background if not already running."""
        try:
            import requests
            requests.get("http://localhost:11434", timeout=2)
            self._log("  Ollama server already running.")
        except Exception:
            self._log("  Starting Ollama server...")
            subprocess.Popen(
                ["ollama", "serve"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW if platform.system() == "Windows" else 0
            )
            time.sleep(2)

    def _download_with_progress(self, url: str, dest: Path):
        """Download a file with progress logging."""
        def reporthook(count, block_size, total_size):
            if total_size > 0:
                pct = int(count * block_size * 100 / total_size)
                self._log(f"\r  Downloading... {min(pct, 100)}%")

        urllib.request.urlretrieve(url, str(dest), reporthook)
        self._log("")  # newline after progress
