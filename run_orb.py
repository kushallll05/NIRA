import random
import sys
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication
from ui.orb_window import NiraFloatingOrb

app = QApplication(sys.argv)
orb = NiraFloatingOrb()

# Set state to speaking and adjust opacity (e.g., 90% opaque)
orb.set_state("speaking")
orb.set_opacity(0.9)
orb.show()

# Simulate voice amplitude bouncing up and down like real speech audio
def simulate_voice():
    amplitude = random.uniform(0.1, 1.0)
    orb.set_voice_amplitude(amplitude)

timer = QTimer()
timer.timeout.connect(simulate_voice)
timer.start(100)

sys.exit(app.exec())
