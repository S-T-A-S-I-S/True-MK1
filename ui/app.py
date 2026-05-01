"""
S.T.A.S.I.S. UI — Desktop Application
---------------------------------------
Built with ttkbootstrap for styled Tkinter widgets.
Dark theme, blue accents, JARVIS-inspired layout.

Features:
  - Chat window with role-differentiated messages
  - Voice toggle button
  - Status bar (model, memory, voice state)
  - Settings panel (via popup)
  - Non-blocking AI calls (won't freeze the UI)
"""

import tkinter as tk
import threading
from tkinter import scrolledtext, messagebox
from datetime import datetime

try:
    import ttkbootstrap as ttk
    from ttkbootstrap.constants import *
    BOOTSTRAP_AVAILABLE = True
except ImportError:
    import tkinter.ttk as ttk
    BOOTSTRAP_AVAILABLE = False
    print("[UI] ttkbootstrap not found, using default Tk theme.")

from core.memory_manager import MemoryManager
from core.ai_engine import AIEngine
from voice.voice_manager import VoiceManager


# ─── Color Palette (STASIS brand) ─────────────────────────────────────────────
COLORS = {
    "bg_dark":      "#0a0d14",   # Near-black background
    "bg_panel":     "#0f1520",   # Slightly lighter panel
    "bg_input":     "#141d2b",   # Input box background
    "accent_blue":  "#00aaff",   # Primary blue
    "accent_dim":   "#005580",   # Dimmed blue for borders
    "text_main":    "#c8d6e8",   # Main text
    "text_dim":     "#4a6080",   # Dimmed/secondary text
    "text_user":    "#7dd4fc",   # User message color
    "text_stasis":  "#00aaff",   # STASIS message color
    "text_system":  "#ff6b35",   # System/warning messages
    "success":      "#22c55e",
    "error":        "#ef4444",
}

FONT_MONO   = ("Courier New", 10)
FONT_CHAT   = ("Consolas", 11)
FONT_LABEL  = ("Segoe UI", 9)
FONT_HEADER = ("Segoe UI", 12, "bold")


class STASISApp:
    """
    Main application window.

    The UI is intentionally separated from the logic layers —
    it only knows about memory, engine, and voice through their APIs.
    """

    def __init__(self, memory: MemoryManager, engine: AIEngine, voice: VoiceManager):
        self.memory = memory
        self.engine = engine
        self.voice  = voice
        self.voice_enabled = False
        self._is_thinking  = False

        # ─── Root Window ────────────────────────────────────────────────────────
        if BOOTSTRAP_AVAILABLE:
            self.root = ttk.Window(themename="darkly")
        else:
            self.root = tk.Tk()

        self.root.title("S.T.A.S.I.S.")
        self.root.geometry("900x680")
        self.root.minsize(700, 500)
        self.root.configure(bg=COLORS["bg_dark"])

        # Override bootstrap colors with STASIS brand
        self.root.option_add("*Background", COLORS["bg_dark"])
        self.root.option_add("*Foreground", COLORS["text_main"])

        self._build_ui()
        self._load_recent_history()
        self._update_status()

    def run(self):
        """Start the Tkinter event loop."""
        self.root.mainloop()

    # ─── UI Construction ───────────────────────────────────────────────────────

    def _build_ui(self):
        """Assemble all UI panels."""
        self._build_header()
        self._build_chat_area()
        self._build_input_area()
        self._build_status_bar()

        # Keyboard shortcuts
        self.root.bind("<Return>",      lambda e: self._send_message())
        self.root.bind("<Shift-Return>", lambda e: self._insert_newline())
        self.root.bind("<Control-l>",   lambda e: self._clear_chat_display())

    def _build_header(self):
        """Top bar: STASIS logo + controls."""
        header = tk.Frame(self.root, bg=COLORS["bg_panel"], height=48)
        header.pack(fill="x", side="top")
        header.pack_propagate(False)

        # Left: Logo/title
        logo_frame = tk.Frame(header, bg=COLORS["bg_panel"])
        logo_frame.pack(side="left", padx=16, pady=8)

        tk.Label(
            logo_frame,
            text="S.T.A.S.I.S.",
            font=("Consolas", 15, "bold"),
            fg=COLORS["accent_blue"],
            bg=COLORS["bg_panel"]
        ).pack(side="left")

        tk.Label(
            logo_frame,
            text="  //  AI ASSISTANT",
            font=FONT_MONO,
            fg=COLORS["text_dim"],
            bg=COLORS["bg_panel"]
        ).pack(side="left")

        # Right: Buttons
        btn_frame = tk.Frame(header, bg=COLORS["bg_panel"])
        btn_frame.pack(side="right", padx=16, pady=8)

        self._make_btn(btn_frame, "⚙ Settings", self._open_settings).pack(side="right", padx=4)
        self._make_btn(btn_frame, "🧠 Memory",  self._open_memory_viewer).pack(side="right", padx=4)
        self._make_btn(btn_frame, "✕ Clear",    self._clear_chat_display).pack(side="right", padx=4)

        # Separator line
        tk.Frame(self.root, bg=COLORS["accent_dim"], height=1).pack(fill="x")

    def _build_chat_area(self):
        """Main scrollable chat window."""
        chat_frame = tk.Frame(self.root, bg=COLORS["bg_dark"])
        chat_frame.pack(fill="both", expand=True, padx=8, pady=(8, 0))

        self.chat_display = scrolledtext.ScrolledText(
            chat_frame,
            wrap=tk.WORD,
            font=FONT_CHAT,
            bg=COLORS["bg_dark"],
            fg=COLORS["text_main"],
            insertbackground=COLORS["accent_blue"],
            relief="flat",
            borderwidth=0,
            padx=12,
            pady=8,
            state="disabled"   # Read-only
        )
        self.chat_display.pack(fill="both", expand=True)

        # Define text tags for role-colored messages
        self.chat_display.tag_config("user_label",   foreground=COLORS["text_user"],   font=("Consolas", 10, "bold"))
        self.chat_display.tag_config("user_msg",     foreground=COLORS["text_user"])
        self.chat_display.tag_config("stasis_label", foreground=COLORS["accent_blue"], font=("Consolas", 10, "bold"))
        self.chat_display.tag_config("stasis_msg",   foreground=COLORS["text_main"])
        self.chat_display.tag_config("system_msg",   foreground=COLORS["text_system"], font=FONT_MONO)
        self.chat_display.tag_config("thinking",     foreground=COLORS["text_dim"],    font=FONT_MONO)
        self.chat_display.tag_config("timestamp",    foreground=COLORS["text_dim"],    font=("Consolas", 8))

    def _build_input_area(self):
        """Bottom input bar: text entry + send + voice button."""
        input_outer = tk.Frame(self.root, bg=COLORS["bg_panel"])
        input_outer.pack(fill="x", side="bottom", padx=8, pady=8)

        # Border effect
        border = tk.Frame(input_outer, bg=COLORS["accent_dim"], padx=1, pady=1)
        border.pack(fill="x")

        inner = tk.Frame(border, bg=COLORS["bg_input"])
        inner.pack(fill="x")

        # Text input
        self.input_box = tk.Text(
            inner,
            height=3,
            font=FONT_CHAT,
            bg=COLORS["bg_input"],
            fg=COLORS["text_main"],
            insertbackground=COLORS["accent_blue"],
            relief="flat",
            padx=12,
            pady=8,
            wrap=tk.WORD
        )
        self.input_box.pack(fill="x", side="left", expand=True)

        # Button column
        btn_col = tk.Frame(inner, bg=COLORS["bg_input"], padx=6)
        btn_col.pack(side="right", pady=4)

        # Send button
        self.send_btn = tk.Button(
            btn_col,
            text="SEND",
            command=self._send_message,
            font=("Consolas", 9, "bold"),
            bg=COLORS["accent_blue"],
            fg="#000000",
            relief="flat",
            padx=16,
            pady=6,
            cursor="hand2",
            activebackground=COLORS["accent_dim"],
            activeforeground=COLORS["text_main"]
        )
        self.send_btn.pack(fill="x", pady=(0, 4))

        # Voice button
        self.voice_btn = tk.Button(
            btn_col,
            text="🎤 VOICE",
            command=self._toggle_voice_listen,
            font=("Consolas", 9),
            bg=COLORS["bg_panel"],
            fg=COLORS["text_dim"],
            relief="flat",
            padx=8,
            pady=4,
            cursor="hand2"
        )
        self.voice_btn.pack(fill="x")

        # Hint text below input
        hint = tk.Label(
            input_outer,
            text="Enter to send  ·  Shift+Enter for newline  ·  Ctrl+L to clear",
            font=("Segoe UI", 8),
            fg=COLORS["text_dim"],
            bg=COLORS["bg_panel"]
        )
        hint.pack(pady=(2, 0))

    def _build_status_bar(self):
        """Bottom-most status bar."""
        self.status_bar = tk.Frame(self.root, bg="#060810", height=22)
        self.status_bar.pack(fill="x", side="bottom")
        self.status_bar.pack_propagate(False)

        self.status_model = tk.Label(
            self.status_bar,
            text="MODEL: —",
            font=FONT_MONO,
            fg=COLORS["text_dim"],
            bg="#060810"
        )
        self.status_model.pack(side="left", padx=12)

        self.status_memory = tk.Label(
            self.status_bar,
            text="MEMORY: —",
            font=FONT_MONO,
            fg=COLORS["text_dim"],
            bg="#060810"
        )
        self.status_memory.pack(side="left", padx=12)

        self.status_voice = tk.Label(
            self.status_bar,
            text="VOICE: —",
            font=FONT_MONO,
            fg=COLORS["text_dim"],
            bg="#060810"
        )
        self.status_voice.pack(side="left", padx=12)

        self.status_ai = tk.Label(
            self.status_bar,
            text="READY",
            font=FONT_MONO,
            fg=COLORS["success"],
            bg="#060810"
        )
        self.status_ai.pack(side="right", padx=12)

    # ─── Core Actions ──────────────────────────────────────────────────────────

    def _send_message(self):
        """Handle send button or Enter key."""
        if self._is_thinking:
            return  # Don't allow multiple concurrent requests

        user_text = self.input_box.get("1.0", tk.END).strip()
        if not user_text:
            return

        self.input_box.delete("1.0", tk.END)
        self._append_message("user", user_text)
        self._set_thinking(True)

        # Run AI call in background thread so UI doesn't freeze
        thread = threading.Thread(
            target=self._run_ai_response,
            args=(user_text,),
            daemon=True
        )
        thread.start()

    def _run_ai_response(self, user_text: str):
        """Called from background thread. Gets AI response, then updates UI."""
        try:
            response = self.engine.chat(user_text)
        except Exception as e:
            response = f"[STASIS] System error: {str(e)}"

        # UI updates must happen on the main thread
        self.root.after(0, self._receive_response, response)

    def _receive_response(self, response: str):
        """Called on main thread after AI responds."""
        self._remove_thinking_indicator()
        self._append_message("assistant", response)
        self._set_thinking(False)
        self._update_status()

        # Optionally speak the response
        if self.voice_enabled:
            threading.Thread(
                target=self.voice.speak,
                args=(response,),
                daemon=True
            ).start()

    def _toggle_voice_listen(self):
        """Push-to-talk: listen once and populate input."""
        if not self.voice.status["stt_available"]:
            self._system_message("STT not available. Install SpeechRecognition.")
            return

        self._system_message("Listening... speak now.")
        self.voice_btn.config(fg=COLORS["accent_blue"])

        def listen_thread():
            text = self.voice.listen(timeout=6)
            self.root.after(0, self._voice_result, text)

        threading.Thread(target=listen_thread, daemon=True).start()

    def _voice_result(self, text: str | None):
        self.voice_btn.config(fg=COLORS["text_dim"])
        if text:
            self.input_box.delete("1.0", tk.END)
            self.input_box.insert("1.0", text)
            self._send_message()
        else:
            self._system_message("No speech detected.")

    # ─── Display Helpers ───────────────────────────────────────────────────────

    def _append_message(self, role: str, content: str):
        """Add a message to the chat display."""
        self.chat_display.config(state="normal")

        ts = datetime.now().strftime("%H:%M")

        if role == "user":
            self.chat_display.insert("end", f"\n[{ts}] ", "timestamp")
            self.chat_display.insert("end", "YOU\n", "user_label")
            self.chat_display.insert("end", content + "\n", "user_msg")
        else:
            self.chat_display.insert("end", f"\n[{ts}] ", "timestamp")
            self.chat_display.insert("end", "S.T.A.S.I.S.\n", "stasis_label")
            self.chat_display.insert("end", content + "\n", "stasis_msg")

        self.chat_display.config(state="disabled")
        self.chat_display.see("end")

    def _system_message(self, text: str):
        """Display a system-level status message."""
        self.chat_display.config(state="normal")
        self.chat_display.insert("end", f"\n⚡ {text}\n", "system_msg")
        self.chat_display.config(state="disabled")
        self.chat_display.see("end")

    def _set_thinking(self, thinking: bool):
        """Show/hide the 'thinking' indicator and lock/unlock input."""
        self._is_thinking = thinking
        if thinking:
            self.send_btn.config(text="...", state="disabled", bg=COLORS["accent_dim"])
            self.chat_display.config(state="normal")
            self.chat_display.insert("end", "\n  ◆ Processing...\n", "thinking")
            self.chat_display.config(state="disabled")
            self.chat_display.see("end")
            self.status_ai.config(text="THINKING", fg=COLORS["accent_blue"])
        else:
            self.send_btn.config(text="SEND", state="normal", bg=COLORS["accent_blue"])
            self.status_ai.config(text="READY", fg=COLORS["success"])

    def _remove_thinking_indicator(self):
        """Remove the '◆ Processing...' line before showing the response."""
        self.chat_display.config(state="normal")
        content = self.chat_display.get("1.0", "end")
        if "◆ Processing..." in content:
            start = self.chat_display.search("  ◆ Processing...", "1.0", tk.END)
            if start:
                end = f"{start}+{len(chr(10) + '  ◆ Processing...' + chr(10))}c"
                self.chat_display.delete(start, end)
        self.chat_display.config(state="disabled")

    def _clear_chat_display(self):
        """Clear the visible chat (does not affect memory files)."""
        self.chat_display.config(state="normal")
        self.chat_display.delete("1.0", tk.END)
        self.chat_display.config(state="disabled")
        self._system_message("Display cleared. Memory retained.")

    def _load_recent_history(self):
        """Load last few messages from memory on startup."""
        messages = self.memory.get_recent_messages(count=6)
        if messages:
            self._system_message("Restoring recent session...")
            for msg in messages:
                role = "user" if msg["role"] == "user" else "assistant"
                self._append_message(role, msg["content"])

    def _update_status(self):
        """Refresh status bar labels."""
        model_str = f"MODEL: {self.engine.model}" + (" ✓" if self.engine.is_online() else " ✗ OFFLINE")
        self.status_model.config(
            text=model_str,
            fg=COLORS["success"] if self.engine.is_online() else COLORS["error"]
        )

        profile = self.memory.get_profile()
        session_count = profile.get("total_sessions", 0)
        msg_count = len(self.memory.get_recent_messages(100))
        self.status_memory.config(text=f"SESSION #{session_count}  ·  {msg_count} msgs")

        v = self.voice.status
        voice_str = "VOICE: TTS+STT" if (v["tts_available"] and v["stt_available"]) else \
                    "VOICE: TTS" if v["tts_available"] else \
                    "VOICE: STT" if v["stt_available"] else "VOICE: ✗"
        self.status_voice.config(text=voice_str)

    # ─── Popups ────────────────────────────────────────────────────────────────

    def _open_settings(self):
        """Settings dialog."""
        win = tk.Toplevel(self.root)
        win.title("Settings — S.T.A.S.I.S.")
        win.geometry("420x360")
        win.configure(bg=COLORS["bg_panel"])
        win.grab_set()

        tk.Label(win, text="SETTINGS", font=FONT_HEADER,
                 fg=COLORS["accent_blue"], bg=COLORS["bg_panel"]).pack(pady=16)

        # User name
        tk.Label(win, text="Your Name:", font=FONT_LABEL,
                 fg=COLORS["text_dim"], bg=COLORS["bg_panel"]).pack(anchor="w", padx=24)
        name_var = tk.StringVar(value=self.memory.get_profile().get("name") or "")
        name_entry = tk.Entry(win, textvariable=name_var, font=FONT_CHAT,
                              bg=COLORS["bg_input"], fg=COLORS["text_main"],
                              insertbackground=COLORS["accent_blue"], relief="flat")
        name_entry.pack(fill="x", padx=24, pady=(4, 12))

        # Model selector
        tk.Label(win, text="Ollama Model:", font=FONT_LABEL,
                 fg=COLORS["text_dim"], bg=COLORS["bg_panel"]).pack(anchor="w", padx=24)
        model_var = tk.StringVar(value=self.engine.model)
        model_entry = tk.Entry(win, textvariable=model_var, font=FONT_CHAT,
                               bg=COLORS["bg_input"], fg=COLORS["text_main"],
                               insertbackground=COLORS["accent_blue"], relief="flat")
        model_entry.pack(fill="x", padx=24, pady=(4, 12))

        # Voice toggle
        voice_var = tk.BooleanVar(value=self.voice_enabled)
        tk.Checkbutton(
            win, text="Enable voice output (TTS)", variable=voice_var,
            font=FONT_LABEL, fg=COLORS["text_main"], bg=COLORS["bg_panel"],
            selectcolor=COLORS["bg_input"], activebackground=COLORS["bg_panel"]
        ).pack(anchor="w", padx=24, pady=4)

        # Wipe memory button
        def wipe_confirm():
            if messagebox.askyesno("Confirm", "Wipe ALL memory? This cannot be undone."):
                self.memory.wipe_all_memory()
                messagebox.showinfo("Done", "Memory wiped.")

        tk.Button(
            win, text="⚠ WIPE ALL MEMORY", command=wipe_confirm,
            font=FONT_MONO, bg=COLORS["error"], fg="white", relief="flat", padx=8, pady=4
        ).pack(pady=16)

        def save():
            name = name_var.get().strip()
            if name:
                self.memory.update_profile("name", name)
            self.engine.set_model(model_var.get().strip() or DEFAULT_MODEL)
            self.voice_enabled = voice_var.get()
            self._update_status()
            win.destroy()

        self._make_btn(win, "Save", save, accent=True).pack(pady=4)

    def _open_memory_viewer(self):
        """Read-only memory inspector."""
        win = tk.Toplevel(self.root)
        win.title("Memory Viewer — S.T.A.S.I.S.")
        win.geometry("600x500")
        win.configure(bg=COLORS["bg_panel"])

        tk.Label(win, text="MEMORY INSPECTOR", font=FONT_HEADER,
                 fg=COLORS["accent_blue"], bg=COLORS["bg_panel"]).pack(pady=12)

        text = scrolledtext.ScrolledText(
            win, font=FONT_MONO,
            bg=COLORS["bg_dark"], fg=COLORS["text_main"],
            relief="flat", padx=12, pady=8
        )
        text.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        context = self.memory.build_context_block(max_messages=20)
        text.insert("1.0", context)
        text.config(state="disabled")

    # ─── Widget Factory ────────────────────────────────────────────────────────

    def _make_btn(self, parent, label: str, cmd, accent: bool = False) -> tk.Button:
        return tk.Button(
            parent,
            text=label,
            command=cmd,
            font=("Consolas", 9),
            bg=COLORS["accent_blue"] if accent else COLORS["bg_panel"],
            fg="#000000" if accent else COLORS["text_dim"],
            relief="flat",
            padx=10,
            pady=4,
            cursor="hand2",
            activebackground=COLORS["accent_dim"],
            activeforeground=COLORS["text_main"]
        )

    def _insert_newline(self):
        self.input_box.insert(tk.INSERT, "\n")


# Allow running the UI standalone for testing
if __name__ == "__main__":
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from core.memory_manager import MemoryManager
    from core.ai_engine import AIEngine
    from voice.voice_manager import VoiceManager

    m = MemoryManager()
    e = AIEngine(m)
    v = VoiceManager()
    app = STASISApp(memory=m, engine=e, voice=v)
    app.run()
