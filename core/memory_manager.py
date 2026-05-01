"""
S.T.A.S.I.S. Memory Manager
----------------------------
Handles all memory operations independently from the AI model.
The model doesn't need to "remember" anything — STASIS does.

Three tiers:
  1. Short-term  → current session buffer (in-memory, fast)
  2. Long-term   → persistent JSON store (summarized important facts)
  3. User profile → evolving preferences and identity data
"""

import json
import os
import datetime
from pathlib import Path
from typing import Optional


# ─────────────────────────────────────────────
# Paths (relative to this file's project root)
# ─────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
MEMORY_DIR = DATA_DIR / "memory"
LOGS_DIR = DATA_DIR / "logs"

SHORT_TERM_FILE = MEMORY_DIR / "short_term_memory.json"
LONG_TERM_FILE  = MEMORY_DIR / "long_term_memory.json"
PROFILE_FILE    = MEMORY_DIR / "user_profile.json"


# ─────────────────────────────────────────────
# Defaults
# ─────────────────────────────────────────────
DEFAULT_PROFILE = {
    "name": None,
    "preferred_tone": "sarcastic",
    "topics_of_interest": [],
    "last_active": None,
    "total_sessions": 0,
    "custom_notes": []
}

DEFAULT_LONG_TERM = {
    "facts": [],          # List of {"text": str, "added": timestamp, "tags": []}
    "summaries": [],      # List of {"text": str, "date": timestamp}
    "important_events": []
}

DEFAULT_SHORT_TERM = {
    "session_start": None,
    "messages": []        # List of {"role": "user"|"assistant", "content": str, "timestamp": ts}
}

# Max messages kept in short-term before summarization is triggered
SHORT_TERM_LIMIT = 20


class MemoryManager:
    """
    Central memory controller for S.T.A.S.I.S.
    Import this class anywhere you need to read or write memory.

    Usage:
        memory = MemoryManager()
        memory.add_message("user", "Hello STASIS")
        context = memory.build_context_block()
    """

    def __init__(self):
        self._ensure_dirs()
        self.short_term = self._load(SHORT_TERM_FILE, DEFAULT_SHORT_TERM)
        self.long_term  = self._load(LONG_TERM_FILE,  DEFAULT_LONG_TERM)
        self.profile    = self._load(PROFILE_FILE,    DEFAULT_PROFILE)

        # Start session timer if not already running
        if not self.short_term.get("session_start"):
            self.short_term["session_start"] = self._now()
            self._save(SHORT_TERM_FILE, self.short_term)

        # Increment session counter in profile
        self.profile["total_sessions"] = self.profile.get("total_sessions", 0) + 1
        self.profile["last_active"] = self._now()
        self._save(PROFILE_FILE, self.profile)

    # ─── Public API ────────────────────────────────────────────────────────────

    def add_message(self, role: str, content: str):
        """
        Log a message to short-term memory.
        role: "user" or "assistant"
        """
        entry = {
            "role": role,
            "content": content,
            "timestamp": self._now()
        }
        self.short_term["messages"].append(entry)

        # Also write to daily log file
        self._append_to_daily_log(entry)

        # Trim if over limit (keep the most recent messages)
        if len(self.short_term["messages"]) > SHORT_TERM_LIMIT:
            self._trim_short_term()

        self._save(SHORT_TERM_FILE, self.short_term)

    def add_long_term_fact(self, text: str, tags: list = None):
        """
        Store a permanent fact about the user or world.
        Example: memory.add_long_term_fact("User prefers dark mode", tags=["preferences"])
        """
        fact = {
            "text": text,
            "added": self._now(),
            "tags": tags or []
        }
        self.long_term["facts"].append(fact)
        self._save(LONG_TERM_FILE, self.long_term)

    def update_profile(self, key: str, value):
        """
        Update a field in the user profile.
        Example: memory.update_profile("name", "Alex")
        """
        self.profile[key] = value
        self._save(PROFILE_FILE, self.profile)

    def build_context_block(self, max_messages: int = 10) -> str:
        """
        Build a plain-text context string to inject before every AI prompt.
        This replaces model memory with STASIS-controlled memory.

        Returns a string like:
            [STASIS MEMORY CONTEXT]
            User: Alex | Sessions: 12 | Tone: sarcastic
            Known facts: prefers dark mode, works in esports
            Recent conversation: ...
        """
        lines = ["[STASIS MEMORY CONTEXT]"]

        # Profile summary
        name = self.profile.get("name") or "Unknown"
        sessions = self.profile.get("total_sessions", 0)
        tone = self.profile.get("preferred_tone", "default")
        lines.append(f"User: {name} | Sessions: {sessions} | Tone: {tone}")

        # Long-term facts (most recent 5)
        facts = self.long_term.get("facts", [])
        if facts:
            fact_texts = [f["text"] for f in facts[-5:]]
            lines.append("Known facts: " + "; ".join(fact_texts))

        # Recent conversation (last N messages)
        messages = self.short_term.get("messages", [])
        recent = messages[-max_messages:] if len(messages) > max_messages else messages
        if recent:
            lines.append("Recent conversation:")
            for msg in recent:
                role_label = "User" if msg["role"] == "user" else "STASIS"
                lines.append(f"  {role_label}: {msg['content']}")

        return "\n".join(lines)

    def get_recent_messages(self, count: int = 10) -> list:
        """Return last N messages as a list of dicts."""
        messages = self.short_term.get("messages", [])
        return messages[-count:]

    def get_profile(self) -> dict:
        return self.profile.copy()

    def get_long_term_facts(self, tag: Optional[str] = None) -> list:
        facts = self.long_term.get("facts", [])
        if tag:
            facts = [f for f in facts if tag in f.get("tags", [])]
        return facts

    def clear_short_term(self):
        """Reset the current session. Does NOT touch long-term or profile."""
        self.short_term = {
            "session_start": self._now(),
            "messages": []
        }
        self._save(SHORT_TERM_FILE, self.short_term)

    def wipe_all_memory(self):
        """Nuclear option. Resets everything. Use with a confirmation dialog."""
        self.short_term = {**DEFAULT_SHORT_TERM, "session_start": self._now()}
        self.long_term  = dict(DEFAULT_LONG_TERM)
        self.profile    = dict(DEFAULT_PROFILE)
        self._save(SHORT_TERM_FILE, self.short_term)
        self._save(LONG_TERM_FILE,  self.long_term)
        self._save(PROFILE_FILE,    self.profile)

    # ─── Internal Helpers ──────────────────────────────────────────────────────

    def _ensure_dirs(self):
        MEMORY_DIR.mkdir(parents=True, exist_ok=True)
        LOGS_DIR.mkdir(parents=True, exist_ok=True)

    def _load(self, path: Path, default: dict) -> dict:
        if path.exists():
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                # File is corrupt or empty — reset to default
                return dict(default)
        return dict(default)

    def _save(self, path: Path, data: dict):
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except IOError as e:
            print(f"[STASIS MEMORY] Failed to save {path.name}: {e}")

    def _now(self) -> str:
        return datetime.datetime.now().isoformat()

    def _append_to_daily_log(self, entry: dict):
        """Write every message to a dated log file for searchability."""
        date_str = datetime.date.today().isoformat()
        log_file = LOGS_DIR / f"log_{date_str}.jsonl"
        try:
            with open(log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except IOError:
            pass  # Logging failure should never crash the app

    def _trim_short_term(self):
        """
        When short-term is full, drop oldest messages.
        Future improvement: summarize dropped messages into long_term["summaries"].
        """
        messages = self.short_term["messages"]
        # Keep the most recent SHORT_TERM_LIMIT messages
        self.short_term["messages"] = messages[-SHORT_TERM_LIMIT:]
