"""Desktop tools for NIRA automation."""

from __future__ import annotations

from typing import Any

from tools.base import Tool
from tools.desktop.controller import DesktopController
from tools.result import ToolResult


class DesktopLaunchAppTool(Tool):
    name = "desktop.launch_app"
    description = "Launch a desktop application by name or executable path (e.g. 'notepad', 'calc', 'code')."
    risk_level = "controlled"

    argument_schema = {
        "app_name": "string",
    }
    optional_arguments = {
        "args",
    }

    def __init__(self, controller: DesktopController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        app_name = str(arguments.get("app_name") or arguments.get("name") or "").strip()
        if not app_name:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Application name is required.",
            )

        args = arguments.get("args")
        if isinstance(args, str):
            args = [args]
        elif not isinstance(args, list):
            args = None

        return self.controller.launch_app(app_name, args=args)


class DesktopSwitchAppTool(Tool):
    name = "desktop.switch_app"
    description = "Switch to an open desktop application window by title or name."
    risk_level = "controlled"

    argument_schema = {
        "target": "string",
    }
    optional_arguments = {
        "app_name",
    }

    def __init__(self, controller: DesktopController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        target = str(arguments.get("target") or arguments.get("app_name") or "").strip()
        if not target:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Target window name is required.",
            )
        return self.controller.switch_app(target)


class DesktopCloseAppTool(Tool):
    name = "desktop.close_app"
    description = "Close an open desktop application window."
    risk_level = "sensitive"

    argument_schema = {
        "target": "string",
    }
    optional_arguments = {
        "force",
    }

    def __init__(self, controller: DesktopController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        target = str(arguments.get("target") or arguments.get("app_name") or "").strip()
        if not target:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Target application name is required.",
            )
        force = bool(arguments.get("force", False))
        return self.controller.close_app(target, force=force)


class DesktopListAppsTool(Tool):
    name = "desktop.list_apps"
    description = "List all currently visible open desktop application windows."
    risk_level = "safe"

    argument_schema = {}

    def __init__(self, controller: DesktopController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        return self.controller.list_apps()


class DesktopWindowStateTool(Tool):
    name = "desktop.window_state"
    description = "Change window state: 'minimize', 'maximize', or 'restore'."
    risk_level = "controlled"

    argument_schema = {
        "target": "string",
        "state": "string",
    }

    def __init__(self, controller: DesktopController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        target = str(arguments.get("target") or arguments.get("app_name") or "").strip()
        state = str(arguments.get("state") or "restore").strip().lower()

        if not target:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Target window name is required.",
            )

        return self.controller.set_window_state(target, state=state)


class DesktopPressHotkeyTool(Tool):
    name = "desktop.press_hotkey"
    description = "Press a keyboard shortcut or key combination (e.g. 'ctrl+c', 'alt+tab', 'enter')."
    risk_level = "controlled"

    argument_schema = {
        "keys": "string",
    }

    def __init__(self, controller: DesktopController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        keys = arguments.get("keys")
        if not keys:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Key combination is required.",
            )
        return self.controller.press_hotkey(keys)


class DesktopTypeTextTool(Tool):
    name = "desktop.type_text"
    description = "Type text into the active desktop window."
    risk_level = "controlled"

    argument_schema = {
        "text": "string",
    }

    def __init__(self, controller: DesktopController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        text = str(arguments.get("text", ""))
        if not text:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Text is required.",
            )
        return self.controller.type_text(text)


class DesktopMouseClickTool(Tool):
    name = "desktop.mouse_click"
    description = "Click the mouse at current or specified screen coordinates."
    risk_level = "controlled"

    argument_schema = {}
    optional_arguments = {
        "x",
        "y",
        "button",
        "clicks",
    }

    def __init__(self, controller: DesktopController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        x = arguments.get("x")
        y = arguments.get("y")
        button = str(arguments.get("button", "left"))
        clicks = int(arguments.get("clicks", 1))

        return self.controller.mouse_click(
            x=int(x) if x is not None else None,
            y=int(y) if y is not None else None,
            button=button,
            clicks=clicks,
        )


class DesktopMouseMoveTool(Tool):
    name = "desktop.mouse_move"
    description = "Move mouse cursor to screen coordinates (x, y)."
    risk_level = "controlled"

    argument_schema = {
        "x": "integer",
        "y": "integer",
    }

    def __init__(self, controller: DesktopController) -> None:
        self.controller = controller

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        try:
            x = int(arguments.get("x", 0))
            y = int(arguments.get("y", 0))
        except (ValueError, TypeError):
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Coordinates x and y must be integers.",
            )

        return self.controller.mouse_move(x, y)

