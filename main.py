from ui.server import start_ui_server


def main() -> None:
    start_ui_server(port=8080, open_browser=True)


if __name__ == "__main__":
    main()