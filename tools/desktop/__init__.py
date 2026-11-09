"""Desktop tools and controller for NIRA."""

from tools.desktop.controller import DesktopController
from tools.desktop.desktop_tools import (
    DesktopCloseAppTool,
    DesktopLaunchAppTool,
    DesktopListAppsTool,
    DesktopMouseClickTool,
    DesktopMouseMoveTool,
    DesktopPressHotkeyTool,
    DesktopSwitchAppTool,
    DesktopTypeTextTool,
    DesktopWindowStateTool,
)

__all__ = [
    "DesktopController",
    "DesktopLaunchAppTool",
    "DesktopSwitchAppTool",
    "DesktopCloseAppTool",
    "DesktopListAppsTool",
    "DesktopWindowStateTool",
    "DesktopPressHotkeyTool",
    "DesktopTypeTextTool",
    "DesktopMouseClickTool",
    "DesktopMouseMoveTool",
]

