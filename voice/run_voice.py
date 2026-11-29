import sys

from core.nira import NiraCore
from voice.controller import VoiceController


def main() -> None:
    nira = NiraCore()
    hands_free = "--hands-free" in sys.argv or "--wake-word" in sys.argv

    try:
        nira.start()

        voice = VoiceController(
            chat_handler=nira.process_voice_command,
        )
        if hands_free:
            voice.run_hands_free(events=nira.events)
        else:
            voice.run()

    finally:
        nira.stop()


if __name__ == "__main__":
    main()
