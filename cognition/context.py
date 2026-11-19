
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
        self.web_knowledge: list[dict[str, str | list[str]]] = []
        self.current_focus: str | None = None

    def add_message(self, role: str, content: str) -> None:
        self.messages.append(
            ConversationMessage(role=role, content=content)
        )

    def add_memory(self, memory: Memory) -> None:
        self.memories.append(memory)

    def add_web_knowledge(
        self,
        topic: str,
        summary: str,
        sources: list[str] | None = None,
    ) -> None:
        self.web_knowledge.append({
            "topic": topic,
            "summary": summary,
            "sources": sources or [],
        })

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

        if self.web_knowledge:
            sections.append(
                "Verified Real-Time Web Knowledge (Retrieved live from the web):\n"
                "Prioritize this factual knowledge as current ground truth. "
                "Use it to answer accurately and cite sources when relevant:"
            )

            for item in self.web_knowledge:
                if isinstance(item, dict):
                    summary = str(item.get("summary", "")).strip()
                    sources = item.get("sources", [])
                    src_str = ", ".join(sources[:3]) if sources else "Web"
                    if summary:
                        sections.append(f"- {summary} (Sources: {src_str})")
                elif isinstance(item, str) and item.strip():
                    sections.append(f"- {item.strip()}")

        if self.messages:
            recent_messages = self.messages[-self.MAX_RECENT_MESSAGES:]

            sections.append(
                "Recent conversation history, oldest to newest:"
            )

            for message in recent_messages:
                content = str(message.content).strip()
                content = content[:self.MAX_MESSAGE_CHARS]
                sections.append(f"{message.role}: {content}")

        sections.append("assistant:")
        return "\n\n".join(sections)
