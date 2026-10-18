import sys

from PyQt6.QtWidgets import QApplication

from core.bridge import NiraCoreBridge
from ui.orb_window import NiraFloatingOrb


def main():
    app = QApplication(sys.argv)

    bridge = NiraCoreBridge()
    bridge.start()

    orb = NiraFloatingOrb(bridge)
    orb.show()

    app.aboutToQuit.connect(bridge.stop)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()