import sys
from PyQt6.QtWidgets import QApplication, QMessageBox
from ui.orb_window import NiraFloatingOrb
from core.bridge import NiraCoreBridge


def main() -> None:
    app = QApplication(sys.argv)
    
    orb = NiraFloatingOrb()
    bridge = NiraCoreBridge()
    
    orb.set_state(bridge.current_state)
    
    # Define what happens when a user types a prompt into the orb
    def handle_user_prompt(prompt_text: str):
        print(f"Processing prompt: {prompt_text}")
        
        # Call the core bridge (which queries Ollama)
        result = bridge.process_command(prompt_text)
        
        # Update orb state to speaking and simulate voice
        orb.set_state(result["state"])
        orb.set_voice_amplitude(0.9)
        
        # Show Nira's response in a clean desktop message box
        response_text = result["response"]
        QMessageBox.information(orb, "NIRA Response", response_text)
        
        # Reset back to idle when closed
        bridge.current_state = "idle"
        orb.set_state("idle")
        orb.set_voice_amplitude(0.0)

    # Register the callback
    orb.set_prompt_callback(handle_user_prompt)
    orb.show()
    
    print("NIRA Desktop Companion Online. Click the orb to chat.")
    sys.exit(app.exec())


if __name__ == "__main__":
    main()