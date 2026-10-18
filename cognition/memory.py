import json
import os
from datetime import datetime

class ConversationMemory:
    def __init__(self, filepath: str = "cognition/chat_history.json"):
        self.filepath = filepath
        self.history = self.load_history()

    def load_history(self) -> list:
        if os.path.exists(self.filepath):
            try:
                with open(self.filepath, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return []
        return []

    def add_turn(self, role: str, content: str):
        self.history.append({
            "role": role,
            "content": content,
            "timestamp": datetime.now().isoformat()
        })
        self.save_history()

    def save_history(self):
        os.makedirs(os.path.dirname(self.filepath), exist_ok=True)
        with open(self.filepath, "w", encoding="utf-8") as f:
            json.dump(self.history, f, indent=2)

    def get_formatted_history(self, max_turns: int = 5) -> str:
        recent = self.history[- (max_turns * 2):]
        formatted = ""
        for turn in recent:
            role = "User" if turn["role"] == "user" else "Nira"
            formatted += f"{role}: {turn['content']}\n"
        return formatted

    def clear_history(self):
        self.history = []
        if os.path.exists(self.filepath):
            os.remove(self.filepath)