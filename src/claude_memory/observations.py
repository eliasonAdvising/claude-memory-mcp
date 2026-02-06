"""Observation memory store.

Records and retrieves observations from Claude Code sessions.
Uses YAML storage for LLM-native readability.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)


# Type icons for progressive disclosure
TYPE_ICONS = {
    "tool-success": "🔧",
    "tool-failure": "❌",
    "discovery": "💡",
    "gotcha": "🔴",
    "problem-solution": "🟡",
    "decision": "🟤",
    "trade-off": "⚖️",
    "pattern-emerged": "⚡",
    "note": "📝",
}

# Priority for sorting (lower = more important)
TYPE_PRIORITY = {
    "gotcha": 1,
    "decision": 2,
    "trade-off": 3,
    "problem-solution": 4,
    "discovery": 5,
    "pattern-emerged": 6,
    "tool-failure": 7,
    "tool-success": 8,
    "note": 9,
}


@dataclass
class Observation:
    """A single observation from a Claude Code session."""

    id: int
    timestamp: str
    session_id: str
    obs_type: str
    title: str
    learning: str
    effectiveness: str = "medium"
    tool: str | None = None
    params: dict[str, Any] = field(default_factory=dict)
    outcome: dict[str, Any] = field(default_factory=dict)
    concepts: list[str] = field(default_factory=list)
    files_involved: list[str] = field(default_factory=list)
    tokens: int = 50

    @property
    def type_icon(self) -> str:
        """Get icon for this observation type."""
        return TYPE_ICONS.get(self.obs_type, "📝")

    @property
    def priority(self) -> int:
        """Get priority for sorting."""
        return TYPE_PRIORITY.get(self.obs_type, 99)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for YAML storage."""
        data = {
            "id": self.id,
            "timestamp": self.timestamp,
            "session_id": self.session_id,
            "type": self.obs_type,
            "title": self.title,
            "learning": self.learning,
            "effectiveness": self.effectiveness,
            "tokens": self.tokens,
        }
        if self.tool:
            data["tool"] = self.tool
        if self.params:
            data["params"] = self.params
        if self.outcome:
            data["outcome"] = self.outcome
        if self.concepts:
            data["concepts"] = self.concepts
        if self.files_involved:
            data["files_involved"] = self.files_involved
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Observation:
        """Create from dictionary."""
        return cls(
            id=data.get("id", 0),
            timestamp=data.get("timestamp", ""),
            session_id=data.get("session_id", ""),
            obs_type=data.get("type", "note"),
            title=data.get("title", ""),
            learning=data.get("learning", ""),
            effectiveness=data.get("effectiveness", "medium"),
            tool=data.get("tool"),
            params=data.get("params", {}),
            outcome=data.get("outcome", {}),
            concepts=data.get("concepts", []),
            files_involved=data.get("files_involved", []),
            tokens=data.get("tokens", 50),
        )

    def to_index_row(self) -> str:
        """Format as table row for progressive disclosure index."""
        time_str = self.timestamp[11:16] if len(self.timestamp) > 16 else ""
        return f"| #{self.id} | {time_str} | {self.type_icon} | {self.title[:50]} | ~{self.tokens} |"


class ObservationStore:
    """YAML-backed observation storage with progressive disclosure."""

    def __init__(self, file_path: Path | str) -> None:
        """Initialize store.

        Args:
            file_path: Path to observations.yaml file.
        """
        self.file_path = Path(file_path)
        self.file_path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> dict[str, Any]:
        """Load data from YAML file."""
        if not self.file_path.exists():
            return {"observations": [], "next_id": 1, "meta": {}}
        try:
            with open(self.file_path) as f:
                data = yaml.safe_load(f) or {}
            return data
        except Exception as e:
            logger.warning("Failed to load observations: %s", e)
            return {"observations": [], "next_id": 1, "meta": {}}

    def _save(self, data: dict[str, Any]) -> None:
        """Save data to YAML file."""
        # Update metadata
        data.setdefault("meta", {})
        data["meta"]["last_id"] = data.get("next_id", 1) - 1
        data["meta"]["total_count"] = len(data.get("observations", []))
        data["meta"]["last_updated"] = datetime.now(timezone.utc).isoformat()

        with open(self.file_path, "w") as f:
            yaml.dump(data, f, default_flow_style=False, allow_unicode=True)

    def add(
        self,
        session_id: str,
        obs_type: str,
        title: str,
        learning: str,
        tool: str | None = None,
        params: dict | None = None,
        outcome: dict | None = None,
        effectiveness: str = "medium",
        concepts: list[str] | None = None,
        files_involved: list[str] | None = None,
        tokens: int = 50,
    ) -> Observation:
        """Add a new observation.

        Args:
            session_id: Session identifier.
            obs_type: Type of observation.
            title: Short title (10 words max).
            learning: What was learned.
            tool: Tool name if applicable.
            params: Tool parameters.
            outcome: Tool outcome.
            effectiveness: high/medium/low/failed.
            concepts: Related concepts.
            files_involved: Files touched.
            tokens: Estimated tokens.

        Returns:
            Created observation.
        """
        data = self._load()
        obs_id = data.get("next_id", 1)

        obs = Observation(
            id=obs_id,
            timestamp=datetime.now(timezone.utc).isoformat(),
            session_id=session_id,
            obs_type=obs_type,
            title=title,
            learning=learning,
            effectiveness=effectiveness,
            tool=tool,
            params=params or {},
            outcome=outcome or {},
            concepts=concepts or [],
            files_involved=files_involved or [],
            tokens=tokens,
        )

        data.setdefault("observations", []).append(obs.to_dict())
        data["next_id"] = obs_id + 1
        self._save(data)

        logger.info("Added observation #%d: %s", obs_id, title[:50])
        return obs

    def get(self, obs_id: int) -> Observation | None:
        """Get observation by ID."""
        data = self._load()
        for obs_data in data.get("observations", []):
            if obs_data.get("id") == obs_id:
                return Observation.from_dict(obs_data)
        return None

    def get_recent(self, limit: int = 50) -> list[Observation]:
        """Get most recent observations."""
        data = self._load()
        obs_list = data.get("observations", [])
        # Return newest first
        sorted_obs = sorted(obs_list, key=lambda x: x.get("id", 0), reverse=True)
        return [Observation.from_dict(o) for o in sorted_obs[:limit]]

    def search(self, query: str, limit: int = 20) -> list[Observation]:
        """Search observations by text query."""
        query_lower = query.lower()
        data = self._load()
        results = []

        for obs_data in data.get("observations", []):
            searchable = " ".join([
                obs_data.get("title", ""),
                obs_data.get("learning", ""),
                obs_data.get("tool", ""),
                " ".join(obs_data.get("concepts", [])),
            ]).lower()

            if query_lower in searchable:
                results.append(Observation.from_dict(obs_data))

        # Sort by recency
        results.sort(key=lambda x: x.id, reverse=True)
        return results[:limit]

    def get_by_type(self, obs_type: str, limit: int = 20) -> list[Observation]:
        """Get observations by type."""
        data = self._load()
        results = []

        for obs_data in data.get("observations", []):
            if obs_data.get("type") == obs_type:
                results.append(Observation.from_dict(obs_data))

        results.sort(key=lambda x: x.id, reverse=True)
        return results[:limit]

    def get_by_concept(self, concept: str, limit: int = 20) -> list[Observation]:
        """Get observations by concept tag."""
        concept_lower = concept.lower()
        data = self._load()
        results = []

        for obs_data in data.get("observations", []):
            concepts = [c.lower() for c in obs_data.get("concepts", [])]
            if concept_lower in concepts:
                results.append(Observation.from_dict(obs_data))

        results.sort(key=lambda x: x.id, reverse=True)
        return results[:limit]

    def get_timeline(
        self, anchor_id: int, before: int = 3, after: int = 3
    ) -> list[Observation]:
        """Get observations around an anchor point."""
        data = self._load()
        obs_list = sorted(data.get("observations", []), key=lambda x: x.get("id", 0))

        # Find anchor index
        anchor_idx = None
        for i, obs_data in enumerate(obs_list):
            if obs_data.get("id") == anchor_id:
                anchor_idx = i
                break

        if anchor_idx is None:
            return []

        # Get range
        start = max(0, anchor_idx - before)
        end = min(len(obs_list), anchor_idx + after + 1)

        return [Observation.from_dict(o) for o in obs_list[start:end]]

    def get_count(self) -> int:
        """Get total observation count."""
        data = self._load()
        return len(data.get("observations", []))

    def generate_index(self, limit: int = 50) -> str:
        """Generate progressive disclosure index.

        Returns a compact markdown table for context injection.
        """
        observations = self.get_recent(limit)
        if not observations:
            return ""

        lines = [
            "## 🧠 Recent Memory",
            "",
            "**Legend:** 🔧 tool | 💡 discovery | 🔴 gotcha | 🟡 fix | 🟤 decision | ⚖️ trade-off | ⚡ pattern",
            "",
        ]

        # Group by date
        current_date = None
        for obs in observations:
            obs_date = obs.timestamp[:10] if obs.timestamp else ""
            if obs_date != current_date:
                current_date = obs_date
                lines.extend([
                    f"### {obs_date}",
                    "",
                    "| ID | Time | T | Title | Tokens |",
                    "|----|------|---|-------|--------|",
                ])
            lines.append(obs.to_index_row())

        lines.extend([
            "",
            "💡 **Progressive Disclosure:** This index shows WHAT exists and retrieval COST.",
            "- Use `memory_get_observation(id)` to fetch full details on-demand",
            "- Critical types (🔴 gotcha, 🟤 decision, ⚖️ trade-off) often worth fetching",
        ])

        return "\n".join(lines)
