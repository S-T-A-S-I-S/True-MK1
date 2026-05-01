"""
S.T.A.S.I.S. Tool Router
--------------------------
Sits between the IntentParser and PCController.

Receives a matched Intent, dispatches it to the right PCController method,
then formats the result into STASIS-voiced response text.

The AI engine calls this INSTEAD of Ollama when an intent is detected.
This means tool actions are instant — no model loading delay.
"""

import threading
from tools.intent_parser import Intent
from tools.pc_controller import PCController


# Human-readable STASIS-voiced responses for each outcome
RESPONSE_TEMPLATES = {
    "stream_setup_start": (
        "Initiating stream sequence for {game}.\n"
        "Launching: Steam → {game} · Twitch · Discord\n"
        "Stand by."
    ),
    "stream_setup_done": (
        "Stream setup complete.\n"
        "{results}\n"
        "You're live-ready. Don't embarrass yourself."
    ),
    "launch_game_start": "Booting {game} via Steam.",
    "launch_app_start":  "Launching {app}.",
    "open_url_done":     "Opened {url}.",
    "kill_app_done":     "{app} terminated.",
    "kill_app_fail":     "{app} wasn't running. Nothing to kill.",
    "check_running":     "Active processes: {apps}",
    "action_failed":     "[STASIS] Action failed: {reason}",
    "partial_fail":      "Completed with issues:\n{results}",
}

# Maps game keys to display names
GAME_DISPLAY = {
    "siege":    "Rainbow Six Siege",
    "r6":       "Rainbow Six Siege",
    "cs2":      "CS2",
    "csgo":     "CS2",
    "apex":     "Apex Legends",
    "valorant": "Valorant",
}

# Maps app keys to display names
APP_DISPLAY = {
    "discord":  "Discord",
    "chrome":   "Chrome",
    "obs":      "OBS Studio",
    "spotify":  "Spotify",
    "vscode":   "VS Code",
    "steam":    "Steam",
}


class ToolRouter:
    """
    Executes tool intents and returns STASIS-voiced response strings.

    Usage:
        router = ToolRouter()
        response = router.execute(intent)
        # response is a string ready to display in the chat
    """

    def __init__(self):
        self.pc = PCController()

    def execute(self, intent: Intent) -> str:
        """
        Dispatch an intent to the appropriate handler.
        Always returns a string (never raises).
        """
        action = intent.action
        params = intent.params

        try:
            if action == "stream_setup":
                return self._handle_stream_setup(params)

            elif action == "launch_game":
                return self._handle_launch_game(params)

            elif action == "launch_app":
                return self._handle_launch_app(params)

            elif action == "open_url":
                return self._handle_open_url(params)

            elif action == "kill_app":
                return self._handle_kill_app(params)

            elif action == "check_running":
                return self._handle_check_running()

            else:
                return f"[STASIS] Unknown action: {action}. This shouldn't happen."

        except Exception as e:
            return RESPONSE_TEMPLATES["action_failed"].format(reason=str(e))

    # ─── Action Handlers ──────────────────────────────────────────────────────

    def _handle_stream_setup(self, params: dict) -> str:
        game = params.get("game", "siege")
        game_display = GAME_DISPLAY.get(game, game.title())

        # Give immediate feedback before the launches happen
        intro = RESPONSE_TEMPLATES["stream_setup_start"].format(game=game_display)

        # Execute the sequence
        results = self.pc.launch_stream_setup(game=game)

        # Build result summary
        result_lines = []
        all_success = True
        for r in results:
            icon = "✓" if r["success"] else "✗"
            result_lines.append(f"  {icon} {r['message']}")
            if not r["success"]:
                all_success = False

        summary = "\n".join(result_lines)

        if all_success:
            return intro + "\n\n" + RESPONSE_TEMPLATES["stream_setup_done"].format(results=summary)
        else:
            return intro + "\n\n" + RESPONSE_TEMPLATES["partial_fail"].format(results=summary)

    def _handle_launch_game(self, params: dict) -> str:
        game = params.get("game", "siege")
        game_display = GAME_DISPLAY.get(game, game.title())

        result = self.pc.launch_steam_game(game)

        if result["success"]:
            return RESPONSE_TEMPLATES["launch_game_start"].format(game=game_display)
        else:
            return RESPONSE_TEMPLATES["action_failed"].format(reason=result["message"])

    def _handle_launch_app(self, params: dict) -> str:
        app = params.get("app", "")
        app_display = APP_DISPLAY.get(app, app.title())

        result = self.pc.launch_app(app)

        if result["success"]:
            return RESPONSE_TEMPLATES["launch_app_start"].format(app=app_display)
        else:
            return RESPONSE_TEMPLATES["action_failed"].format(reason=result["message"])

    def _handle_open_url(self, params: dict) -> str:
        url = params.get("url", "")
        if not url:
            return "[STASIS] No URL provided."

        result = self.pc.open_url(url)

        if result["success"]:
            return RESPONSE_TEMPLATES["open_url_done"].format(url=url)
        else:
            return RESPONSE_TEMPLATES["action_failed"].format(reason=result["message"])

    def _handle_kill_app(self, params: dict) -> str:
        app = params.get("app", "")
        if not app:
            return "[STASIS] Specify which app to close."

        result = self.pc.kill_app(app)

        display = app.replace(".exe", "").title()
        if result["success"]:
            return RESPONSE_TEMPLATES["kill_app_done"].format(app=display)
        else:
            return RESPONSE_TEMPLATES["kill_app_fail"].format(app=display)

    def _handle_check_running(self) -> str:
        apps = self.pc.get_running_apps()

        # Filter to interesting apps (not system processes)
        interesting = [
            a for a in apps
            if any(k in a.lower() for k in [
                "discord", "chrome", "obs", "spotify", "steam",
                "rainbow", "siege", "twitch", "code", "firefox"
            ])
        ]

        if interesting:
            app_list = ", ".join(interesting)
            return RESPONSE_TEMPLATES["check_running"].format(apps=app_list)
        else:
            return "No notable applications detected running."
