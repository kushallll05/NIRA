"""Unit tests for NIRA desktop automation tools."""

from unittest.mock import MagicMock, patch

import pytest

from autonomy.action_resolver import ActionResolver
from autonomy.planning import PlanStep, PlanningEngine
from autonomy.goals import Goal
from cognition.tool_selector import ToolSelector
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
from tools.registry import ToolRegistry


@pytest.fixture
def desktop_controller():
    return DesktopController()


@pytest.fixture
def desktop_registry(desktop_controller):
    reg = ToolRegistry()
    reg.register(DesktopLaunchAppTool(desktop_controller))
    reg.register(DesktopSwitchAppTool(desktop_controller))
    reg.register(DesktopCloseAppTool(desktop_controller))
    reg.register(DesktopListAppsTool(desktop_controller))
    reg.register(DesktopWindowStateTool(desktop_controller))
    reg.register(DesktopPressHotkeyTool(desktop_controller))
    reg.register(DesktopTypeTextTool(desktop_controller))
    reg.register(DesktopMouseClickTool(desktop_controller))
    reg.register(DesktopMouseMoveTool(desktop_controller))
    return reg


def test_launch_app_known_app(desktop_controller):
    with patch("subprocess.Popen") as mock_popen:
        res = desktop_controller.launch_app("notepad")
        assert res.success is True
        assert res.tool_name == "desktop.launch_app"
        assert "notepad.exe" in res.data["executable"]
        mock_popen.assert_called_once()


def test_launch_app_empty(desktop_controller):
    res = desktop_controller.launch_app("")
    assert res.success is False
    assert "cannot be empty" in res.error


def test_list_apps(desktop_controller):
    with patch("tools.desktop.controller.win32gui.EnumWindows") as mock_enum:
        def fake_enum(cb, _):
            with patch("tools.desktop.controller.win32gui.IsWindowVisible", return_value=True), \
                 patch("tools.desktop.controller.win32gui.GetWindowText", return_value="Untitled - Notepad"), \
                 patch("tools.desktop.controller.win32process.GetWindowThreadProcessId", return_value=(0, 1234)):
                cb(1001, None)
        mock_enum.side_effect = fake_enum

        res = desktop_controller.list_apps()
        assert res.success is True
        assert res.data["count"] == 1
        assert res.data["windows"][0]["title"] == "Untitled - Notepad"
        assert res.data["windows"][0]["pid"] == 1234


def test_switch_app_found(desktop_controller):
    with patch.object(desktop_controller, "find_window", return_value=(1001, "Notepad")), \
         patch("tools.desktop.controller.win32gui.IsIconic", return_value=True), \
         patch("tools.desktop.controller.win32gui.ShowWindow") as mock_show, \
         patch("tools.desktop.controller.win32gui.SetForegroundWindow") as mock_fg:
        res = desktop_controller.switch_app("notepad")
        assert res.success is True
        assert "Notepad" in res.message
        mock_show.assert_called_once()
        mock_fg.assert_called_once_with(1001)


def test_switch_app_not_found(desktop_controller):
    with patch.object(desktop_controller, "find_window", return_value=None):
        res = desktop_controller.switch_app("nonexistent_app_xyz")
        assert res.success is False
        assert "No open window found" in res.error


def test_close_app_graceful(desktop_controller):
    with patch.object(desktop_controller, "find_window", return_value=(1001, "Notepad")), \
         patch("tools.desktop.controller.win32gui.PostMessage") as mock_post:
        res = desktop_controller.close_app("notepad", force=False)
        assert res.success is True
        mock_post.assert_called_once()


def test_set_window_state(desktop_controller):
    with patch.object(desktop_controller, "find_window", return_value=(1001, "Notepad")), \
         patch("tools.desktop.controller.win32gui.ShowWindow") as mock_show:
        res = desktop_controller.set_window_state("notepad", "minimize")
        assert res.success is True
        mock_show.assert_called_once()


def test_press_hotkey(desktop_controller):
    with patch.object(desktop_controller._user32, "keybd_event") as mock_keybd:
        res = desktop_controller.press_hotkey("ctrl+c")
        assert res.success is True
        assert res.data["keys"] == ["ctrl", "c"]
        # Called at least down and up for both keys
        assert mock_keybd.call_count >= 4


def test_mouse_move_and_click(desktop_controller):
    with patch.object(desktop_controller._user32, "SetCursorPos") as mock_setpos, \
         patch.object(desktop_controller._user32, "mouse_event") as mock_mouse:
        res_move = desktop_controller.mouse_move(500, 300)
        assert res_move.success is True
        mock_setpos.assert_called_with(500, 300)

        res_click = desktop_controller.mouse_click(500, 300, button="left")
        assert res_click.success is True
        assert mock_mouse.call_count >= 2


def test_desktop_tools_execution(desktop_registry):
    launch_tool = desktop_registry.get("desktop.launch_app")
    with patch("subprocess.Popen"):
        res = launch_tool.execute({"app_name": "calc"})
        assert res.success is True

    list_tool = desktop_registry.get("desktop.list_apps")
    with patch("tools.desktop.controller.win32gui.EnumWindows"):
        res = list_tool.execute({})
        assert res.success is True


def test_action_resolver_desktop_commands(desktop_registry):
    resolver = ActionResolver(registry=desktop_registry)

    # Launch app
    res = resolver.resolve(PlanStep(description="open notepad"))
    assert res.success is True
    assert res.action.tool_name == "desktop.launch_app"
    assert res.action.arguments["app_name"] == "notepad"

    # Close app
    res = resolver.resolve(PlanStep(description="close notepad"))
    assert res.success is True
    assert res.action.tool_name == "desktop.close_app"
    assert res.action.arguments["target"] == "notepad"

    # List apps
    res = resolver.resolve(PlanStep(description="list apps"))
    assert res.success is True
    assert res.action.tool_name == "desktop.list_apps"

    # Window state
    res = resolver.resolve(PlanStep(description="minimize notepad"))
    assert res.success is True
    assert res.action.tool_name == "desktop.window_state"
    assert res.action.arguments["state"] == "minimize"


def test_tool_selector_desktop_commands(desktop_registry):
    selector = ToolSelector(model=None, registry=desktop_registry)

    sel = selector.select("open calculator")
    assert sel.success is True
    assert sel.action.tool_name == "desktop.launch_app"
    assert sel.action.arguments["app_name"] == "calculator"

    sel = selector.select("close calculator")
    assert sel.success is True
    assert sel.action.tool_name == "desktop.close_app"


def test_planning_engine_desktop_goal():
    engine = PlanningEngine(model=None)
    goal = Goal(title="Open notepad")
    plan = engine.create_plan(goal)
    assert len(plan.steps) == 1
    assert "notepad" in plan.steps[0].description.lower()


def test_find_window_fuzzy_matching(desktop_controller):
    fake_windows = [
        (101, "who is nrziyaa - Google Search - Google Chrome"),
        (102, "WhatsApp"),
        (103, "Untitled - Notepad"),
    ]

    def mock_enum(handler, _):
        for hwnd, title in fake_windows:
            with patch("tools.desktop.controller.win32gui.IsWindowVisible", return_value=True), \
                 patch("tools.desktop.controller.win32gui.GetWindowText", return_value=title):
                handler(hwnd, None)

    with patch("tools.desktop.controller.win32gui.EnumWindows", side_effect=mock_enum):
        # Exact match
        res_exact = desktop_controller.find_window("whatsapp")
        assert res_exact is not None
        assert res_exact[0] == 102

        # Typo "googel" matches Google Chrome window
        res_typo1 = desktop_controller.find_window("googel")
        assert res_typo1 is not None
        assert res_typo1[0] == 101

        # Typo "whatsap" matches WhatsApp window
        res_typo2 = desktop_controller.find_window("whatsap")
        assert res_typo2 is not None
        assert res_typo2[0] == 102

        # Typo "notpad" matches Notepad window
        res_typo3 = desktop_controller.find_window("notpad")
        assert res_typo3 is not None
        assert res_typo3[0] == 103


