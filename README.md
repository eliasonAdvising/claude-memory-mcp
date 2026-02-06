# Claude Memory MCP Server

A Model Context Protocol (MCP) server that provides persistent memory for Claude Code sessions.

## Features

- **Observation Memory**: Record and retrieve observations from sessions
- **Knowledge Graph**: Store domain concepts with typed relationships
- **Progressive Disclosure**: Index-first retrieval for efficient context use

## Installation

### From Source

```bash
git clone https://github.com/yourusername/claude-memory-mcp
cd claude-memory-mcp
uv sync
```

### Add to Claude Code

Add to your project's `.mcp.json`:

```json
{
  "mcpServers": {
    "memory": {
      "command": "uv",
      "args": ["--directory", "/path/to/claude-memory-mcp", "run", "claude-memory"],
      "env": {
        "MEMORY_DIR": ".claude/memory"
      }
    }
  }
}
```

Or with pip installation:

```json
{
  "mcpServers": {
    "memory": {
      "command": "claude-memory",
      "env": {
        "MEMORY_DIR": ".claude/memory"
      }
    }
  }
}
```

## Configuration

| Environment Variable | Default | Description |
|---------------------|---------|-------------|
| `MEMORY_DIR` | `.claude/memory` | Directory for memory YAML files |
| `LOG_LEVEL` | `INFO` | Logging level (DEBUG, INFO, WARNING, ERROR) |

## Tools

### Observation Tools

- **memory_add_observation**: Record an observation from the current session
- **memory_get_observation**: Retrieve a specific observation by ID
- **memory_search_observations**: Search observations by keyword
- **memory_get_timeline**: Get observations around a specific point in time

### Knowledge Graph Tools

- **memory_add_concept**: Add a concept to the knowledge graph
- **memory_get_concept**: Retrieve a concept and its relationships
- **memory_find_solutions**: Find concepts that solve a problem
- **memory_find_related**: Find conceptually related concepts via graph traversal
- **memory_add_connection**: Add a relationship between concepts

## Memory Structure

```
.claude/memory/
├── observations.yaml    # Session observations
└── knowledge.yaml       # Knowledge graph
```

## Relationship Types

The knowledge graph supports typed relationships:

| Relationship | Meaning |
|-------------|---------|
| `resolved_by` | X is solved/fixed by Y |
| `prevents` | X prevents Y from happening |
| `causes` | X causes Y |
| `enables` | X makes Y possible |
| `requires` | X needs Y first |
| `depends_on` | X depends on Y (context-sensitive) |
| `is_a` | X is a type of Y |
| `part_of` | X is a component of Y |
| `related_to` | X and Y are connected |
| `contrasts_with` | X is an alternative to Y |

## License

MIT
