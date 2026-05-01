"""
S.T.A.S.I.S. PC Controller
----------------------------
Handles launching applications, URLs, Steam games, and system actions
on Windows. All paths are pre-configured for the user's specific setup.

User setup:
  - Rainbow Six Siege: Steam (App ID 359550)
  - Browser: Google Chrome
  - Discord: Default AppData install

Never crashes the main app — every launch is wrapped in try/except
and returns a result dict so the AI can report what happened.
"""

import os
import subprocess
import time
from pathlib import Path
from typing import Optional


# ─────────────────────────────────────────────────────────────────────────────
# Known Application Paths (Windows)
# These are the default install locations. STASIS will auto-detect if missing.
# ─────────────────────────────────────────────────────────────────────────────

APPDATA   = Path(os.environ.get("APPDATA", "C:/Users/Default/AppData/Roaming"))
LOCALDATA = Path(os.environ.get("LOCALAPPDATA", "C:/Users/Default/AppData/Local"))

APP_PATHS = {
    "chrome": [
        LOCALDATA / "Google/Chrome/Application/chrome.exe",
        Path("C:/Program Files/Google/Chrome/Application/chrome.exe"),
        Path("C:/Program Files (x86)/Google/Chrome/Application/chrome.exe"),
    ],
    "discord": [
        APPDATA / "Discord/Update.exe",   # Standard installer location
        LOCALDATA / "Discord/Update.exe",
    ],
    "steam": [
        Path("C:/Program Files (x86)/Steam/steam.exe"),
        Path("C:/Program Files/Steam/steam.exe"),
    ],
    "obs": [
        Path("C:/Program Files/obs-studio/bin/64bit/obs64.exe"),
        Path("C:/Program Files (x86)/OBS Studio/bin/64bit/obs64.exe"),
    ],
    "notepad": [Path("C:/Windows/System32/notepad.exe")],
    "explorer": [Path("C:/Windows/explorer.exe")],
    "taskmgr": [Path("C:/Windows/System32/Taskmgr.exe")],
    "spotify": [
        APPDATA / "Spotify/Spotify.exe",
        LOCALDATA / "Microsoft/WindowsApps/Spotify.exe",
    ],
    "vscode": [
        LOCALDATA / "Programs/Microsoft VS Code/Code.exe",
        Path("C:/Program Files/Microsoft VS Code/Code.exe"),
    ],
}

# Steam App IDs for games
STEAM_GAMES = {
    "rainbow six siege": "359550",
    "siege":             "359550",
    "r6":                "359550",
    "r6s":               "359550",
    "csgo":              "730",
    "cs2":               "730",
    "apex":              "1172470",
    "apex legends":      "1172470",
    "valorant":          None,  # Not on Steam — needs special handling
}

# URL shortcuts
URL_SHORTCUTS = {
    "twitch":        "https://www.twitch.tv",
    "twitch_dash":   "https://dashboard.twitch.tv/u/{username}/stream-manager",
    "youtube":       "https://www.youtube.com",
    "youtube_studio":"https://studio.youtube.com",
    "discord_web":   "https://discord.com/app",
    "github":        "https://github.com",
}


class PCController:
    """
    Executes real OS-level actions on Windows.

    Every public method returns a result dict:
        {"success": bool, "message": str, "action": str}

    The AI engine uses this to report back to the user in STASIS's voice.
    """

    def __init__(self):
        self._resolved_paths = {}   # Cache resolved paths to avoid repeated lookups
        self._verify_environment()

    # ─── Public Launch Methods ────────────────────────────────────────────────

    def launch_app(self, app_name: str, args: list = None) -> dict:
        """
        Launch a known application by name.
        app_name: key from APP_PATHS (e.g. "chrome", "discord", "obs")
        """
        app_key = app_name.lower().strip()

        exe_path = self._resolve_path(app_key)
        if not exe_path:
            return {
                "success": False,
                "action": f"launch_{app_key}",
                "message": f"Cannot locate {app_name}. Check install path or add it to APP_PATHS."
            }

        try:
            cmd = [str(exe_path)]
            if args:
                cmd.extend(args)

            # Special case: Discord needs --processStart flag
            if app_key == "discord":
                cmd = [str(exe_path), "--processStart", "Discord.exe"]

            subprocess.Popen(cmd, close_fds=True)
            return {
                "success": True,
                "action": f"launch_{app_key}",
                "message": f"{app_name.title()} launched."
            }
        except Exception as e:
            return {
                "success": False,
                "action": f"launch_{app_key}",
                "message": f"Failed to launch {app_name}: {str(e)}"
            }

    def launch_steam_game(self, game_name: str) -> dict:
        """
        Launch a Steam game by name using the steam:// protocol.
        This works even if Steam isn't already open — Steam will open first.
        """
        game_key = game_name.lower().strip()
        app_id = STEAM_GAMES.get(game_key)

        if not app_id:
            return {
                "success": False,
                "action": "launch_game",
                "message": f"Game '{game_name}' not found in STASIS game library. Add its Steam App ID to STEAM_GAMES."
            }

        try:
            # steam:// URLs work system-wide — Steam handles the rest
            steam_url = f"steam://rungameid/{app_id}"
            os.startfile(steam_url)
            return {
                "success": True,
                "action": f"launch_game_{game_key}",
                "message": f"Launching {game_name.title()} via Steam (App ID: {app_id})."
            }
        except Exception as e:
            return {
                "success": False,
                "action": "launch_game",
                "message": f"Steam launch failed: {str(e)}"
            }

    def open_url(self, url: str, browser: str = "chrome") -> dict:
        """
        Open a URL in the specified browser.
        Falls back to system default browser if Chrome not found.
        """
        # Resolve shortcut names to full URLs
        if url in URL_SHORTCUTS:
            url = URL_SHORTCUTS[url]

        # Ensure URL has a scheme
        if not url.startswith(("http://", "https://")):
            url = "https://" + url

        chrome_path = self._resolve_path("chrome")

        try:
            if chrome_path:
                subprocess.Popen([str(chrome_path), url], close_fds=True)
            else:
                # Fallback: system default browser
                os.startfile(url)

            return {
                "success": True,
                "action": "open_url",
                "message": f"Opened {url} in {'Chrome' if chrome_path else 'default browser'}."
            }
        except Exception as e:
            return {
                "success": False,
                "action": "open_url",
                "message": f"Failed to open URL: {str(e)}"
            }

    def launch_stream_setup(self, game: str = "siege", twitch_username: str = None) -> list:
        """
        Execute a full streaming sequence.
        Returns a list of result dicts — one per action.

        Sequence:
          1. Launch the game via Steam
          2. Open Twitch in Chrome
          3. Launch Discord
          4. (Optional) Launch OBS
        """
        results = []
        actions = [
            ("game",    game),
            ("twitch",  twitch_username),
            ("discord", None),
        ]

        for action_type, param in actions:
            if action_type == "game":
                result = self.launch_steam_game(param)
                results.append(result)
                time.sleep(1.5)  # Stagger launches so Steam doesn't choke

            elif action_type == "twitch":
                if param:
                    url = f"https://dashboard.twitch.tv/u/{param}/stream-manager"
                else:
                    url = "https://www.twitch.tv"
                result = self.open_url(url)
                results.append(result)
                time.sleep(0.8)

            elif action_type == "discord":
                result = self.launch_app("discord")
                results.append(result)

        return results

    def kill_app(self, process_name: str) -> dict:
        """
        Force-close a running application by process name.
        Example: kill_app("Discord.exe")
        """
        try:
            subprocess.run(
                ["taskkill", "/F", "/IM", process_name],
                capture_output=True,
                check=True
            )
            return {
                "success": True,
                "action": f"kill_{process_name}",
                "message": f"{process_name} terminated."
            }
        except subprocess.CalledProcessError:
            return {
                "success": False,
                "action": f"kill_{process_name}",
                "message": f"{process_name} was not running or could not be terminated."
            }

    def get_running_apps(self) -> list:
        """Return list of currently running process names (for context awareness)."""
        try:
            output = subprocess.check_output(
                ["tasklist", "/FO", "CSV", "/NH"],
                text=True, encoding="utf-8", errors="ignore"
            )
            processes = []
            for line in output.strip().splitlines():
                parts = line.strip('"').split('","')
                if parts:
                    processes.append(parts[0])
            return list(set(processes))
        except Exception:
            return []

    def is_running(self, process_name: str) -> bool:
        """Check if a specific process is currently running."""
        running = self.get_running_apps()
        return any(process_name.lower() in p.lower() for p in running)

    # ─── Internal ─────────────────────────────────────────────────────────────

    def _resolve_path(self, app_key: str) -> Optional[Path]:
        """Find the first valid executable path for a given app key."""
        if app_key in self._resolved_paths:
            return self._resolved_paths[app_key]

        candidates = APP_PATHS.get(app_key, [])
        for path in candidates:
            if path.exists():
                self._resolved_paths[app_key] = path
                return path

        self._resolved_paths[app_key] = None
        return None

    def _verify_environment(self):
        """On init, scan which apps are actually findable. Log results."""
        found = []
        missing = []
        for app_key in APP_PATHS:
            if self._resolve_path(app_key):
                found.append(app_key)
            else:
                missing.append(app_key)

        if missing:
            print(f"[STASIS PC] Apps not found (may not be installed): {', '.join(missing)}")
        print(f"[STASIS PC] Apps ready: {', '.join(found)}")
