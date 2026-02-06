"""Claude Memory MCP Server.

Provides persistent memory for Claude Code sessions:
- Observation capture and retrieval
- Knowledge graph with conceptual relationships
- Progressive disclosure for efficient context use
"""

__version__ = "0.1.0"

from .knowledge import KnowledgeGraph, RELATIONSHIP_TYPES
from .observations import Observation, ObservationStore
from .server import main

__all__ = [
    "KnowledgeGraph",
    "RELATIONSHIP_TYPES",
    "Observation",
    "ObservationStore",
    "main",
]
