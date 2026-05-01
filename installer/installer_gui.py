"""
S.T.A.S.I.S. GUI Installer
----------------------------
Launched by INSTALL.bat after the venv is bootstrapped.
Runs the full installation sequence with a live progress display.

Design: dark, branded, STASIS aesthetic.
No ttkbootstrap dependency at this stage — uses pure tkinter
so it works even before packages are installed.
"""

import sys
import os
import threading
import tkinter as tk
from tkinter import scrolledtext
from pathlib import Path

# Add the stasis root to path so setup_engine can be imported
if len(sys.argv) > 1:
    STASIS_ROOT = Path(sys.argv[1])
else:
    STASIS_ROOT = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(STASIS_ROOT))
from installer.setup_engine import SetupEngine


# ─── Colors ────────────────────────────────────────────────────────────────────
BG        = "#070b12"
PANEL     = "#0c1220"
BORDER    = "#1a3050"
BLUE      = "#00a8ff"
BLUE_DIM  = "#005580"
TEXT      = "#c0d4e8"
TEXT_DIM  = "#3a5570"
SUCCESS   = "#22c55e"
ERROR     = "#ef4444"
WARNING   = "#f59e0b"
MONO      = ("Courier New", 10)
MONO_SM   = ("Courier New", 9)
MONO_LG   = ("Courier New", 13, "bold")


class InstallerGUI:
    def __init__(self, root: tk.Tk, stasis_root: Path):
        self.root        = root
        self.stasis_root = stasis_root
        self._complete   = False
        self._success    = False

        self.root.title("S.T.A.S.I.S. Installer")
        self.root.geometry("760x580")
        self.root.resizable(False, False)
        self.root.configure(bg=BG)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        # Center on screen
        self.root.update_idletasks()
        x = (self.root.winfo_screenwidth()  - 760) // 2
        y = (self.root.winfo_screenheight() - 580) // 2
        self.root.geometry(f"760x580+{x}+{y}")

        self._build_ui()
        self._animate_header()

        # Auto-start install after a short delay
        self.root.after(800, self._start_install)

    # ─── UI Build ──────────────────────────────────────────────────────────────

    def _build_ui(self):
        # ── Header ──
        header = tk.Frame(self.root, bg=PANEL, height=80)
        header.pack(fill="x")
        header.pack_propagate(False)

        self.title_lbl = tk.Label(
            header, text="S.T.A.S.I.S.",
            font=("Courier New", 22, "bold"),
            fg=BLUE, bg=PANEL
        )
        self.title_lbl.place(relx=0.5, y=28, anchor="center")

        tk.Label(
            header,
            text="INSTALLATION SEQUENCE",
            font=("Courier New", 9),
            fg=TEXT_DIM, bg=PANEL,
            letterSpacing=4
        ).place(relx=0.5, y=55, anchor="center")

        # Separator
        tk.Frame(self.root, bg=BORDER, height=1).pack(fill="x")

        # ── Step tracker ──
        steps_frame = tk.Frame(self.root, bg=BG, pady=12)
        steps_frame.pack(fill="x", padx=24)

        self._step_labels = {}
        self._steps = [
            "Python",
            "Environment",
            "Core Packages",
            "Vision",
            "Voice",
            "Ollama",
            "AI Model",
            "Directories",
            "Config",
            "Shortcut",
        ]

        # Two rows of 5
        for i, step in enumerate(self._steps):
            col = i % 5
            row = i // 5
            cell = tk.Frame(steps_frame, bg=BG)
            cell.grid(row=row, column=col, padx=6, pady=3, sticky="w")

            dot = tk.Label(cell, text="◆", font=("Courier New", 10),
                           fg=TEXT_DIM, bg=BG)
            dot.pack(side="left", padx=(0, 4))

            lbl = tk.Label(cell, text=step, font=MONO_SM,
                           fg=TEXT_DIM, bg=BG)
            lbl.pack(side="left")

            self._step_labels[step] = (dot, lbl)

        for c in range(5):
            steps_frame.columnconfigure(c, weight=1)

        # Separator
        tk.Frame(self.root, bg=BORDER, height=1).pack(fill="x", pady=(8, 0))

        # ── Progress bar ──
        bar_frame = tk.Frame(self.root, bg=BG, pady=10)
        bar_frame.pack(fill="x", padx=24)

        self.status_lbl = tk.Label(
            bar_frame, text="Preparing...",
            font=MONO, fg=BLUE, bg=BG, anchor="w"
        )
        self.status_lbl.pack(fill="x")

        # Custom drawn progress bar (canvas)
        self.bar_canvas = tk.Canvas(bar_frame, height=6, bg=PANEL,
                                    highlightthickness=0, bd=0)
        self.bar_canvas.pack(fill="x", pady=(4, 0))
        self._bar_fill = self.bar_canvas.create_rectangle(
            0, 0, 0, 6, fill=BLUE, width=0
        )
        self._bar_pct = 0

        self.pct_lbl = tk.Label(
            bar_frame, text="0%",
            font=MONO_SM, fg=TEXT_DIM, bg=BG, anchor="e"
        )
        self.pct_lbl.pack(fill="x")

        # ── Log box ──
        log_frame = tk.Frame(self.root, bg=PANEL, padx=1, pady=1)
        log_frame.pack(fill="both", expand=True, padx=24, pady=(4, 12))

        self.log_box = scrolledtext.ScrolledText(
            log_frame,
            font=MONO_SM,
            bg="#050810",
            fg=TEXT,
            insertbackground=BLUE,
            relief="flat",
            padx=10,
            pady=8,
            state="disabled",
            wrap="word"
        )
        self.log_box.pack(fill="both", expand=True)

        self.log_box.tag_config("success", foreground=SUCCESS)
        self.log_box.tag_config("error",   foreground=ERROR)
        self.log_box.tag_config("warn",    foreground=WARNING)
        self.log_box.tag_config("dim",     foreground=TEXT_DIM)
        self.log_box.tag_config("blue",    foreground=BLUE)

        # ── Bottom bar ──
        bottom = tk.Frame(self.root, bg=PANEL, height=44)
        bottom.pack(fill="x", side="bottom")
        bottom.pack_propagate(False)

        self.action_btn = tk.Button(
            bottom,
            text="INSTALLING...",
            state="disabled",
            font=("Courier New", 10, "bold"),
            bg=BLUE_DIM, fg="#000",
            relief="flat", padx=20, pady=6,
            cursor="hand2"
        )
        self.action_btn.pack(side="right", padx=16, pady=8)

        self.bottom_status = tk.Label(
            bottom, text="Do not close this window during installation.",
            font=MONO_SM, fg=TEXT_DIM, bg=PANEL
        )
        self.bottom_status.pack(side="left", padx=16, pady=8)

    # ─── Animation ─────────────────────────────────────────────────────────────

    def _animate_header(self):
        """Pulse the title color slightly on startup."""
        colors = [BLUE, "#00ccff", BLUE, "#0088cc", BLUE]
        def cycle(i=0):
            if i < len(colors):
                self.title_lbl.config(fg=colors[i])
                self.root.after(120, cycle, i + 1)
        cycle()

    def _update_progress_bar(self, pct: int):
        """Animate the progress bar fill."""
        target = pct
        current = self._bar_pct

        def step():
            nonlocal current
            if current < target:
                current = min(current + 1, target)
                self._bar_pct = current
                width = self.bar_canvas.winfo_width()
                fill_w = int(width * current / 100)
                self.bar_canvas.coords(self._bar_fill, 0, 0, fill_w, 6)
                self.pct_lbl.config(text=f"{current}%")
                self.root.after(12, step)

        self.root.after(0, step)

    # ─── Install Control ───────────────────────────────────────────────────────

    def _start_install(self):
        self._log_line("S.T.A.S.I.S. Installation Sequence Started", "blue")
        self._log_line(f"Root directory: {self.stasis_root}", "dim")
        self._log_line("")

        engine = SetupEngine(
            stasis_root=self.stasis_root,
            progress_cb=self._on_progress,
            log_cb=self._on_log,
            include_voice=True,
        )

        thread = threading.Thread(target=self._run_install, args=(engine,), daemon=True)
        thread.start()

    def _run_install(self, engine: SetupEngine):
        success = engine.run()
        self.root.after(0, self._on_complete, success, engine.errors)

    def _on_progress(self, step: str, percent: int, detail: str):
        """Called from install thread — schedule UI updates on main thread."""
        self.root.after(0, self._apply_progress, step, percent)

    def _apply_progress(self, step: str, percent: int):
        self.status_lbl.config(text=step)
        self._update_progress_bar(percent)

        # Mark step as active/done in the step tracker
        step_map = {
            "Verifying Python":          "Python",
            "Setting up environment":    "Environment",
            "Upgrading pip":             "Core Packages",
            "Installing core packages":  "Core Packages",
            "Installing vision packages":"Vision",
            "Installing voice packages": "Voice",
            "Installing Ollama":         "Ollama",
            "Downloading AI model":      "AI Model",
            "Creating data folders":     "Directories",
            "Writing configuration":     "Config",
            "Creating desktop shortcut": "Shortcut",
        }
        step_key = step_map.get(step)
        if step_key and step_key in self._step_labels:
            dot, lbl = self._step_labels[step_key]
            dot.config(fg=BLUE)
            lbl.config(fg=BLUE)

    def _on_log(self, line: str):
        self.root.after(0, self._log_line, line)

    def _on_complete(self, success: bool, errors: list):
        self._complete = True
        self._success  = success

        if success:
            self._log_line("")
            self._log_line("══════════════════════════════════════", "blue")
            self._log_line("  INSTALLATION COMPLETE", "success")
            self._log_line("  Close this window and double-click LAUNCH.bat", "success")
            self._log_line("  or use the STASIS shortcut on your Desktop.", "success")
            self._log_line("══════════════════════════════════════", "blue")
            self.status_lbl.config(text="Installation complete.", fg=SUCCESS)
            self.action_btn.config(
                text="LAUNCH S.T.A.S.I.S.",
                state="normal",
                bg=SUCCESS,
                command=self._launch_and_close
            )
            self.bottom_status.config(text="Ready. Click launch or close this window.")

            # Mark all steps green
            for dot, lbl in self._step_labels.values():
                dot.config(fg=SUCCESS)
                lbl.config(fg=SUCCESS)

        else:
            self._log_line("")
            self._log_line("══════════════════════════════════════", "error")
            self._log_line("  INSTALLATION INCOMPLETE", "error")
            for err in errors:
                self._log_line(f"  ✗ {err}", "error")
            self._log_line("  Check the log above for details.", "warn")
            self._log_line("══════════════════════════════════════", "error")
            self.status_lbl.config(text="Installation incomplete — check log.", fg=ERROR)
            self.action_btn.config(
                text="RETRY",
                state="normal",
                bg=WARNING,
                command=lambda: self._restart_installer()
            )
            self.bottom_status.config(text="Some steps failed. See log for details.")

    def _launch_and_close(self):
        """Launch STASIS and close the installer."""
        launcher = self.stasis_root / "LAUNCH.bat"
        if launcher.exists():
            os.startfile(str(launcher))
        self.root.destroy()

    def _restart_installer(self):
        """Re-run the install from scratch."""
        self._log_line("")
        self._log_line("── Retrying installation ──", "blue")
        self.action_btn.config(state="disabled", text="INSTALLING...", bg=BLUE_DIM)
        self._start_install()

    # ─── Log helpers ───────────────────────────────────────────────────────────

    def _log_line(self, text: str, tag: str = None):
        self.log_box.config(state="normal")
        if tag:
            self.log_box.insert("end", text + "\n", tag)
        else:
            self.log_box.insert("end", text + "\n")
        self.log_box.config(state="disabled")
        self.log_box.see("end")

    def _on_close(self):
        if self._complete or tk.messagebox.askyesno(
            "Cancel Install?",
            "Installation is still running. Are you sure you want to quit?"
        ):
            self.root.destroy()


# ─── Entry point ───────────────────────────────────────────────────────────────

def main():
    stasis_root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent

    root = tk.Tk()
    app = InstallerGUI(root, stasis_root)
    root.mainloop()


if __name__ == "__main__":
    from tkinter import messagebox
    main()
