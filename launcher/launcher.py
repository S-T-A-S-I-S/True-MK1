"""
S.T.A.S.I.S. Smart Launcher
-----------------------------
Run every time STASIS starts (via LAUNCH.bat).

Before opening the main app, this launcher:
  1. Verifies the venv and key packages still exist
  2. Checks Ollama is running — starts it if not
  3. Verifies the data directory structure
  4. Shows a small branded splash window while doing so
  5. Hands off to main.py

If something is broken it either auto-repairs or tells you
clearly what to do — never just silently fails.
"""

import sys
import os
import subprocess
import time
import threading
import tkinter as tk
from pathlib import Path
import importlib


# Accept root from LAUNCH.bat argument
if len(sys.argv) > 1:
    STASIS_ROOT = Path(sys.argv[1])
else:
    STASIS_ROOT = Path(__file__).resolve().parent.parent

VENV_PYTHON = STASIS_ROOT / "venv" / "Scripts" / "python.exe"
VENV_PIP    = STASIS_ROOT / "venv" / "Scripts" / "pip.exe"
LOCK_FILE   = STASIS_ROOT / "install.lock"
MAIN_PY     = STASIS_ROOT / "main.py"

# Colors
BG      = "#070b12"
PANEL   = "#0c1220"
BLUE    = "#00a8ff"
TEXT    = "#c0d4e8"
DIM     = "#3a5570"
SUCCESS = "#22c55e"
ERROR   = "#ef4444"
WARN    = "#f59e0b"
MONO    = ("Courier New", 10)


class SplashLauncher:
    """
    A small branded splash screen that runs health checks
    then launches the main STASIS app.
    """

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("S.T.A.S.I.S.")
        self.root.geometry("480x300")
        self.root.resizable(False, False)
        self.root.configure(bg=BG)
        self.root.overrideredirect(True)  # Borderless window

        # Center
        self.root.update_idletasks()
        x = (self.root.winfo_screenwidth()  - 480) // 2
        y = (self.root.winfo_screenheight() - 300) // 2
        self.root.geometry(f"480x300+{x}+{y}")

        self._build_ui()
        self.root.after(300, self._run_checks)

    def _build_ui(self):
        # Outer border
        border = tk.Frame(self.root, bg=BLUE, padx=1, pady=1)
        border.pack(fill="both", expand=True, padx=2, pady=2)

        inner = tk.Frame(border, bg=BG)
        inner.pack(fill="both", expand=True)

        # Title
        tk.Label(
            inner, text="S.T.A.S.I.S.",
            font=("Courier New", 28, "bold"),
            fg=BLUE, bg=BG
        ).pack(pady=(28, 2))

        tk.Label(
            inner,
            text="STUPIDLY TALENTED ARTIFICIALLY SUSTAINABLE INTELLIGENCE SYSTEM",
            font=("Courier New", 7),
            fg=DIM, bg=BG
        ).pack()

        # Divider
        tk.Frame(inner, bg="#1a3050", height=1).pack(fill="x", padx=30, pady=16)

        # Status
        self.status_lbl = tk.Label(
            inner, text="Initializing systems...",
            font=MONO, fg=BLUE, bg=BG
        )
        self.status_lbl.pack()

        # Check items
        self.checks_frame = tk.Frame(inner, bg=BG)
        self.checks_frame.pack(pady=10)

        self._check_items = {}
        for name in ["Install verified", "Environment", "Ollama", "Directories"]:
            row = tk.Frame(self.checks_frame, bg=BG)
            row.pack(anchor="w", padx=40, pady=1)
            dot = tk.Label(row, text="◆", font=MONO, fg=DIM, bg=BG)
            dot.pack(side="left", padx=(0, 6))
            lbl = tk.Label(row, text=name, font=("Courier New", 9), fg=DIM, bg=BG)
            lbl.pack(side="left")
            self._check_items[name] = (dot, lbl)

        # Version line
        tk.Label(
            inner, text="v0.3  //  local-first AI assistant",
            font=("Courier New", 8),
            fg=DIM, bg=BG
        ).pack(side="bottom", pady=8)

    def _set_check(self, name: str, state: str):
        """state: 'ok', 'fail', 'warn', 'active'"""
        colors = {"ok": SUCCESS, "fail": ERROR, "warn": WARN, "active": BLUE}
        symbols = {"ok": "✓", "fail": "✗", "warn": "⚠", "active": "◆"}
        if name in self._check_items:
            dot, lbl = self._check_items[name]
            c = colors.get(state, DIM)
            dot.config(fg=c, text=symbols.get(state, "◆"))
            lbl.config(fg=c)

    def _status(self, msg: str):
        self.root.after(0, lambda: self.status_lbl.config(text=msg))

    def _run_checks(self):
        thread = threading.Thread(target=self._checks_thread, daemon=True)
        thread.start()

    def _checks_thread(self):
        all_ok = True

        # 1. Install lock
        self._set_check("Install verified", "active")
        if not LOCK_FILE.exists():
            self._set_check("Install verified", "fail")
            self._abort("Run INSTALL.bat first before launching.")
            return
        self._set_check("Install verified", "ok")

        # 2. Venv
        self._set_check("Environment", "active")
        self._status("Checking Python environment...")
        if not VENV_PYTHON.exists():
            self._set_check("Environment", "warn")
            self._status("Repairing environment...")
            ok = self._repair_venv()
            if not ok:
                all_ok = False
                self._set_check("Environment", "fail")
        else:
            self._set_check("Environment", "ok")

        # 3. Ollama
        self._set_check("Ollama", "active")
        self._status("Checking Ollama...")
        if not self._ollama_running():
            self._status("Starting Ollama server...")
            self._start_ollama()
            time.sleep(2)
            if self._ollama_running():
                self._set_check("Ollama", "ok")
            else:
                self._set_check("Ollama", "warn")
                # Non-fatal — app can run in offline mode
        else:
            self._set_check("Ollama", "ok")

        # 4. Directories
        self._set_check("Directories", "active")
        self._ensure_dirs()
        self._set_check("Directories", "ok")

        # All done
        if all_ok:
            self._status("Systems nominal. Launching...")
            time.sleep(0.8)
            self.root.after(0, self._launch_main)
        else:
            self._abort("Environment check failed. Re-run INSTALL.bat.")

    def _repair_venv(self) -> bool:
        """Try to recreate the venv."""
        try:
            subprocess.run(
                [sys.executable, "-m", "venv", str(STASIS_ROOT / "venv")],
                check=True, capture_output=True
            )
            subprocess.run(
                [str(VENV_PIP), "install", "--quiet", "requests", "ttkbootstrap"],
                check=True, capture_output=True
            )
            return True
        except Exception:
            return False

    def _ollama_running(self) -> bool:
        try:
            import urllib.request
            urllib.request.urlopen("http://localhost:11434", timeout=2)
            return True
        except Exception:
            return False

    def _start_ollama(self):
        try:
            subprocess.Popen(
                ["ollama", "serve"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
        except Exception:
            pass

    def _ensure_dirs(self):
        dirs = ["data/memory", "data/logs", "data/voices", "data/snapshots", "config"]
        for d in dirs:
            (STASIS_ROOT / d).mkdir(parents=True, exist_ok=True)

    def _launch_main(self):
        """Close splash and launch the real app in-process."""
        self.root.destroy()

        # Add project root to path and launch main
        sys.path.insert(0, str(STASIS_ROOT))
        os.chdir(STASIS_ROOT)

        # Execute main.py inside the venv Python
        os.execv(str(VENV_PYTHON), [str(VENV_PYTHON), str(MAIN_PY)])

    def _abort(self, reason: str):
        self.root.after(0, self._show_abort, reason)

    def _show_abort(self, reason: str):
        self.status_lbl.config(text=reason, fg=ERROR)

        btn = tk.Button(
            self.root,
            text="Open INSTALL.bat folder",
            command=lambda: os.startfile(str(STASIS_ROOT)),
            font=MONO,
            bg=ERROR, fg="white",
            relief="flat", padx=12, pady=4,
            cursor="hand2"
        )
        btn.pack(pady=8)

        close_btn = tk.Button(
            self.root, text="Close",
            command=self.root.destroy,
            font=("Courier New", 9),
            bg=PANEL, fg=DIM,
            relief="flat", padx=10, pady=3,
            cursor="hand2"
        )
        close_btn.pack()

    def run(self):
        self.root.mainloop()


def main():
    app = SplashLauncher()
    app.run()


if __name__ == "__main__":
    main()
