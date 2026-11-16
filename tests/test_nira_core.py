from core.nira import NiraCore
from cognition.model import LanguageModel


class FakeModel(LanguageModel):
    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
    ) -> str:
        return (
            '{"steps": ['
            '"Understand the task", '
            '"Implement the solution", '
            '"Test the solution"'
            ']}'
        )


def test_nira_core_connects_planning_to_runtime() -> None:
    model = FakeModel()
    nira = NiraCore(model=model)

    goal = nira.runtime.goals.add_goal(
        title="Build Nira feature",
        priority=9,
    )

    result = nira.runtime.internal_loop.run_cycle()

    assert result.work_available
    assert result.action_needed
    assert result.plan_created
    assert result.plan is not None
    assert result.plan.goal_id == goal.goal_id
    assert goal.active_plan is result.plan
    assert len(result.plan.steps) == 3


def test_nira_core_chat_pipeline(tmp_path) -> None:
    from memory.store import MemoryStore

    class ChatModel(LanguageModel):
        def generate(self, prompt: str, system_prompt: str | None = None) -> str:
            return "Hello Kushal, I am Nira."

    db_path = tmp_path / "test_chat_memory.db"
    store = MemoryStore(database_path=str(db_path))
    model = ChatModel()

    nira = NiraCore(model=model, memory_store=store)

    events_received = []
    nira.events.subscribe(
        "conversation.user_message",
        lambda e: events_received.append(e.name),
    )
    nira.events.subscribe(
        "conversation.assistant_message",
        lambda e: events_received.append(e.name),
    )

    response = nira.chat("My name is Kushal.")

    assert response == "Hello Kushal, I am Nira."
    assert len(nira.conversation.get_messages()) == 2
    assert "conversation.user_message" in events_received
    assert "conversation.assistant_message" in events_received

    # Verify memory formation triggered
    memories = nira.memory.search("Kushal")
    assert len(memories) > 0
    assert "Kushal" in memories[0].content


def test_nira_core_add_goal() -> None:
    model = FakeModel()
    nira = NiraCore(model=model)

    goal = nira.add_goal(title="Test Goal", priority=8)

    assert goal.title == "Test Goal"
    assert goal.priority == 8
    assert nira.runtime.goals.get_goal(goal.goal_id) is goal


def test_nira_core_chat_non_blocking(tmp_path) -> None:
    from memory.store import MemoryStore

    class ChatModel(LanguageModel):
        def generate(self, prompt: str, system_prompt: str | None = None) -> str:
            return "Opening YouTube for you."

    store = MemoryStore(database_path=str(tmp_path / "test_chat_nb.db"))
    nira = NiraCore(model=ChatModel(), memory_store=store)

    # chat() creates the goal non-blockingly and returns conversational response
    response = nira.chat("open YouTube")
    assert response == "Opening YouTube for you."
    goals = nira.runtime.goals.list_goals()
    assert len(goals) == 1
    assert "YouTube" in goals[0].title


def test_nira_core_chat_stream_execution_aware(tmp_path) -> None:
    import threading
    from memory.store import MemoryStore
    from core.events.event import NiraEvent

    class ChatModel(LanguageModel):
        def generate(self, prompt: str, system_prompt: str | None = None) -> str:
            return "Opening YouTube for you."

    store = MemoryStore(database_path=str(tmp_path / "test_chat_stream.db"))
    nira = NiraCore(model=ChatModel(), memory_store=store)

    tokens = []

    def publish_done():
        goals = nira.runtime.goals.list_goals()
        if goals:
            nira.events.publish(
                NiraEvent(
                    name="autonomy.execution_completed",
                    data={
                        "goal_id": goals[0].goal_id,
                        "success": True,
                    },
                )
            )

    timer = threading.Timer(0.05, publish_done)
    timer.start()

    try:
        response = nira.chat_stream("open YouTube", on_token=tokens.append)
        assert "completed successfully" in response
        assert len(tokens) > 0
    finally:
        timer.cancel()


def test_nira_core_chat_stream_research_result(tmp_path) -> None:
    import threading
    from memory.store import MemoryStore
    from core.events.event import NiraEvent

    class ChatModel(LanguageModel):
        def generate(self, prompt: str, system_prompt: str | None = None) -> str:
            return "Searching the web for you."

    store = MemoryStore(database_path=str(tmp_path / "test_chat_research.db"))
    nira = NiraCore(model=ChatModel(), memory_store=store)

    tokens = []

    def publish_research_done():
        goals = nira.runtime.goals.list_goals()
        if goals:
            nira.events.publish(
                NiraEvent(
                    name="autonomy.execution_completed",
                    data={
                        "goal_id": goals[0].goal_id,
                        "success": True,
                        "result_data": {
                            "summary": "Quantum computing uses superposition and entanglement.",
                            "sources": [
                                "https://ibm.com/quantum",
                                "https://nature.com/quantum",
                            ],
                        },
                    },
                )
            )

    timer = threading.Timer(0.05, publish_research_done)
    timer.start()

    try:
        response = nira.chat_stream(
            "Find three reliable sources explaining how quantum computers work.",
            on_token=tokens.append,
        )
        assert "Quantum computing uses superposition" in response
        assert "https://ibm.com/quantum" in response
        assert "https://nature.com/quantum" in response
        assert len(tokens) > 0
    finally:
        timer.cancel()
