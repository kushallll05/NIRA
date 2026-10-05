from conversation.message import ConversationMessage
from memory.models import Memory


class Context:
    """
    Information assembled for one cognitive operation.
    """

    def __init__(self) -> None:
        self.messages: list[ConversationMessage] = []
        self.memories: list[Memory] = []
        self.current_focus: str | None = None

    def add_message(
        self,
        role: str,
        content: str,
    ) -> None:
        self.messages.append(
            ConversationMessage(
                role=role,
                content=content,
            )
        )

    def add_memory(
        self,
        memory: Memory,
    ) -> None:
        self.memories.append(memory)

    def build_prompt(self) -> str:
        sections: list[str] = []

        if self.current_focus:
            sections.append(
                f"Current focus: {self.current_focus}"
            )

        if self.memories:
            sections.append("Relevant memories:")

            for memory in self.memories:
                sections.append(
                    f"- {memory.content}"
                )

        if self.messages:
            sections.append("Conversation:")

            for message in self.messages:
                sections.append(
                    f"{message.role}: {message.content}"
                )

        return "\n".join(sections)