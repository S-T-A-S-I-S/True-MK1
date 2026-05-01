"""
S.T.A.S.I.S. Intent Parser
----------------------------
Converts natural language into structured tool commands BEFORE
the message is sent to Ollama.

This runs locally with zero latency — no AI needed for known commands.
The AI is only called when no intent is matched, or to generate
the response text after actions are executed.

Architecture:
  User input → IntentParser → (matched?) → ToolRouter → PCController
                           → (no match?) → AIEngine → Ollama

Adding new intents is easy: add a new entry to INTENT_RULES below.
"""

import re
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Intent:
    """
    A matched user intent, ready to be executed.

    action:   What to do (e.g., "stream_setup", "launch_app", "open_url")
    params:   Extra data the action needs (e.g., {"game": "siege"})
    raw:      The original user message
    confidence: 0.0–1.0 match confidence
    """
    action: str
    params: dict = field(default_factory=dict)
    raw: str = ""
    confidence: float = 1.0


# ─────────────────────────────────────────────────────────────────────────────
# Intent Rules
# Each rule is a dict with:
#   "patterns"  : list of regex patterns (case-insensitive)
#   "action"    : the action string to dispatch
#   "params"    : static params, or a callable(match) for dynamic params
# ─────────────────────────────────────────────────────────────────────────────

INTENT_RULES = [

    # ── Streaming Setup ───────────────────────────────────────────────────────
    {
        "patterns": [
            r"let'?s?\s+stream\s*(siege|r6|rainbow|cs|apex|valorant)?",
            r"stream\s+setup",
            r"going live",
            r"start.*stream",
            r"launch.*stream",
            r"get.*streaming",
            r"time to stream",
            r"prep.*stream",
        ],
        "action": "stream_setup",
        "params": lambda m, text: {
            "game": _extract_game(text) or "siege"
        }
    },

    # ── Launch Specific Game ──────────────────────────────────────────────────
    {
        "patterns": [
            r"(open|launch|start|run|boot)\s+(rainbow six siege|siege|r6s?|cs2?|csgo|apex( legends)?|valorant)",
            r"(let'?s?\s+)?(play|hop on|jump on|load)\s+(rainbow six siege|siege|r6s?|cs2?|csgo|apex|valorant)",
            r"fire up\s+(siege|r6|rainbow|cs|apex|valorant)",
        ],
        "action": "launch_game",
        "params": lambda m, text: {
            "game": _extract_game(text) or "siege"
        }
    },

    # ── Open Twitch ───────────────────────────────────────────────────────────
    {
        "patterns": [
            r"(open|launch|go to|pull up|load)\s+twitch",
            r"twitch\.tv",
            r"check\s+(my\s+)?twitch",
        ],
        "action": "open_url",
        "params": {"url": "https://www.twitch.tv"}
    },

    # ── Open Twitch Dashboard ─────────────────────────────────────────────────
    {
        "patterns": [
            r"twitch\s+(dashboard|stream manager|go live page)",
            r"open\s+(my\s+)?stream\s+manager",
        ],
        "action": "open_url",
        "params": {"url": "https://dashboard.twitch.tv"}
    },

    # ── Open Discord ──────────────────────────────────────────────────────────
    {
        "patterns": [
            r"(open|launch|start|pull up)\s+discord",
            r"hop on discord",
        ],
        "action": "launch_app",
        "params": {"app": "discord"}
    },

    # ── Open Chrome ───────────────────────────────────────────────────────────
    {
        "patterns": [
            r"(open|launch)\s+(chrome|browser|google)",
            r"open\s+a\s+browser",
        ],
        "action": "launch_app",
        "params": {"app": "chrome"}
    },

    # ── Open OBS ─────────────────────────────────────────────────────────────
    {
        "patterns": [
            r"(open|launch|start)\s+obs",
            r"start\s+recording",
            r"start\s+capture",
        ],
        "action": "launch_app",
        "params": {"app": "obs"}
    },

    # ── Open Spotify ─────────────────────────────────────────────────────────
    {
        "patterns": [
            r"(open|launch|play)\s+spotify",
            r"put\s+on\s+music",
            r"play\s+some\s+music",
        ],
        "action": "launch_app",
        "params": {"app": "spotify"}
    },

    # ── Open VS Code ─────────────────────────────────────────────────────────
    {
        "patterns": [
            r"(open|launch|start)\s+(vs\s?code|vscode|visual studio code)",
            r"open\s+(the\s+)?editor",
        ],
        "action": "launch_app",
        "params": {"app": "vscode"}
    },

    # ── Open URL ─────────────────────────────────────────────────────────────
    {
        "patterns": [
            r"(open|go to|navigate to|load)\s+(https?://\S+)",
            r"(open|go to)\s+(www\.\S+)",
        ],
        "action": "open_url",
        "params": lambda m, text: {
            "url": _extract_url(text)
        }
    },

    # ── Close/Kill App ────────────────────────────────────────────────────────
    {
        "patterns": [
            r"(close|kill|stop|shut down|quit)\s+(discord|chrome|obs|spotify|siege|steam)",
        ],
        "action": "kill_app",
        "params": lambda m, text: {
            "app": _extract_kill_target(text)
        }
    },

    # ── Check Running Apps ────────────────────────────────────────────────────
    {
        "patterns": [
            r"what'?s?\s+running",
            r"what apps?\s+(are\s+)?(open|running|active)",
            r"check\s+(running\s+)?processes",
        ],
        "action": "check_running",
        "params": {}
    },

]

# ─────────────────────────────────────────────────────────────────────────────
# Extraction Helpers
# ─────────────────────────────────────────────────────────────────────────────

GAME_KEYWORDS = {
    "siege":   ["siege", "rainbow six", "rainbow six siege", "r6", "r6s"],
    "cs2":     ["cs2", "csgo", "counter-strike", "counter strike", "cs"],
    "apex":    ["apex", "apex legends"],
    "valorant":["valorant"],
}

KILL_MAP = {
    "discord":  "Discord.exe",
    "chrome":   "chrome.exe",
    "obs":      "obs64.exe",
    "spotify":  "Spotify.exe",
    "siege":    "RainbowSix.exe",
    "steam":    "steam.exe",
}


def _extract_game(text: str) -> Optional[str]:
    text = text.lower()
    for game_key, keywords in GAME_KEYWORDS.items():
        if any(kw in text for kw in keywords):
            return game_key
    return None


def _extract_url(text: str) -> str:
    url_match = re.search(r"(https?://\S+|www\.\S+)", text, re.IGNORECASE)
    if url_match:
        return url_match.group(1)
    return ""


def _extract_kill_target(text: str) -> str:
    text = text.lower()
    for keyword, process in KILL_MAP.items():
        if keyword in text:
            return process
    return ""


# ─────────────────────────────────────────────────────────────────────────────
# IntentParser class
# ─────────────────────────────────────────────────────────────────────────────

class IntentParser:
    """
    Scans user input for known intent patterns.
    Accepts extra_rules so vision/tool modules can register their own patterns.

    Usage:
        parser = IntentParser(extra_rules=VISION_INTENT_RULES)
        intent = parser.parse("what do you see?")
    """

    def __init__(self, extra_rules: list = None):
        self._rules = INTENT_RULES + (extra_rules or [])

    def parse(self, user_input: str) -> Optional[Intent]:
        """
        Try to match user_input against all rules.
        Returns the first match, or None.
        """
        text = user_input.strip().lower()

        for rule in self._rules:
            for pattern in rule["patterns"]:
                match = re.search(pattern, text, re.IGNORECASE)
                if match:
                    # Resolve params (static dict or callable)
                    raw_params = rule["params"]
                    if callable(raw_params):
                        params = raw_params(match, text)
                    else:
                        params = dict(raw_params)

                    return Intent(
                        action=rule["action"],
                        params=params,
                        raw=user_input,
                        confidence=1.0
                    )

        return None  # No match — send to AI

    def explain(self, user_input: str) -> str:
        """Debug helper: show what intent would be detected."""
        intent = self.parse(user_input)
        if intent:
            return f"Detected: {intent.action} | Params: {intent.params}"
        return "No intent matched — would go to AI."
