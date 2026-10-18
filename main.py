import sys
from PyQt6.QtWidgets import QApplication
from core.bridge import NiraCoreBridge
from ui.orb_window import NiraFloatingOrb

def main():
    app = QApplication(sys.argv)
    
    # 1. Initialize the core bridge backend first
    bridge = NiraCoreBridge()
    
    # 2. Pass the bridge into the floating orb window
    orb = NiraFloatingOrb(bridge)
    orb.show()
    
    sys.exit(app.exec())

if __name__ == "__main__":
    main()