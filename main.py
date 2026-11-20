import sys
import traceback

from PyQt6.QtWidgets import QApplication

from core.bridge import NiraCoreBridge
from ui.orb_window import NiraFloatingOrb


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    bridge = NiraCoreBridge()
    bridge.start()

    try:
        orb = NiraFloatingOrb(bridge)
        orb.show()
        orb.raise_()
        orb.activateWindow()

        print("[Nira] Orb window shown.")

        app.aboutToQuit.connect(bridge.stop)
        sys.exit(app.exec())

    except Exception:
        traceback.print_exc()
        bridge.stop()
        raise


if __name__ == "__main__":
    main()
