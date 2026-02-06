"""MCP Server for Claude Memory.

Provides persistent memory tools for Claude Code sessions via
the Model Context Protocol.
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    TextContent,
    Tool,
)

from .knowledge import KnowledgeGraph, RELATIONSHIP_TYPES
from .observations import ObservationStore

logger = logging.getLogger(__name__)

# Create the MCP server
server = Server("claude-memory")


def get_memory_dir() -> Path:
    """Get memory directory from env or default."""
    memory_dir = os.environ.get("MEMORY_DIR", ".claude/memory")
    path = Path(memory_dir)
    if not path.is_absolute():
        # Relative to current working directory
        path = Path.cwd() / path
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_session_id() -> str:
    """Get or generate session ID."""
    return os.environ.get("CLAUDE_SESSION_ID", "default")


# Lazy-loaded stores
_observation_store: ObservationStore | None = None
_knowledge_graph: KnowledgeGraph | None = None


def get_observation_store() -> ObservationStore:
    """Get observation store singleton."""
    global _observation_store
    if _observation_store is None:
        memory_dir = get_memory_dir()
        _observation_store = ObservationStore(memory_dir / "observations.yaml")
    return _observation_store


def get_knowledge_graph() -> KnowledgeGraph:
    """Get knowledge graph singleton."""
    global _knowledge_graph
    if _knowledge_graph is None:
        memory_dir = get_memory_dir()
        _knowledge_graph = KnowledgeGraph(memory_dir / "knowledge.yaml")
    return _knowledge_graph


@server.list_tools()
async def list_tools() -> list[Tool]:
    """List available memory tools."""
    return [
        # Observation tools
        Tool(
            name="memory_add_observation",
            description=(
                "Record an observation from the current session. Use this to capture "
                "discoveries, gotchas, decisions, trade-offs, or problem-solutions that "
                "should be remembered across sessions."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "type": {
                        "type": "string",
                        "description": "Type of observation",
                        "enum": [
                            "discovery",
                            "gotcha",
                            "decision",
                            "trade-off",
                            "problem-solution",
                            "pattern-emerged",
                            "tool-success",
                            "tool-failure",
                            "note",
                        ],
                    },
                    "title": {
                        "type": "string",
                        "description": "Short title (max 10 words)",
                    },
                    "learning": {
                        "type": "string",
                        "description": "What was learned or observed",
                    },
                    "effectiveness": {
                        "type": "string",
                        "description": "How effective was this",
                        "enum": ["high", "medium", "low", "failed"],
                        "default": "medium",
                    },
                    "concepts": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Related concept tags",
                    },
                },
                "required": ["type", "title", "learning"],
            },
        ),
        Tool(
            name="memory_get_observation",
            description=(
                "Retrieve a specific observation by ID. Use this after seeing an "
                "observation in the index that looks relevant."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "id": {
                        "type": "integer",
                        "description": "Observation ID from the index",
                    },
                },
                "required": ["id"],
            },
        ),
        Tool(
            name="memory_search_observations",
            description=(
                "Search observations by keyword. Returns matching observations "
                "sorted by recency."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query (keyword match)",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Max results (default 10)",
                        "default": 10,
                    },
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="memory_get_timeline",
            description=(
                "Get observations around a specific point in time. Useful for "
                "understanding the context of an observation."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "anchor_id": {
                        "type": "integer",
                        "description": "Center observation ID",
                    },
                    "before": {
                        "type": "integer",
                        "description": "Observations before anchor (default 3)",
                        "default": 3,
                    },
                    "after": {
                        "type": "integer",
                        "description": "Observations after anchor (default 3)",
                        "default": 3,
                    },
                },
                "required": ["anchor_id"],
            },
        ),
        Tool(
            name="memory_get_index",
            description=(
                "Get the progressive disclosure index showing all recent observations. "
                "This shows WHAT exists and retrieval COST (tokens) without full details."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "limit": {
                        "type": "integer",
                        "description": "Max observations in index (default 50)",
                        "default": 50,
                    },
                },
            },
        ),
        # Knowledge graph tools
        Tool(
            name="memory_add_concept",
            description=(
                "Add a concept to the knowledge graph. Concepts represent domain "
                "knowledge that can be connected via typed relationships."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "cluster_id": {
                        "type": "string",
                        "description": "Knowledge cluster/domain (e.g., 'git', 'python', 'accounting')",
                    },
                    "concept_id": {
                        "type": "string",
                        "description": "Unique concept identifier (snake_case)",
                    },
                    "name": {
                        "type": "string",
                        "description": "Human-readable name",
                    },
                    "insight": {
                        "type": "string",
                        "description": "Key insight about this concept",
                    },
                    "context": {
                        "type": "string",
                        "description": "When this applies (optional)",
                    },
                },
                "required": ["cluster_id", "concept_id", "name", "insight"],
            },
        ),
        Tool(
            name="memory_get_concept",
            description="Retrieve a specific concept from the knowledge graph.",
            inputSchema={
                "type": "object",
                "properties": {
                    "concept_id": {
                        "type": "string",
                        "description": "Concept identifier",
                    },
                },
                "required": ["concept_id"],
            },
        ),
        Tool(
            name="memory_find_solutions",
            description=(
                "Find concepts that solve a problem by traversing 'resolved_by', "
                "'prevents', 'mitigates', or 'enables' relationships."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "problem": {
                        "type": "string",
                        "description": "Problem concept ID to find solutions for",
                    },
                },
                "required": ["problem"],
            },
        ),
        Tool(
            name="memory_find_related",
            description=(
                "Find conceptually related concepts via graph traversal (BFS). "
                "Finds concepts connected by any relationship type."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "concept_id": {
                        "type": "string",
                        "description": "Starting concept ID",
                    },
                    "max_hops": {
                        "type": "integer",
                        "description": "Max relationship hops (default 2)",
                        "default": 2,
                    },
                },
                "required": ["concept_id"],
            },
        ),
        Tool(
            name="memory_add_connection",
            description=(
                "Add a relationship between two concepts. Available relationships: "
                + ", ".join(RELATIONSHIP_TYPES.keys())
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "from_id": {
                        "type": "string",
                        "description": "Source concept ID",
                    },
                    "to_id": {
                        "type": "string",
                        "description": "Target concept ID",
                    },
                    "relationship": {
                        "type": "string",
                        "description": "Relationship type",
                        "enum": list(RELATIONSHIP_TYPES.keys()),
                    },
                    "cluster_id": {
                        "type": "string",
                        "description": "Cluster for intra-cluster connection (optional)",
                    },
                },
                "required": ["from_id", "to_id", "relationship"],
            },
        ),
        Tool(
            name="memory_get_knowledge_index",
            description=(
                "Get the knowledge graph index showing key insights, problem-solution "
                "mappings, and knowledge domains."
            ),
            inputSchema={
                "type": "object",
                "properties": {},
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    """Handle tool calls."""
    try:
        result = await _execute_tool(name, arguments)
        return [TextContent(type="text", text=result)]
    except Exception as e:
        logger.exception("Tool execution failed: %s", name)
        return [TextContent(type="text", text=f"Error: {e}")]


async def _execute_tool(name: str, args: dict[str, Any]) -> str:
    """Execute a tool and return result string."""

    # Observation tools
    if name == "memory_add_observation":
        store = get_observation_store()
        obs = store.add(
            session_id=get_session_id(),
            obs_type=args["type"],
            title=args["title"],
            learning=args["learning"],
            effectiveness=args.get("effectiveness", "medium"),
            concepts=args.get("concepts", []),
        )
        return f"Recorded observation #{obs.id}: {obs.title}"

    elif name == "memory_get_observation":
        store = get_observation_store()
        obs = store.get(args["id"])
        if obs is None:
            return f"Observation #{args['id']} not found"
        return _format_observation(obs)

    elif name == "memory_search_observations":
        store = get_observation_store()
        results = store.search(args["query"], limit=args.get("limit", 10))
        if not results:
            return f"No observations found matching '{args['query']}'"
        lines = [f"Found {len(results)} observations:\n"]
        for obs in results:
            lines.append(f"#{obs.id} [{obs.obs_type}] {obs.title}")
            lines.append(f"  {obs.learning[:100]}...")
        return "\n".join(lines)

    elif name == "memory_get_timeline":
        store = get_observation_store()
        timeline = store.get_timeline(
            args["anchor_id"],
            before=args.get("before", 3),
            after=args.get("after", 3),
        )
        if not timeline:
            return f"No timeline found for observation #{args['anchor_id']}"
        lines = ["Timeline:\n"]
        for obs in timeline:
            marker = ">>>" if obs.id == args["anchor_id"] else "   "
            lines.append(f"{marker} #{obs.id} [{obs.obs_type}] {obs.title}")
        return "\n".join(lines)

    elif name == "memory_get_index":
        store = get_observation_store()
        index = store.generate_index(limit=args.get("limit", 50))
        return index if index else "No observations recorded yet."

    # Knowledge graph tools
    elif name == "memory_add_concept":
        graph = get_knowledge_graph()
        graph.add_concept(
            cluster_id=args["cluster_id"],
            concept_id=args["concept_id"],
            name=args["name"],
            insight=args["insight"],
            context=args.get("context"),
        )
        return f"Added concept '{args['name']}' to cluster '{args['cluster_id']}'"

    elif name == "memory_get_concept":
        graph = get_knowledge_graph()
        concept = graph.get_concept(args["concept_id"])
        if concept is None:
            return f"Concept '{args['concept_id']}' not found"
        return _format_concept(concept)

    elif name == "memory_find_solutions":
        graph = get_knowledge_graph()
        solutions = graph.find_solutions(args["problem"])
        if not solutions:
            return f"No solutions found for '{args['problem']}'"
        lines = [f"Solutions for '{args['problem']}':\n"]
        for sol in solutions:
            lines.append(f"- {sol['concept']} ({sol['relationship']})")
            if sol.get("insight"):
                lines.append(f"  Insight: {sol['insight']}")
        return "\n".join(lines)

    elif name == "memory_find_related":
        graph = get_knowledge_graph()
        related = graph.get_related(
            args["concept_id"],
            max_hops=args.get("max_hops", 2),
        )
        if not related:
            return f"No related concepts found for '{args['concept_id']}'"
        lines = [f"Concepts related to '{args['concept_id']}':\n"]
        for concept in related:
            lines.append(f"- {concept.get('name', concept.get('id'))}")
            if concept.get("insight"):
                lines.append(f"  {concept['insight'][:80]}...")
        return "\n".join(lines)

    elif name == "memory_add_connection":
        graph = get_knowledge_graph()
        graph.add_connection(
            from_id=args["from_id"],
            to_id=args["to_id"],
            relationship=args["relationship"],
            cluster_id=args.get("cluster_id"),
        )
        return f"Connected '{args['from_id']}' -[{args['relationship']}]-> '{args['to_id']}'"

    elif name == "memory_get_knowledge_index":
        graph = get_knowledge_graph()
        index = graph.generate_index()
        return index if index else "Knowledge graph is empty."

    else:
        return f"Unknown tool: {name}"


def _format_observation(obs) -> str:
    """Format observation for display."""
    lines = [
        f"# Observation #{obs.id}",
        f"**Type:** {obs.obs_type}",
        f"**Title:** {obs.title}",
        f"**Time:** {obs.timestamp}",
        f"**Effectiveness:** {obs.effectiveness}",
        "",
        "## Learning",
        obs.learning,
    ]
    if obs.concepts:
        lines.extend(["", "## Concepts", ", ".join(obs.concepts)])
    return "\n".join(lines)


def _format_concept(concept: dict) -> str:
    """Format concept for display."""
    lines = [
        f"# {concept.get('name', concept.get('id'))}",
        f"**ID:** {concept.get('id')}",
    ]
    if concept.get("insight"):
        lines.extend(["", "## Insight", concept["insight"]])
    if concept.get("context"):
        lines.extend(["", "## Context", concept["context"]])
    return "\n".join(lines)


async def run_server():
    """Run the MCP server."""
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options(),
        )


def main():
    """Entry point."""
    # Configure logging
    log_level = os.environ.get("LOG_LEVEL", "INFO").upper()
    logging.basicConfig(
        level=getattr(logging, log_level, logging.INFO),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        stream=sys.stderr,
    )

    logger.info("Starting Claude Memory MCP server")
    logger.info("Memory directory: %s", get_memory_dir())

    asyncio.run(run_server())


if __name__ == "__main__":
    main()
