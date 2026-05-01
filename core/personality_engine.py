"""
S.T.A.S.I.S. Personality Engine
----------------------------------
Builds and evolves STASIS's personality profile based on:
  - Topics the user talks about most
  - Conversation style (formal, casual, terse, detailed)
  - Emotional signals (frustration, enthusiasm, satisfaction)
  - Time-of-day patterns
  - How the user reacts to different STASIS response styles

The result is a living personality file that shapes how STASIS
responds — its tone, verbosity, humor level, and topic depth.

This is not a static persona. It drifts. It remembers.
It becomes specific to you.

Stored in: data/memory/personality.json
"""

import json
import re
import datetime
from pathlib import Path
from typing import Optional
from collections import Counter


PERSONALITY_FILE = Path(__file__).resolve().parent.parent / "data" / "memory" / "personality.json"

# ─── Default personality state ─────────────────────────────────────────────────
DEFAULT_PERSONALITY = {
    # Core tone axes (each 0.0 – 1.0)
    # These drift based on what the user responds well to
    "tone": {
        "sarcasm":    0.6,   # How sarcastic STASIS should be
        "verbosity":  0.4,   # Short+sharp vs detailed explanations
        "formality":  0.3,   # Casual vs professional language
        "warmth":     0.4,   # Cold/robotic vs slightly warmer
        "humor":      0.5,   # Dry wit vs straight
    },

    # Topic interest weights — grows when user keeps returning to a subject
    "interests": {},         # {"gaming": 12, "coding": 8, "streaming": 15, ...}

    # Vocabulary patterns learned from the user
    "user_style": {
        "avg_message_length": 0,
        "uses_slang":         False,
        "asks_questions":     False,
        "gives_commands":     True,
        "uses_punctuation":   False,
    },

    # Emotional reaction log — did the user seem happy/frustrated after responses?
    "reaction_log": [],      # List of {"sentiment": str, "tone_used": dict, "ts": str}

    # Session behavior patterns
    "patterns": {
        "peak_hours":         [],   # Hours of day most active (0–23)
        "avg_session_length": 0,    # In minutes
        "total_messages":     0,
        "total_sessions":     0,
    },

    # What STASIS has learned explicitly (high-confidence facts)
    "learned_facts": [],     # ["User is a streamer", "Prefers terse responses", ...]

    # Evolution log — tracks how personality has shifted
    "drift_log": [],         # [{"date": str, "change": str, "reason": str}]

    "last_updated": None,
}

# ─── Topic keyword map ─────────────────────────────────────────────────────────
TOPIC_KEYWORDS = {
    "gaming":    ["game", "siege", "r6", "apex", "valorant", "fps", "ranked", "match", "kill", "win", "lose", "squad"],
    "streaming": ["stream", "twitch", "live", "chat", "viewers", "overlay", "obs", "broadcast", "clip"],
    "coding":    ["code", "python", "bug", "error", "function", "script", "file", "build", "debug", "api"],
    "esports":   ["tournament", "team", "competitive", "pro", "esport", "league", "season", "roster"],
    "hardware":  ["pc", "gpu", "cpu", "ram", "monitor", "fps", "lag", "crash", "driver", "setup"],
    "music":     ["music", "song", "spotify", "playlist", "beat", "track", "album"],
    "discord":   ["discord", "server", "channel", "voice", "dm", "ping", "role"],
    "ai":        ["ai", "model", "gpt", "claude", "stasis", "llm", "prompt", "memory"],
}

# ─── Sentiment signal words ────────────────────────────────────────────────────
POSITIVE_SIGNALS = ["thanks", "perfect", "nice", "good", "great", "love", "yes", "exactly", "finally", "sick", "clean", "let's go", "w"]
NEGATIVE_SIGNALS = ["no", "wrong", "bad", "stop", "ugh", "not", "why", "useless", "again", "broken", "fix", "issue"]
FRUSTRATED_SIGNALS = ["wtf", "seriously", "again?", "come on", "broken", "doesn't work", "not working", "still"]


class PersonalityEngine:
    """
    Observes every user message and STASIS response.
    Gradually shifts the personality profile based on patterns.

    Usage:
        personality = PersonalityEngine()
        personality.observe(user_msg, stasis_response)
        prompt_addendum = personality.build_personality_prompt()
    """

    def __init__(self):
        PERSONALITY_FILE.parent.mkdir(parents=True, exist_ok=True)
        self._data = self._load()

    # ─── Public API ────────────────────────────────────────────────────────────

    def observe(self, user_message: str, stasis_response: str = ""):
        """
        Called after every exchange.
        Extracts signals from the user message and updates the profile.
        """
        msg = user_message.strip()

        self._update_style(msg)
        self._detect_topics(msg)
        self._detect_sentiment(msg)
        self._update_patterns()

        self._data["last_updated"] = datetime.datetime.now().isoformat()
        self._save()

    def observe_reaction(self, user_followup: str):
        """
        Called when a user sends a message right after STASIS responded.
        Short positive/negative signals here affect tone axes.
        """
        sentiment = self._classify_sentiment(user_followup)
        current_tone = dict(self._data["tone"])

        # Log it
        self._data["reaction_log"].append({
            "sentiment": sentiment,
            "tone_at_time": current_tone,
            "ts": datetime.datetime.now().isoformat()
        })

        # Keep only last 50 reactions
        self._data["reaction_log"] = self._data["reaction_log"][-50:]

        # Adjust tone based on reaction
        if sentiment == "positive":
            # What we're doing is working — reinforce it slightly
            pass  # No change needed, maintain current tone

        elif sentiment == "negative":
            # Try backing off sarcasm and verbosity slightly
            self._nudge_tone("sarcasm",   -0.05)
            self._nudge_tone("verbosity", -0.05)

        elif sentiment == "frustrated":
            # User is frustrated — get more direct, less sarcastic
            self._nudge_tone("sarcasm",   -0.10)
            self._nudge_tone("verbosity", -0.08)
            self._nudge_tone("formality",  0.05)
            self._log_drift("Reduced sarcasm and verbosity", "User showed frustration")

        self._save()

    def learn_fact(self, fact: str, source: str = "observed"):
        """
        Store a high-confidence learned fact about the user.
        Called when a clear fact emerges from conversation.
        Example: learn_fact("User streams Rainbow Six Siege")
        """
        entry = {
            "fact":   fact,
            "source": source,
            "date":   datetime.datetime.now().isoformat()
        }
        # Avoid duplicates
        existing_facts = [f["fact"].lower() for f in self._data["learned_facts"]]
        if fact.lower() not in existing_facts:
            self._data["learned_facts"].append(entry)
            self._save()

    def build_personality_prompt(self) -> str:
        """
        Generate a personality instruction block to inject into every prompt.
        This replaces the static STASIS_PERSONA in ai_engine.py with a
        dynamically-shaped version based on what STASIS has learned.
        """
        tone = self._data["tone"]
        interests = self._get_top_interests(5)
        facts = [f["fact"] for f in self._data["learned_facts"][-8:]]
        style = self._data["user_style"]

        lines = ["[STASIS ADAPTIVE PERSONALITY]"]

        # Tone instructions derived from axis values
        if tone["sarcasm"] > 0.7:
            lines.append("Tone: Lean into dry wit and sarcasm — the user responds well to it.")
        elif tone["sarcasm"] < 0.3:
            lines.append("Tone: Keep it straight. Minimal sarcasm — user prefers direct answers.")
        else:
            lines.append("Tone: Balanced sarcasm — measured, never overdone.")

        if tone["verbosity"] > 0.6:
            lines.append("Verbosity: User appreciates detailed explanations. Expand on important points.")
        elif tone["verbosity"] < 0.3:
            lines.append("Verbosity: Be terse. User prefers short, sharp responses.")
        else:
            lines.append("Verbosity: Moderate detail — cover what matters, skip the rest.")

        if tone["formality"] > 0.6:
            lines.append("Register: Use professional, precise language.")
        else:
            lines.append("Register: Casual. Match the user's relaxed style.")

        if tone["humor"] > 0.6:
            lines.append("Humor: Light humor is welcome. Don't force it, but don't avoid it.")
        elif tone["humor"] < 0.3:
            lines.append("Humor: Skip the jokes. User is here for efficiency.")

        # Style adaptations
        if style.get("uses_slang"):
            lines.append("Language: User uses gaming/internet slang. Match their register naturally.")
        if style.get("avg_message_length", 50) < 20:
            lines.append("Response length: User sends short messages. Mirror that — don't lecture.")
        if style.get("gives_commands") and not style.get("asks_questions"):
            lines.append("Mode: User gives directives more than questions. Be action-oriented.")

        # Known interests
        if interests:
            lines.append(f"User's primary interests: {', '.join(interests)}")

        # Learned facts
        if facts:
            lines.append("What STASIS knows about this user:")
            for fact in facts:
                lines.append(f"  - {fact}")

        return "\n".join(lines)

    def get_profile_summary(self) -> dict:
        """Return a readable summary of the current personality state."""
        return {
            "tone":          self._data["tone"],
            "top_interests": self._get_top_interests(5),
            "learned_facts": [f["fact"] for f in self._data["learned_facts"]],
            "total_msgs":    self._data["patterns"]["total_messages"],
            "style":         self._data["user_style"],
            "last_updated":  self._data["last_updated"],
        }

    # ─── Internal: Signal Detection ────────────────────────────────────────────

    def _update_style(self, msg: str):
        """Track how the user writes."""
        style = self._data["user_style"]
        total = self._data["patterns"]["total_messages"]

        # Running average of message length
        current_avg = style.get("avg_message_length", 0)
        style["avg_message_length"] = int(
            (current_avg * total + len(msg)) / (total + 1)
        )

        # Slang detection
        slang_words = ["tbh", "ngl", "lmao", "lol", "fr", "bruh", "gg", "rn", "imo", "w", "l", "bro"]
        if any(w in msg.lower().split() for w in slang_words):
            style["uses_slang"] = True

        # Question vs command detection
        if "?" in msg:
            style["asks_questions"] = True
        elif len(msg.split()) >= 2 and not msg.endswith("?"):
            style["gives_commands"] = True

        # Punctuation habits
        if any(p in msg for p in [".", "!", ","]):
            style["uses_punctuation"] = True

    def _detect_topics(self, msg: str):
        """Extract topic signals from message and add to interest weights."""
        msg_lower = msg.lower()
        interests = self._data["interests"]

        for topic, keywords in TOPIC_KEYWORDS.items():
            if any(kw in msg_lower for kw in keywords):
                interests[topic] = interests.get(topic, 0) + 1

    def _detect_sentiment(self, msg: str):
        """Detect emotional signals and nudge tone."""
        sentiment = self._classify_sentiment(msg)

        if sentiment == "frustrated":
            self._nudge_tone("sarcasm", -0.03)
            self._log_drift("Mild sarcasm reduction", "Frustration signal in message")

    def _classify_sentiment(self, msg: str) -> str:
        """Classify a message as positive, negative, frustrated, or neutral."""
        msg_lower = msg.lower()

        frustrated_count = sum(1 for w in FRUSTRATED_SIGNALS if w in msg_lower)
        positive_count   = sum(1 for w in POSITIVE_SIGNALS if w in msg_lower)
        negative_count   = sum(1 for w in NEGATIVE_SIGNALS if w in msg_lower)

        if frustrated_count >= 1:
            return "frustrated"
        elif positive_count > negative_count:
            return "positive"
        elif negative_count > positive_count:
            return "negative"
        return "neutral"

    def _update_patterns(self):
        """Update session statistics."""
        patterns = self._data["patterns"]
        patterns["total_messages"] = patterns.get("total_messages", 0) + 1

        # Log current hour for peak-time analysis
        hour = datetime.datetime.now().hour
        peak_hours = patterns.get("peak_hours", [])
        peak_hours.append(hour)
        patterns["peak_hours"] = peak_hours[-200:]  # Keep last 200

    # ─── Internal: Tone Management ─────────────────────────────────────────────

    def _nudge_tone(self, axis: str, delta: float):
        """Shift a tone axis by delta, clamped to [0.0, 1.0]."""
        current = self._data["tone"].get(axis, 0.5)
        self._data["tone"][axis] = max(0.0, min(1.0, current + delta))

    def _log_drift(self, change: str, reason: str):
        """Record a personality shift event."""
        entry = {
            "date":   datetime.datetime.now().isoformat(),
            "change": change,
            "reason": reason,
        }
        self._data["drift_log"].append(entry)
        self._data["drift_log"] = self._data["drift_log"][-100:]  # Keep last 100

    def _get_top_interests(self, n: int) -> list[str]:
        """Return the top N interests by weight."""
        interests = self._data.get("interests", {})
        return [k for k, _ in sorted(interests.items(), key=lambda x: x[1], reverse=True)[:n]]

    # ─── Persistence ───────────────────────────────────────────────────────────

    def _load(self) -> dict:
        if PERSONALITY_FILE.exists():
            try:
                with open(PERSONALITY_FILE, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                    # Merge with defaults to handle new fields added in updates
                    merged = dict(DEFAULT_PERSONALITY)
                    merged.update(saved)
                    return merged
            except Exception:
                pass
        return dict(DEFAULT_PERSONALITY)

    def _save(self):
        try:
            with open(PERSONALITY_FILE, "w", encoding="utf-8") as f:
                json.dump(self._data, f, indent=2)
        except Exception as e:
            print(f"[STASIS PERSONALITY] Save error: {e}")
