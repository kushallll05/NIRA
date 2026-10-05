from dataclasses import dataclass, field


@dataclass
class ConversationMessage:
    role: str
    content: str


@dataclass
class Context:
    """
    Information assembled for one cognitive operation.
    """

    messages: list[ConversationMessage] = field(
        default_factory=list
    )

    current_focus: str | None = None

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

    def build_prompt(self) -> str:
        sections: list[str] = []

        if self.current_focus:
            sections.append(
                f"Current focus: {self.current_focus}"
            )

        if self.messages:
            sections.append("Conversation:")

            for message in self.messages:
                sections.append(
                    f"{message.role}: {message.content}"
                )

        return "\n".join(sections)