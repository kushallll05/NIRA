from typing import Any

from autonomy.action_resolver import ActionResolver
from autonomy.planning import PlanStep
from tools.base import Tool
from tools.registry import ToolRegistry
from tools.result import ToolResult
from tools.action import Action

from cognition.tool_selector import ToolSelection

class FakeBrowserOpenTool(Tool):
    name = "browser.open"

    def execute(
        self,
        arguments: dict[str, Any],
    ) -> ToolResult:
        return ToolResult(
            success=True,
            tool_name=self.name,
            verified=True,
        )


class FakeBrowserSearchTool(Tool):
    name = "browser.search"

    def execute(
        self,
        arguments: dict[str, Any],
    ) -> ToolResult:
        return ToolResult(
            success=True,
            tool_name=self.name,
            verified=True,
            data={
                "query": arguments["query"],
            },
        )


def create_registry() -> ToolRegistry:
    registry = ToolRegistry()

    registry.register(FakeBrowserOpenTool())
    registry.register(FakeBrowserSearchTool())

    return registry


def test_resolver_resolves_browser_open() -> None:
    resolver = ActionResolver(create_registry())

    step = PlanStep(
        description="Open the browser",
    )

    result = resolver.resolve(step)

    assert result.success
    assert result.action is not None
    assert result.action.tool_name == "browser.open"
    assert result.action is step.action


def test_resolver_resolves_browser_search() -> None:
    resolver = ActionResolver(create_registry())

    step = PlanStep(
        description="Search for F1 highlights",
    )

    result = resolver.resolve(step)

    assert result.success
    assert result.action is not None
    assert result.action.tool_name == "browser.search"
    assert result.action.arguments["query"] == "F1 highlights"


def test_resolver_rejects_unknown_action() -> None:
    resolver = ActionResolver(create_registry())

    step = PlanStep(
        description="Do something completely unknown",
    )

    result = resolver.resolve(step)

    assert not result.success
    assert result.action is None
    assert result.error is not None


def test_resolver_rejects_unregistered_tool() -> None:
    registry = ToolRegistry()
    resolver = ActionResolver(registry)

    step = PlanStep(
        description="Open the browser",
    )

    result = resolver.resolve(step)

    assert not result.success
    assert result.action is None
    assert "not registered" in result.error


def test_resolver_rejects_empty_step() -> None:
    resolver = ActionResolver(create_registry())

    step = PlanStep(
        description="   ",
    )

    result = resolver.resolve(step)

    assert not result.success
    assert result.action is None

def test_action_resolver_uses_tool_selector():
    class FakeSelector:
        def select(self, instruction):
            return ToolSelection(
                success=True,
                action=Action(
                    tool_name="browser.open",
                    description=instruction,
                ),
            )
    registry = ToolRegistry()
    selector = FakeSelector()
    resolver = ActionResolver(
        registry=registry,
        tool_selector=selector,
    )

    step = PlanStep(description="Open the browser")

    result = resolver.resolve(step)

    assert result.success is True
    assert result.action is not None
    assert result.action.tool_name == "browser.open"
    assert step.action is result.action    

def test_action_resolver_uses_tool_selector() -> None:
    class FakeSelector:
        def select(self, instruction: str) -> ToolSelection:
            return ToolSelection(
                success=True,
                action=Action(
                    tool_name="browser.open",
                    description=instruction,
                ),
            )

    resolver = ActionResolver(
        create_registry(),
        tool_selector=FakeSelector(),
    )

    step = PlanStep(
        description="Open the browser",
    )

    result = resolver.resolve(step)

    assert result.success
    assert result.action is not None
    assert result.action.tool_name == "browser.open"
    assert result.action is step.action


def test_action_resolver_resolves_select_youtube_in_browser_navigation() -> None:
    resolver = ActionResolver(create_registry())
    step = PlanStep(description="Select 'YouTube' in browser navigation")
    result = resolver.resolve(step)

    assert result.success is True
    assert result.action is not None
    assert result.action.tool_name == "browser.open"
    assert result.action.arguments["url"] == "https://www.youtube.com/"


def test_action_resolver_resolves_google_navigation() -> None:
    resolver = ActionResolver(create_registry())
    step = PlanStep(description="Open Google")
    result = resolver.resolve(step)

    assert result.success is True
    assert result.action is not None
    assert result.action.tool_name == "browser.open"
    assert result.action.arguments["url"] == "https://www.google.com/"


def test_action_resolver_resolves_youtube_search() -> None:
    resolver = ActionResolver(create_registry())
    step = PlanStep(description="Search for Python tutorials on YouTube")
    result = resolver.resolve(step)

    assert result.success is True
    assert result.action is not None
    assert result.action.tool_name == "browser.open"
    assert "youtube.com/results" in result.action.arguments["url"]
    assert "Python+tutorials" in result.action.arguments["url"]


def test_action_resolver_handles_leading_punctuation() -> None:
    resolver = ActionResolver(create_registry())
    step = PlanStep(description="- Search for Python tutorials")
    result = resolver.resolve(step)

    assert result.success is True
    assert result.action is not None
    assert result.action.tool_name == "browser.search"
    assert result.action.arguments["query"] == "Python tutorials"


def test_action_resolver_resolves_youtube_search_variants() -> None:
    resolver = ActionResolver(create_registry())

    queries = [
        ("YouTube search lo-fi music", "lo-fi+music"),
        ("Search YouTube for cat videos", "cat+videos"),
        ("Search python on YouTube", "python"),
        ("Open YouTube search for jazz", "jazz"),
    ]

    for instruction, expected_param in queries:
        step = PlanStep(description=instruction)
        result = resolver.resolve(step)
        assert result.success is True
        assert result.action is not None
        assert result.action.tool_name == "browser.open"
        assert "youtube.com/results?search_query=" in result.action.arguments["url"]
        assert expected_param in result.action.arguments["url"]


def test_action_resolver_resolves_instagram_and_bare_domains() -> None:
    resolver = ActionResolver(create_registry())

    # 1. Open Instagram
    step = PlanStep(description="Open instagram")
    res = resolver.resolve(step)
    assert res.success is True
    assert res.action.tool_name == "browser.open"
    assert res.action.arguments["url"] == "https://www.instagram.com/"

    # 2. Bare domain: youtube.com
    step = PlanStep(description="youtube.com")
    res = resolver.resolve(step)
    assert res.success is True
    assert res.action.tool_name == "browser.open"
    assert res.action.arguments["url"] == "https://youtube.com"

    # 3. Bare domain: instagram.com
    step = PlanStep(description="instagram.com")
    res = resolver.resolve(step)
    assert res.success is True
    assert res.action.tool_name == "browser.open"
    assert res.action.arguments["url"] == "https://instagram.com"

    # 4. Enter in address bar
    step = PlanStep(description="Enter 'www.instagram.com' in the browser's address bar.")
    res = resolver.resolve(step)
    assert res.success is True
    assert res.action.tool_name == "browser.open"
    assert res.action.arguments["url"] == "https://www.instagram.com"


def test_action_resolver_resolves_search_bar_and_open_and_search() -> None:
    resolver = ActionResolver(create_registry())

    # 1. "open youtube and search python"
    step1 = PlanStep(description="open youtube and search python")
    res1 = resolver.resolve(step1)
    assert res1.success is True
    assert res1.action.tool_name == "browser.open"
    assert res1.action.arguments["url"] == "https://www.youtube.com/results?search_query=python"

    # 2. "In the YouTube search bar, type and press 'Python tutorial'"
    step2 = PlanStep(description="In the YouTube search bar, type and press 'Python tutorial'")
    res2 = resolver.resolve(step2)
    assert res2.success is True
    assert res2.action.tool_name == "browser.open"
    assert res2.action.arguments["url"] == "https://www.youtube.com/results?search_query=Python+tutorial"

    # 3. "Type 'python' in the search bar" -> resolves to browser.search
    step3 = PlanStep(description="Type 'python' in the search bar")
    res3 = resolver.resolve(step3)
    assert res3.success is True
    assert res3.action.tool_name == "browser.search"
    assert res3.action.arguments["query"] == "python"

    # 4. "find spiderman trailer in yotube"
    step4 = PlanStep(description="find spiderman trailer in yotube")
    res4 = resolver.resolve(step4)
    assert res4.success is True
    assert res4.action.tool_name == "browser.open"
    assert res4.action.arguments["url"] == "https://www.youtube.com/results?search_query=spiderman+trailer"

    # 5. "find spiderman trailer on youtube"
    step5 = PlanStep(description="find spiderman trailer on youtube")
    res5 = resolver.resolve(step5)
    assert res5.success is True
    assert res5.action.tool_name == "browser.open"
    assert res5.action.arguments["url"] == "https://www.youtube.com/results?search_query=spiderman+trailer"

    # 6. "open youtube for me" -> opens homepage, does NOT search for "for me"
    step6 = PlanStep(description="open youtube for me")
    res6 = resolver.resolve(step6)
    assert res6.success is True
    assert res6.action.tool_name == "browser.open"
    assert res6.action.arguments["url"] == "https://www.youtube.com/"

    # 7. "open instagram for me" -> opens homepage
    step7 = PlanStep(description="open instagram for me")
    res7 = resolver.resolve(step7)
    assert res7.success is True
    assert res7.action.tool_name == "browser.open"
    assert res7.action.arguments["url"] == "https://www.instagram.com/"

    # 8. "in youtube search animal" -> searches YouTube for animal
    step8 = PlanStep(description="in youtube search animal")
    res8 = resolver.resolve(step8)
    assert res8.success is True
    assert res8.action.tool_name == "browser.open"
    assert res8.action.arguments["url"] == "https://www.youtube.com/results?search_query=animal"


class FakeDesktopLaunchTool(Tool):
    name = "desktop.launch_app"

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        return ToolResult(
            success=True,
            tool_name=self.name,
            verified=True,
        )


def test_action_resolver_resolves_desktop_apps_and_google_search() -> None:
    registry = create_registry()
    registry.register(FakeDesktopLaunchTool())
    resolver = ActionResolver(registry)

    # WhatsApp
    res_wa1 = resolver.resolve(PlanStep(description="open whatsapp"))
    assert res_wa1.success is True
    assert res_wa1.action.tool_name == "desktop.launch_app"
    assert res_wa1.action.arguments["app_name"] == "whatsapp"

    res_wa2 = resolver.resolve(PlanStep(description="Open WhatsApp"))
    assert res_wa2.success is True
    assert res_wa2.action.tool_name == "desktop.launch_app"
    assert res_wa2.action.arguments["app_name"] == "whatsapp"

    # Chrome
    res_ch1 = resolver.resolve(PlanStep(description="open chrome"))
    assert res_ch1.success is True
    assert res_ch1.action.tool_name == "desktop.launch_app"
    assert res_ch1.action.arguments["app_name"] == "chrome"

    res_ch2 = resolver.resolve(PlanStep(description="Open Chrome"))
    assert res_ch2.success is True
    assert res_ch2.action.tool_name == "desktop.launch_app"
    assert res_ch2.action.arguments["app_name"] == "chrome"

    # Google Search variations
    res_g1 = resolver.resolve(PlanStep(description="Search Google for who is nazriya"))
    assert res_g1.success is True
    assert res_g1.action.tool_name == "browser.search"
    assert res_g1.action.arguments["query"] == "who is nazriya"
    assert res_g1.action.arguments["engine"] == "google"

    res_g2 = resolver.resolve(PlanStep(description="in google find who is nazriya"))
    assert res_g2.success is True
    assert res_g2.action.tool_name == "browser.search"
    assert res_g2.action.arguments["query"] == "who is nazriya"
    assert res_g2.action.arguments["engine"] == "google"

    res_g3 = resolver.resolve(PlanStep(description="search for who is nazriya in google"))
    assert res_g3.success is True
    assert res_g3.action.tool_name == "browser.search"
    assert res_g3.action.arguments["query"] == "who is nazriya"
    assert res_g3.action.arguments["engine"] == "google"

    # General search
    res_s = resolver.resolve(PlanStep(description="search animal movie trailer"))
    assert res_s.success is True
    assert res_s.action.tool_name == "browser.search"
    assert res_s.action.arguments["query"] == "animal movie trailer"


def test_action_resolver_resolves_typos_for_apps_and_sites() -> None:
    registry = create_registry()
    registry.register(FakeDesktopLaunchTool())

    class FakeDesktopCloseTool(Tool):
        name = "desktop.close_app"
        def execute(self, arguments: dict[str, Any]) -> ToolResult:
            return ToolResult(success=True, tool_name=self.name, verified=True)

    registry.register(FakeDesktopCloseTool())
    resolver = ActionResolver(registry)

    # Typo close googel -> desktop.close_app(target="google")
    res_cg = resolver.resolve(PlanStep(description="close googel"))
    assert res_cg.success is True
    assert res_cg.action.tool_name == "desktop.close_app"
    assert res_cg.action.arguments["target"] == "google"

    # Typo close whatsap -> desktop.close_app(target="whatsapp")
    res_cw = resolver.resolve(PlanStep(description="close whatsap"))
    assert res_cw.success is True
    assert res_cw.action.tool_name == "desktop.close_app"
    assert res_cw.action.arguments["target"] == "whatsapp"

    # Typo open googel -> browser.open(google.com)
    res_og = resolver.resolve(PlanStep(description="open googel"))
    assert res_og.success is True
    assert res_og.action.tool_name == "browser.open"
    assert "google.com" in res_og.action.arguments["url"]

    # Typo open whatsap -> desktop.launch_app(whatsapp)
    res_ow = resolver.resolve(PlanStep(description="open whatsap"))
    assert res_ow.success is True
    assert res_ow.action.tool_name == "desktop.launch_app"
    assert res_ow.action.arguments["app_name"] == "whatsapp"

    # Typo in search: in googel search python
    res_sg = resolver.resolve(PlanStep(description="in googel search python"))
    assert res_sg.success is True
    assert res_sg.action.tool_name == "browser.search"
    assert res_sg.action.arguments["query"] == "python"
    assert res_sg.action.arguments["engine"] == "google"


def test_action_resolver_resolves_web_research_and_flexible_web_steps() -> None:
    registry = create_registry()

    class FakeWebResearchTool(Tool):
        name = "learning.web_research"
        argument_schema = {"topic": "string"}
        def execute(self, arguments: dict[str, Any]) -> ToolResult:
            return ToolResult(success=True, tool_name=self.name, data={"summary": "test", "sources": []})

    registry.register(FakeWebResearchTool())
    resolver = ActionResolver(registry)

    # 1. Direct research step
    res1 = resolver.resolve(PlanStep(description="Research how quantum computers work"))
    assert res1.success is True
    assert res1.action.tool_name == "learning.web_research"
    assert res1.action.arguments["topic"] == "how quantum computers work"

    # 2. Find sources step
    res2 = resolver.resolve(PlanStep(description="Find three reliable sources explaining how quantum computers work"))
    assert res2.success is True
    assert res2.action.tool_name == "learning.web_research"
    assert "quantum computers" in res2.action.arguments["topic"]

    # 3. Visit official website of IBM
    res3 = resolver.resolve(PlanStep(description="Visit the official website of IBM, a leading provider of quantum computing technology."))
    assert res3.success is True
    assert res3.action.tool_name == "browser.open"
    assert "ibm.com" in res3.action.arguments["url"]

    # 4. Explore quantum computing section on Google AI Hub
    res4 = resolver.resolve(PlanStep(description="Explore the Quantum Computing section on the website of Google's AI Hub for insights."))
    assert res4.success is True
    assert res4.action.tool_name in ("learning.web_research", "browser.search")

    # 5. Visit latest AI news
    res5 = resolver.resolve(PlanStep(description="Visit the latest AI news from top tech websites like TechCrunch and Wired, as they often have the most recent developments and updates."))
    assert res5.success is True
    assert res5.action.tool_name in ("learning.web_research", "browser.search")


def test_action_resolver_resolves_duckduckgo_and_bing() -> None:
    registry = create_registry()
    resolver = ActionResolver(registry)

    # DuckDuckGo
    res_ddg = resolver.resolve(PlanStep(description="search duckduckgo for quantum computing"))
    assert res_ddg.success is True
    assert res_ddg.action.tool_name == "browser.search"
    assert res_ddg.action.arguments["engine"] == "duckduckgo"
    assert "quantum computing" in res_ddg.action.arguments["query"]

    # Bing
    res_bing = resolver.resolve(PlanStep(description="search bing for nvidia rtx 5090"))
    assert res_bing.success is True
    assert res_bing.action.tool_name == "browser.search"
    assert res_bing.action.arguments["engine"] == "bing"
    assert "nvidia rtx 5090" in res_bing.action.arguments["query"]


def test_action_resolver_resolves_scrape_and_check_online() -> None:
    registry = create_registry()

    class FakeWebResearchTool(Tool):
        name = "learning.web_research"
        description = "Research a topic on the web."
        risk_level = "safe"
        argument_schema = {"topic": "string"}
        def execute(self, arguments):
            pass

    registry.register(FakeWebResearchTool())
    resolver = ActionResolver(registry)

    # 1. Check online and scrape
    res1 = resolver.resolve(PlanStep(description="Check online and scrape more information about NVIDIA case"))
    assert res1.success is True
    assert res1.action.tool_name == "learning.web_research"
    assert "nvidia case" in res1.action.arguments["topic"].lower()

    # 2. Scrape more information
    res2 = resolver.resolve(PlanStep(description="Scrape more information about the defendant"))
    assert res2.success is True
    assert res2.action.tool_name == "learning.web_research"
    assert "defendant" in res2.action.arguments["topic"].lower()

    # 3. Search for more information about nivida guy (prefers web_research over browser.search)
    res3 = resolver.resolve(PlanStep(description="Search for more information about Nivida guy"))
    assert res3.success is True
    assert res3.action.tool_name == "learning.web_research"
    assert res3.action.arguments["topic"] == "nvidia guy"

    # 4. Search the web for more information about nivida guy
    res4 = resolver.resolve(PlanStep(description="Search the web for more information about Nivida guy"))
    assert res4.success is True
    assert res4.action.tool_name == "learning.web_research"
    assert res4.action.arguments["topic"] == "nvidia guy"






