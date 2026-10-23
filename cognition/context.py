
from conversation.message import ConversationMessage
from memory.models import Memory


class Context:
    """Information assembled for one cognitive operation."""

    MAX_RECENT_MESSAGES = 16
    MAX_MEMORY_ITEMS = 5
    MAX_MESSAGE_CHARS = 3000
    MAX_MEMORY_CHARS = 1000

    def __init__(self) -> None:
        self.messages: list[ConversationMessage] = []
        self.memories: list[Memory] = []
        self.current_focus: str | None = None

    def add_message(self, role: str, content: str) -> None:
        self.messages.append(
            ConversationMessage(role=role, content=content)
        )

    def add_memory(self, memory: Memory) -> None:
        self.memories.append(memory)

    def build_prompt(self) -> str:
        sections: list[str] = []

        if self.current_focus:
            sections.append(
                f"Current conversation focus: {self.current_focus}"
            )

        if self.memories:
            sections.append(
                "Relevant long-term memories "
                "(use only when relevant to the current message):"
            )

            for memory in self.memories[:self.MAX_MEMORY_ITEMS]:
                content = str(memory.content).strip()
                if content:
                    content = content[:self.MAX_MEMORY_CHARS]
                    sections.append(f"- {content}")

        if self.messages:
            recent_messages = self.messages[-self.MAX_RECENT_MESSAGES:]

            sections.append(
                "Recent conversation history, oldest to newest:"
            )

            for message in recent_messages:
                content = str(message.content).strip()
                content = content[:self.MAX_MESSAGE_CHARS]
                sections.append(f"{message.role}: {content}")

        sections.append(
            "Use the conversation history to understand follow-ups, "
            "pronouns, jokes, references, and unfinished topics. "
            "Do not ask the user to repeat information already present "
            "in the history. If a reference remains genuinely ambiguous, "
            "ask one brief clarifying question instead of guessing."
        )

        return "\n\n".join(sections)
