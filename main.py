"""
Nira - Autonomous Desktop AI Agent

Application entry point.
"""

from datetime import datetime


def boot_nira() -> None:
    """Start the Nira application."""
    print("=" * 50)
    print("NIRA")
    print("Autonomous Desktop AI Agent")
    print("=" * 50)
    print(f"Boot time: {datetime.now().astimezone().isoformat()}")
    print("Status: INITIALIZING")
    print("Status: ONLINE")
    print("=" * 50)


if __name__ == "__main__":
    boot_nira()