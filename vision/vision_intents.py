"""
S.T.A.S.I.S. Vision Intent Rules
-----------------------------------
Add these patterns to tools/intent_parser.py's INTENT_RULES list
OR this file is auto-imported by the updated intent_parser.

Handles all camera/vision related commands:
  "what do you see?"
  "look at this"
  "what's on my screen?"
  "read that for me"
  etc.
"""

VISION_INTENT_RULES = [

    # ── General: what do you see? ─────────────────────────────────────────────
    {
        "patterns": [
            r"what (do you see|can you see|are you seeing)",
            r"what'?s? (in front of|on( the)? camera|visible)",
            r"describe what you see",
            r"look (at this|around)",
            r"(take a|get a) look",
            r"what'?s? (going on|happening) (here|there|around)",
        ],
        "action": "vision_describe",
        "params": {}
    },

    # ── Screen/monitor reading ────────────────────────────────────────────────
    {
        "patterns": [
            r"what'?s? on (my )?(screen|monitor|display)",
            r"what (does it|does the screen) say",
            r"read (my |the )?(screen|monitor|display|this)",
            r"what'?s? (that|this) (say|showing|displaying)",
        ],
        "action": "vision_describe",
        "params": {"focus": "screen"}
    },

    # ── Read text in view ─────────────────────────────────────────────────────
    {
        "patterns": [
            r"read (that|this|the text|what('?s| is) (there|written|on))",
            r"what does (that|it|this) (say|read)",
            r"transcribe (that|this|what you see)",
            r"(can you )?read (the )?(text|words|writing)",
        ],
        "action": "vision_read_text",
        "params": {}
    },

    # ── Specific question about something visible ──────────────────────────────
    {
        "patterns": [
            r"(look at|check out|analyze) (this|what i'?m (showing|pointing at|holding))",
            r"what (game|app|program|window) (is that|am i (playing|running|looking at))",
            r"what'?s? (that|this) (thing|item|object|text|image|graphic|error|message)",
            r"can you (see|identify|tell me about) (this|that|what'?s? (here|there))",
            r"(look|look here|look at this|stasis look)",
        ],
        "action": "vision_ask",
        "params": {}  # Question will be extracted from the full message
    },

    # ── Proactive watch toggle ────────────────────────────────────────────────
    {
        "patterns": [
            r"(start |enable |turn on )?watch(ing)? mode",
            r"keep an eye (out|on things|on me)",
            r"monitor (the feed|camera|what'?s? happening)",
            r"(stay |keep )?watch(ing)?",
        ],
        "action": "vision_watch_start",
        "params": {}
    },

    {
        "patterns": [
            r"(stop |disable |turn off )?watch(ing)? mode",
            r"stop watching",
            r"stop monitoring",
            r"(stop |turn off )?(the )?camera",
        ],
        "action": "vision_watch_stop",
        "params": {}
    },

    # ── Camera snapshot/save ──────────────────────────────────────────────────
    {
        "patterns": [
            r"(take|grab|capture|save) a (snapshot|photo|picture|screenshot|pic)",
            r"snap a (photo|pic|picture|shot)",
        ],
        "action": "vision_snapshot",
        "params": {}
    },
]
