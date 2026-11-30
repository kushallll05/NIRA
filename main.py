import argparse
import sys
import traceback

from core.identity.identity import read_app_version
from core.paths import init_frozen_environment


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="NIRA Autonomous Desktop Assistant")
    parser.add_argument("--version", action="store_true", help="Print NIRA version and exit")
    parser.add_argument("--out", default="", help="Optional output file path for --version probe")
    parser.add_argument("--safe-mode", action="store_true", help="Start NIRA in Guardian Safe Mode")
    parser.add_argument("--supervisor", action="store_true", help="Run external Guardian process supervisor")
    parser.add_argument("--guardian-ui", action="store_true", help="Start Guardian local web dashboard")
    parser.add_argument("--voice", action="store_true", help="Run interactive voice mode")
    parser.add_argument("--hands-free", "--wake-word", dest="hands_free", action="store_true", help="Run hands-free 'Hey Nira' voice standby loop")
    args, _unknown = parser.parse_known_args(argv)
    return args


def main(argv: list[str] | None = None):
    args = parse_args(argv)
    if args.version:
        ver_line = f"NIRA {read_app_version()}"
        if args.out:
            from pathlib import Path

            out_path = Path(args.out)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(ver_line + "\n", encoding="utf-8")
        if sys.stdout is not None:
            print(ver_line)
        return 0

    init_frozen_environment()

    if args.supervisor:
        from guardian.supervisor import GuardianSupervisor

        GuardianSupervisor().run_forever()
        return 0

    if args.guardian_ui:
        from ui.server import start_ui_server

        start_ui_server()
        return 0

    if args.voice or args.hands_free:
        from voice.run_voice import main as run_voice_main

        if args.hands_free and "--hands-free" not in sys.argv:
            sys.argv.append("--hands-free")
        run_voice_main()
        return 0

    from PyQt6.QtWidgets import QApplication
    from core.bridge import NiraCoreBridge
    from core.nira import NiraCore
    from ui.orb_window import NiraFloatingOrb

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    bridge = NiraCoreBridge(core=NiraCore(safe_mode=True if args.safe_mode else None))
    bridge.start()

    try:
        orb = NiraFloatingOrb(bridge)
        orb.show()
        orb.raise_()
        orb.activateWindow()

        print(f"[Nira] Orb window shown (v{read_app_version()}).")

        app.aboutToQuit.connect(bridge.stop)
        sys.exit(app.exec())

    except Exception:
        traceback.print_exc()
        bridge.stop()
        raise


if __name__ == "__main__":
    raise SystemExit(main() or 0)
