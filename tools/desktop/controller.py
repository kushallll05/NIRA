"""Desktop automation controller for NIRA using Windows APIs."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import difflib
import os
import re
import shlex
import subprocess
import time
from typing import Any

from tools.result import ToolResult

try:
    import win32con
    import win32gui
    import win32process
    HAS_WIN32 = True
except ImportError:
    HAS_WIN32 = False


# Windows input constants
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040

VK_CODES: dict[str, int] = {
    "enter": 0x0D,
    "return": 0x0D,
    "tab": 0x09,
    "space": 0x20,
    "backspace": 0x08,
    "escape": 0x1B,
    "esc": 0x1B,
    "delete": 0x2E,
    "del": 0x2E,
    "insert": 0x2D,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pagedown": 0x22,
    "up": 0x26,
    "down": 0x28,
    "left": 0x25,
    "right": 0x27,
    "shift": 0x10,
    "ctrl": 0x11,
    "control": 0x11,
    "alt": 0x12,
    "win": 0x5B,
    "windows": 0x5B,
    "capslock": 0x14,
    "f1": 0x70,
    "f2": 0x71,
    "f3": 0x72,
    "f4": 0x73,
    "f5": 0x74,
    "f6": 0x75,
    "f7": 0x76,
    "f8": 0x77,
    "f9": 0x78,
    "f10": 0x79,
    "f11": 0x7A,
    "f12": 0x7B,
}


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
    ]


class INPUT(ctypes.Structure):
    class _INPUT(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT)]

    _anonymous_ = ("_input",)
    _fields_ = [
        ("type", wintypes.DWORD),
        ("_input", _INPUT),
    ]


class DesktopController:
    """Controls desktop applications, windows, and input on Windows."""

    KNOWN_APPS: dict[str, str] = {
        "notepad": "notepad.exe",
        "calc": "calc.exe",
        "calculator": "calc.exe",
        "paint": "mspaint.exe",
        "mspaint": "mspaint.exe",
        "explorer": "explorer.exe",
        "file explorer": "explorer.exe",
        "files": "explorer.exe",
        "cmd": "cmd.exe",
        "command prompt": "cmd.exe",
        "powershell": "powershell.exe",
        "terminal": "wt.exe",
        "windows terminal": "wt.exe",
        "taskmgr": "taskmgr.exe",
        "task manager": "taskmgr.exe",
        "settings": "ms-settings:",
        "control panel": "control.exe",
        "code": "code",
        "vscode": "code",
        "vs code": "code",
        "chrome": "chrome.exe",
        "google chrome": "chrome.exe",
        "firefox": "firefox.exe",
        "edge": "msedge.exe",
        "microsoft edge": "msedge.exe",
        "spotify": "spotify.exe",
        "whatsapp": "whatsapp:",
        "whatsapp desktop": "whatsapp:",
        "teams": "msteams:",
    }

    def __init__(self) -> None:
        self._user32 = ctypes.windll.user32 if hasattr(ctypes, "windll") else None

    @staticmethod
    def _find_app_path(app_name: str) -> str | None:
        """Find the full executable path of an application from Windows Registry App Paths."""
        try:
            import winreg
            candidates = [app_name, f"{app_name}.exe"]
            for exe in candidates:
                for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                    try:
                        key = winreg.OpenKey(root, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}")
                        val, _ = winreg.QueryValueEx(key, "")
                        if val and os.path.exists(val):
                            return val
                    except Exception:
                        pass
        except Exception:
            pass
        return None

    # -------------------------------------------------------------------------
    # Application Management
    # -------------------------------------------------------------------------

    def launch_app(self, name_or_path: str, args: list[str] | None = None) -> ToolResult:
        """Launch an application by standard name, executable, or path."""
        clean_target = name_or_path.strip().lower()
        if not clean_target:
            return ToolResult(
                success=False,
                tool_name="desktop.launch_app",
                error="Application name or path cannot be empty.",
            )

        # 1. Known URI protocols (UWP / Windows Store apps)
        protocol_apps = {
            "whatsapp": "whatsapp:",
            "whatsapp desktop": "whatsapp:",
            "settings": "ms-settings:",
            "ms-settings": "ms-settings:",
            "teams": "msteams:",
            "microsoft teams": "msteams:",
            "mail": "mailto:",
            "store": "ms-windows-store:",
            "microsoft store": "ms-windows-store:",
        }

        # Fuzzy check against known apps / protocols if not directly recognized
        all_known = list(protocol_apps.keys()) + list(self.KNOWN_APPS.keys())
        if clean_target not in protocol_apps and clean_target not in self.KNOWN_APPS and not self._find_app_path(clean_target):
            close = difflib.get_close_matches(clean_target, all_known, n=1, cutoff=0.70)
            if close:
                clean_target = close[0]

        if clean_target in protocol_apps:
            try:
                os.startfile(protocol_apps[clean_target])
                return ToolResult(
                    success=True,
                    tool_name="desktop.launch_app",
                    message=f"Launched application '{name_or_path}'.",
                    data={
                        "app_name": name_or_path,
                        "executable": protocol_apps[clean_target],
                        "command": protocol_apps[clean_target],
                    },
                    verified=True,
                )
            except Exception:
                pass  # Fall through to executable search

        # 2. Check Windows Registry App Paths (e.g. Chrome, Firefox, Edge, etc.)
        app_exe = self._find_app_path(clean_target)
        executable = app_exe or self.KNOWN_APPS.get(clean_target, name_or_path.strip())

        try:
            if executable.startswith(("ms-settings:", "whatsapp:", "msteams:", "ms-windows-store:", "mailto:")):
                os.startfile(executable)
                cmd_str = executable
            else:
                cmd = [executable]
                if args:
                    cmd.extend(args)
                try:
                    subprocess.Popen(
                        cmd,
                        shell=True,
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                except Exception:
                    os.startfile(executable)
                cmd_str = " ".join(cmd)

            return ToolResult(
                success=True,
                tool_name="desktop.launch_app",
                message=f"Launched application '{name_or_path}'.",
                data={
                    "app_name": name_or_path,
                    "executable": executable,
                    "command": cmd_str,
                },
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="desktop.launch_app",
                error=f"Failed to launch '{name_or_path}': {error}",
            )

    def list_apps(self) -> ToolResult:
        """List all visible top-level windows and their processes."""
        if not HAS_WIN32:
            return ToolResult(
                success=False,
                tool_name="desktop.list_apps",
                error="Windows API (pywin32) is not available in this environment.",
            )

        windows: list[dict[str, Any]] = []

        def enum_handler(hwnd: int, _: Any) -> bool:
            if win32gui.IsWindowVisible(hwnd):
                title = win32gui.GetWindowText(hwnd).strip()
                if title:
                    _, pid = win32process.GetWindowThreadProcessId(hwnd)
                    windows.append({
                        "hwnd": hwnd,
                        "title": title,
                        "pid": pid,
                    })
            return True

        try:
            win32gui.EnumWindows(enum_handler, None)
            return ToolResult(
                success=True,
                tool_name="desktop.list_apps",
                message=f"Found {len(windows)} visible application windows.",
                data={"windows": windows, "count": len(windows)},
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="desktop.list_apps",
                error=f"Failed to list windows: {error}",
            )

    def find_window(self, target: str) -> tuple[int, str] | None:
        """Find the best matching window handle and title for a target string, supporting fuzzy and typo matching."""
        if not HAS_WIN32:
            return None

        clean = target.strip().lower()
        if not clean:
            return None

        all_windows: list[tuple[int, str]] = []

        def enum_handler(hwnd: int, _: Any) -> bool:
            if win32gui.IsWindowVisible(hwnd):
                title = win32gui.GetWindowText(hwnd).strip()
                if title:
                    all_windows.append((hwnd, title))
            return True

        try:
            win32gui.EnumWindows(enum_handler, None)
        except Exception:
            return None

        if not all_windows:
            return None

        # 1. Exact substring match
        exact = [(hwnd, title) for hwnd, title in all_windows if clean in title.lower()]
        if exact:
            exact.sort(key=lambda item: len(item[1]))
            return exact[0]

        # 2. Known target aliases and common typo corrections (e.g. googel -> google)
        known_targets = (
            "google", "chrome", "chromium", "whatsapp", "youtube",
            "notepad", "calculator", "paint", "explorer", "terminal",
            "powershell", "spotify", "discord", "slack", "teams",
            "firefox", "edge", "settings", "vlc", "steam",
        )
        close_targets = difflib.get_close_matches(clean, known_targets, n=1, cutoff=0.70)
        if close_targets:
            canonical = close_targets[0]
            canonical_matches = [
                (hwnd, title) for hwnd, title in all_windows
                if canonical in title.lower()
            ]
            if canonical_matches:
                canonical_matches.sort(key=lambda item: len(item[1]))
                return canonical_matches[0]
            if canonical == "chrome":
                chromium_matches = [
                    (hwnd, title) for hwnd, title in all_windows
                    if "chromium" in title.lower()
                ]
                if chromium_matches:
                    chromium_matches.sort(key=lambda item: len(item[1]))
                    return chromium_matches[0]

        # 3. Word-level similarity against window title tokens
        fuzzy_scored: list[tuple[float, int, int, str]] = []
        for hwnd, title in all_windows:
            title_lower = title.lower()
            tokens = re.findall(r"[a-zA-Z0-9]+", title_lower)
            if not tokens:
                continue

            best_ratio = max(
                (difflib.SequenceMatcher(None, clean, t).ratio() for t in tokens),
                default=0.0,
            )

            token_prefix_match = any(
                len(clean) >= 4 and (t.startswith(clean) or clean.startswith(t))
                for t in tokens
            )

            effective_score = best_ratio
            if token_prefix_match and effective_score < 0.8:
                effective_score = max(effective_score, 0.8)

            if effective_score >= 0.70:
                fuzzy_scored.append((effective_score, len(title), hwnd, title))

        if fuzzy_scored:
            fuzzy_scored.sort(key=lambda item: (-item[0], item[1]))
            return (fuzzy_scored[0][2], fuzzy_scored[0][3])

        # 4. Whole-title similarity if target is a longer phrase
        if len(clean) >= 4:
            for hwnd, title in all_windows:
                ratio = difflib.SequenceMatcher(None, clean, title.lower()).ratio()
                if ratio >= 0.65:
                    fuzzy_scored.append((ratio, len(title), hwnd, title))

            if fuzzy_scored:
                fuzzy_scored.sort(key=lambda item: (-item[0], item[1]))
                return (fuzzy_scored[0][2], fuzzy_scored[0][3])

        return None

    def switch_app(self, target: str) -> ToolResult:
        """Bring a matching application window to the foreground."""
        if not HAS_WIN32:
            return ToolResult(
                success=False,
                tool_name="desktop.switch_app",
                error="Windows API (pywin32) is not available in this environment.",
            )

        found = self.find_window(target)
        if not found:
            return ToolResult(
                success=False,
                tool_name="desktop.switch_app",
                error=f"No open window found matching '{target}'.",
            )

        hwnd, title = found
        try:
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)

            win32gui.SetForegroundWindow(hwnd)

            return ToolResult(
                success=True,
                tool_name="desktop.switch_app",
                message=f"Switched to application: {title}",
                data={"hwnd": hwnd, "title": title},
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="desktop.switch_app",
                error=f"Could not switch to window '{title}': {error}",
            )

    def close_app(self, target: str, force: bool = False) -> ToolResult:
        """Close an application window gracefully or force terminate its process."""
        if not HAS_WIN32:
            return ToolResult(
                success=False,
                tool_name="desktop.close_app",
                error="Windows API (pywin32) is not available in this environment.",
            )

        found = self.find_window(target)
        if not found:
            return ToolResult(
                success=False,
                tool_name="desktop.close_app",
                error=f"No open window found matching '{target}'.",
            )

        hwnd, title = found
        try:
            if force:
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                subprocess.run(["taskkill", "/F", "/PID", str(pid)], check=True, capture_output=True)
                msg = f"Force terminated process for '{title}' (PID {pid})."
            else:
                win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
                msg = f"Closed window '{title}'."

            return ToolResult(
                success=True,
                tool_name="desktop.close_app",
                message=msg,
                data={"hwnd": hwnd, "title": title, "force": force},
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="desktop.close_app",
                error=f"Failed to close window '{title}': {error}",
            )

    def set_window_state(self, target: str, state: str = "restore") -> ToolResult:
        """Change window state: 'minimize', 'maximize', or 'restore'."""
        if not HAS_WIN32:
            return ToolResult(
                success=False,
                tool_name="desktop.window_state",
                error="Windows API (pywin32) is not available in this environment.",
            )

        found = self.find_window(target)
        if not found:
            return ToolResult(
                success=False,
                tool_name="desktop.window_state",
                error=f"No open window found matching '{target}'.",
            )

        hwnd, title = found
        state_map = {
            "minimize": win32con.SW_MINIMIZE,
            "min": win32con.SW_MINIMIZE,
            "maximize": win32con.SW_MAXIMIZE,
            "max": win32con.SW_MAXIMIZE,
            "restore": win32con.SW_RESTORE,
        }

        cmd = state_map.get(state.strip().lower())
        if cmd is None:
            return ToolResult(
                success=False,
                tool_name="desktop.window_state",
                error=f"Invalid window state '{state}'. Choose from: minimize, maximize, restore.",
            )

        try:
            win32gui.ShowWindow(hwnd, cmd)
            return ToolResult(
                success=True,
                tool_name="desktop.window_state",
                message=f"Set window '{title}' state to '{state}'.",
                data={"hwnd": hwnd, "title": title, "state": state},
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="desktop.window_state",
                error=f"Failed to set window state: {error}",
            )

    # -------------------------------------------------------------------------
    # Keyboard Input
    # -------------------------------------------------------------------------

    def press_hotkey(self, keys: str | list[str]) -> ToolResult:
        """Simulate a hotkey combination (e.g. 'ctrl+c', 'alt+tab', 'enter')."""
        if self._user32 is None:
            return ToolResult(
                success=False,
                tool_name="desktop.press_hotkey",
                error="Windows user32 library is not available.",
            )

        if isinstance(keys, str):
            key_tokens = [k.strip().lower() for k in re.split(r"[+\-\s]+", keys.strip()) if k.strip()]
        else:
            key_tokens = [str(k).strip().lower() for k in keys if str(k).strip()]

        if not key_tokens:
            return ToolResult(
                success=False,
                tool_name="desktop.press_hotkey",
                error="Key combination cannot be empty.",
            )

        vk_list: list[int] = []
        for key in key_tokens:
            if key in VK_CODES:
                vk_list.append(VK_CODES[key])
            elif len(key) == 1 and key.isalnum():
                vk_list.append(ord(key.upper()))
            else:
                return ToolResult(
                    success=False,
                    tool_name="desktop.press_hotkey",
                    error=f"Unknown key: '{key}'",
                )

        try:
            # Press all keys in order
            for vk in vk_list:
                self._user32.keybd_event(vk, 0, 0, 0)
            time.sleep(0.05)
            # Release all keys in reverse order
            for vk in reversed(vk_list):
                self._user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)

            return ToolResult(
                success=True,
                tool_name="desktop.press_hotkey",
                message=f"Pressed hotkey: {'+'.join(key_tokens)}",
                data={"keys": key_tokens},
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="desktop.press_hotkey",
                error=f"Failed to send hotkey: {error}",
            )

    def type_text(self, text: str) -> ToolResult:
        """Type Unicode text into the currently active window."""
        if self._user32 is None:
            return ToolResult(
                success=False,
                tool_name="desktop.type_text",
                error="Windows user32 library is not available.",
            )

        if not text:
            return ToolResult(
                success=False,
                tool_name="desktop.type_text",
                error="Text cannot be empty.",
            )

        try:
            for char in text:
                code_point = ord(char)
                # Send key down
                inp_down = INPUT(type=INPUT_KEYBOARD)
                inp_down.ki = KEYBDINPUT(wVk=0, wScan=code_point, dwFlags=KEYEVENTF_UNICODE, time=0, dwExtraInfo=None)
                self._user32.SendInput(1, ctypes.byref(inp_down), ctypes.sizeof(INPUT))

                # Send key up
                inp_up = INPUT(type=INPUT_KEYBOARD)
                inp_up.ki = KEYBDINPUT(wVk=0, wScan=code_point, dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, time=0, dwExtraInfo=None)
                self._user32.SendInput(1, ctypes.byref(inp_up), ctypes.sizeof(INPUT))
                time.sleep(0.01)

            return ToolResult(
                success=True,
                tool_name="desktop.type_text",
                message=f"Typed {len(text)} characters.",
                data={"char_count": len(text)},
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="desktop.type_text",
                error=f"Failed to type text: {error}",
            )

    # -------------------------------------------------------------------------
    # Mouse Input
    # -------------------------------------------------------------------------

    def get_mouse_position(self) -> tuple[int, int]:
        """Return current mouse cursor position (x, y)."""
        if self._user32 is None:
            return (0, 0)
        pt = wintypes.POINT()
        self._user32.GetCursorPos(ctypes.byref(pt))
        return (pt.x, pt.y)

    def mouse_move(self, x: int, y: int) -> ToolResult:
        """Move mouse cursor to coordinates (x, y)."""
        if self._user32 is None:
            return ToolResult(
                success=False,
                tool_name="desktop.mouse_move",
                error="Windows user32 library is not available.",
            )

        try:
            self._user32.SetCursorPos(int(x), int(y))
            return ToolResult(
                success=True,
                tool_name="desktop.mouse_move",
                message=f"Moved mouse cursor to ({x}, {y}).",
                data={"x": x, "y": y},
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="desktop.mouse_move",
                error=f"Failed to move mouse: {error}",
            )

    def mouse_click(
        self,
        x: int | None = None,
        y: int | None = None,
        button: str = "left",
        clicks: int = 1,
    ) -> ToolResult:
        """Click mouse at optional coordinates (x, y)."""
        if self._user32 is None:
            return ToolResult(
                success=False,
                tool_name="desktop.mouse_click",
                error="Windows user32 library is not available.",
            )

        try:
            if x is not None and y is not None:
                self._user32.SetCursorPos(int(x), int(y))
                time.sleep(0.02)

            curr_x, curr_y = self.get_mouse_position()

            btn = button.strip().lower()
            if btn == "right":
                down_flag, up_flag = MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP
            elif btn == "middle":
                down_flag, up_flag = MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP
            else:
                down_flag, up_flag = MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP

            for _ in range(max(1, clicks)):
                self._user32.mouse_event(down_flag, 0, 0, 0, 0)
                time.sleep(0.02)
                self._user32.mouse_event(up_flag, 0, 0, 0, 0)
                time.sleep(0.05)

            return ToolResult(
                success=True,
                tool_name="desktop.mouse_click",
                message=f"Mouse {button}-clicked ({clicks}x) at ({curr_x}, {curr_y}).",
                data={"x": curr_x, "y": curr_y, "button": button, "clicks": clicks},
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name="desktop.mouse_click",
                error=f"Failed to click mouse: {error}",
            )

