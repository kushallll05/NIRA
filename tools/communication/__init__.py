"""Communication and productivity tools for NIRA."""

from tools.communication.connectors import ExternalConnectorManager
from tools.communication.controller import CommunicationController
from tools.communication.routing import match_communication_command
from tools.communication.tools import (
    CommDraftMessageTool,
    CommExtractActionItemsTool,
    CommFetchRecentEmailsTool,
    CommListDraftsTool,
    CommOpenInVSCodeTool,
    CommRewriteTextTool,
    CommSendEmailTool,
    CommSendPlatformMessageTool,
)

__all__ = [
    "CommunicationController",
    "ExternalConnectorManager",
    "match_communication_command",
    "CommDraftMessageTool",
    "CommListDraftsTool",
    "CommRewriteTextTool",
    "CommExtractActionItemsTool",
    "CommSendEmailTool",
    "CommSendPlatformMessageTool",
    "CommFetchRecentEmailsTool",
    "CommOpenInVSCodeTool",
]

