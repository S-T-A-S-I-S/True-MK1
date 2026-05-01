"""
S.T.A.S.I.S. Vision Analyzer
------------------------------
Sends camera frames to Claude claude-sonnet-4-20250514 (via Anthropic API) for vision analysis.

Why Claude for vision?
  - Local vision models (LLaVA etc.) require heavy VRAM and are slow
  - Claude claude-sonnet-4-20250514 gives sharp, contextual answers instantly
  - We only call it when the user asks or when the watcher detects a change
  - All other memory/personality stays fully local

The vision API key is stored in config/settings.json.
If no key is set, vision falls back to a graceful offline message.

Dependencies:
    pip install anthropic
"""

import anthropic
import base64
from typing import Optional
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config.config_loader import config


# ─── Prompt templates for different vision tasks ───────────────────────────────

VISION_PROMPTS = {

    # User asked a specific question about what the camera sees
    "question": """You are S.T.A.S.I.S., an AI assistant with vision access.
The user has pointed their camera at something and asked:

"{question}"

Analyze the image and answer directly and specifically.
Be concise. Be useful. Stay in character — strategic, slightly sarcastic, never fluff.
If you can't determine something from the image, say so plainly.""",

    # Background watcher detected a notable scene change
    "watch_notable": """You are S.T.A.S.I.S., an AI assistant monitoring via webcam.
You've detected a significant change in the camera feed.

Describe what you observe briefly and note anything that seems relevant or worth flagging.
Keep it short — one or two sentences. Don't be dramatic unless it warrants it.
If it's mundane (just the user moving), say nothing useful and return exactly: IGNORE""",

    # General "what do you see?" with no specific question
    "describe": """You are S.T.A.S.I.S., an AI assistant with vision access.
Describe what you see in the camera feed.
Be specific about what's visible. Lead with the most important elements.
Stay in character — analytical, direct, a touch sardonic if appropriate.""",

    # Reading text visible in the frame
    "read_text": """You are S.T.A.S.I.S., an AI assistant with vision access.
Read and transcribe any text visible in this image.
Format it clearly. If no meaningful text is present, say so.""",
}


class VisionAnalyzer:
    """
    Handles all vision AI calls for STASIS.

    Usage:
        vision = VisionAnalyzer()
        answer = vision.ask("What game is on screen?", frame_b64)
        description = vision.describe(frame_b64)
        notable = vision.check_notable(frame_b64)  # returns None if IGNORE
    """

    def __init__(self):
        self._client: Optional[anthropic.Anthropic] = None
        self._available = False
        self._init_client()

    # ─── Public API ────────────────────────────────────────────────────────────

    def ask(self, question: str, frame_b64: str) -> str:
        """
        Answer a specific user question about what the camera sees.
        This is called when the user types something like "what's on my desk?"
        """
        if not self._available:
            return self._offline_message()

        prompt = VISION_PROMPTS["question"].format(question=question)
        return self._call_vision(prompt, frame_b64)

    def describe(self, frame_b64: str) -> str:
        """General description of what's visible."""
        if not self._available:
            return self._offline_message()

        return self._call_vision(VISION_PROMPTS["describe"], frame_b64)

    def check_notable(self, frame_b64: str) -> Optional[str]:
        """
        Check if a new frame contains something worth commenting on.
        Returns the comment string, or None if the scene is mundane.
        Called by CameraManager's watch loop.
        """
        if not self._available:
            return None

        response = self._call_vision(VISION_PROMPTS["watch_notable"], frame_b64)

        if not response or "IGNORE" in response.upper():
            return None

        return response.strip()

    def read_text(self, frame_b64: str) -> str:
        """Extract and return any text visible in the frame."""
        if not self._available:
            return self._offline_message()

        return self._call_vision(VISION_PROMPTS["read_text"], frame_b64)

    @property
    def is_available(self) -> bool:
        return self._available

    # ─── Internal ──────────────────────────────────────────────────────────────

    def _init_client(self):
        """Initialize the Anthropic client."""
        try:
            # anthropic.Anthropic() auto-reads ANTHROPIC_API_KEY env var
            # OR you can set it in config/settings.json under "vision.api_key"
            api_key = config.get("vision", "api_key", None)

            if api_key:
                self._client = anthropic.Anthropic(api_key=api_key)
            else:
                # Falls back to ANTHROPIC_API_KEY environment variable
                self._client = anthropic.Anthropic()

            # Quick connectivity test — just instantiating is enough
            self._available = True
            print("[STASIS VISION] Vision analyzer ready (Claude claude-sonnet-4-20250514).")

        except Exception as e:
            print(f"[STASIS VISION] Vision unavailable: {e}")
            print("  Set ANTHROPIC_API_KEY env var or add vision.api_key to settings.json")
            self._available = False

    def _call_vision(self, prompt: str, frame_b64: str) -> str:
        """
        Send a frame + prompt to Claude claude-sonnet-4-20250514 and return the text response.
        """
        try:
            response = self._client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=512,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": "image/jpeg",
                                    "data": frame_b64,
                                },
                            },
                            {
                                "type": "text",
                                "text": prompt
                            }
                        ],
                    }
                ],
            )

            return response.content[0].text.strip()

        except anthropic.AuthenticationError:
            self._available = False
            return "[STASIS VISION] API key invalid. Check config/settings.json."
        except anthropic.RateLimitError:
            return "[STASIS VISION] Rate limit hit. Slow down a bit."
        except Exception as e:
            return f"[STASIS VISION] Vision error: {str(e)}"

    def _offline_message(self) -> str:
        return (
            "[STASIS VISION] Vision offline.\n"
            "Add your Anthropic API key to config/settings.json under 'vision.api_key'\n"
            "or set the ANTHROPIC_API_KEY environment variable."
        )
