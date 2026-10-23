
from core.nira import NiraCore
from voice.controller import VoiceController


def main() -> None:
    nira = NiraCore()

    try:
        nira.start()

        voice = VoiceController(
            chat_handler=nira.chat,
        )
        voice.run()

    finally:
        nira.stop()


if __name__ == "__main__":
    main()
