"""Knowledge graph for conceptual relationships.

Stores domain knowledge with typed relationships for
finding conceptually related (not just semantically similar) information.
"""

from __future__ import annotations

import logging
from collections import deque
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)


# Standard relationship types
RELATIONSHIP_TYPES = {
    # Problem-Solution
    "resolved_by": "X is solved/fixed by Y",
    "prevents": "X prevents Y from happening",
    "mitigates": "X reduces the impact of Y",
    # Causal
    "causes": "X causes Y",
    "enables": "X makes Y possible",
    "requires": "X needs Y first",
    "depends_on": "X depends on Y (context-sensitive)",
    # Taxonomic
    "is_a": "X is a type of Y",
    "part_of": "X is a component of Y",
    "instance_of": "X is an example of Y",
    "contains": "X contains Y",
    # Temporal
    "precedes": "X happens before Y",
    "follows": "X happens after Y",
    # Associative
    "related_to": "X and Y are connected",
    "contrasts_with": "X is an alternative to Y",
    "similar_to": "X behaves like Y",
    # Implementation/Evidence
    "implemented_by": "X is implemented by pattern/script Y",
    "grounded_in": "X was learned from observation Y",
    "applies_when": "X applies in context Y",
}

SOLUTION_RELATIONSHIPS = {"resolved_by", "mitigates", "prevents", "enables"}
CONTEXT_RELATIONSHIPS = {"depends_on", "requires", "applies_when"}


class KnowledgeGraph:
    """YAML-backed knowledge graph with typed relationships."""

    def __init__(self, file_path: Path | str) -> None:
        """Initialize graph.

        Args:
            file_path: Path to knowledge.yaml file.
        """
        self.file_path = Path(file_path)
        self.file_path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> dict[str, Any]:
        """Load data from YAML file."""
        if not self.file_path.exists():
            return {"clusters": {}, "cross_connections": [], "last_updated": ""}
        try:
            with open(self.file_path) as f:
                data = yaml.safe_load(f) or {}
            return data
        except Exception as e:
            logger.warning("Failed to load knowledge graph: %s", e)
            return {"clusters": {}, "cross_connections": [], "last_updated": ""}

    def _save(self, data: dict[str, Any]) -> None:
        """Save data to YAML file."""
        from datetime import date
        data["last_updated"] = date.today().isoformat()
        with open(self.file_path, "w") as f:
            yaml.dump(data, f, default_flow_style=False, allow_unicode=True)

    def get_clusters(self) -> dict[str, Any]:
        """Get all clusters."""
        data = self._load()
        clusters = data.get("clusters", {})
        return clusters if isinstance(clusters, dict) else {}

    def get_cluster(self, cluster_id: str) -> dict | None:
        """Get a single cluster."""
        return self.get_clusters().get(cluster_id)

    def get_concept(self, concept_id: str) -> dict | None:
        """Find concept by ID across all clusters."""
        for cluster in self.get_clusters().values():
            if not isinstance(cluster, dict):
                continue
            for concept in cluster.get("concepts", []):
                if isinstance(concept, dict) and concept.get("id") == concept_id:
                    return concept
        return None

    def add_cluster(self, cluster_id: str, core_idea: str) -> None:
        """Add a new cluster."""
        data = self._load()
        clusters = data.setdefault("clusters", {})
        if cluster_id not in clusters:
            clusters[cluster_id] = {
                "core_idea": core_idea,
                "concepts": [],
                "connections": [],
            }
            self._save(data)
            logger.info("Added cluster: %s", cluster_id)

    def add_concept(
        self,
        cluster_id: str,
        concept_id: str,
        name: str,
        insight: str,
        context: str | None = None,
        grounded_in: list[str] | None = None,
    ) -> None:
        """Add a concept to a cluster."""
        data = self._load()
        clusters = data.setdefault("clusters", {})
        cluster = clusters.setdefault(cluster_id, {
            "core_idea": "",
            "concepts": [],
            "connections": [],
        })

        # Check for duplicates
        existing = [c.get("id") for c in cluster.get("concepts", []) if isinstance(c, dict)]
        if concept_id in existing:
            logger.warning("Concept %s already exists", concept_id)
            return

        concept = {
            "id": concept_id,
            "name": name,
            "insight": insight,
            "is_latest": True,
        }
        if context:
            concept["context"] = context
        if grounded_in:
            concept["grounded_in"] = grounded_in

        cluster.setdefault("concepts", []).append(concept)
        self._save(data)
        logger.info("Added concept %s to cluster %s", concept_id, cluster_id)

    def add_connection(
        self,
        from_id: str,
        to_id: str,
        relationship: str,
        cluster_id: str | None = None,
    ) -> None:
        """Add a connection between concepts."""
        data = self._load()

        connection = {
            "from": from_id,
            "to": to_id,
            "relationship": relationship,
        }

        if cluster_id:
            clusters = data.setdefault("clusters", {})
            cluster = clusters.get(cluster_id)
            if cluster:
                cluster.setdefault("connections", []).append(connection)
        else:
            # Cross-cluster connection
            data.setdefault("cross_connections", []).append(connection)

        self._save(data)
        logger.info("Added connection: %s -[%s]-> %s", from_id, relationship, to_id)

    def search(self, query: str) -> list[dict]:
        """Search concepts by keyword."""
        if not query:
            return []

        query_lower = query.lower()
        matches = []

        for cluster_id, cluster in self.get_clusters().items():
            if not isinstance(cluster, dict):
                continue
            core_idea = str(cluster.get("core_idea", "")).lower()

            for concept in cluster.get("concepts", []):
                if not isinstance(concept, dict):
                    continue

                searchable = " ".join([
                    str(concept.get("id", "")),
                    str(concept.get("name", "")),
                    str(concept.get("insight", "")),
                    core_idea,
                ])
                if query_lower in searchable.lower():
                    matches.append(concept)

        return matches

    def get_related(self, concept_id: str, max_hops: int = 2) -> list[dict]:
        """Get concepts related via graph traversal (BFS)."""
        data = self._load()
        clusters = data.get("clusters", {})

        # Build adjacency list
        adjacency: dict[str, set[str]] = {}

        for cluster in clusters.values():
            if not isinstance(cluster, dict):
                continue
            for conn in cluster.get("connections", []):
                if isinstance(conn, dict):
                    src, dst = conn.get("from", ""), conn.get("to", "")
                    if src and dst:
                        adjacency.setdefault(src, set()).add(dst)
                        adjacency.setdefault(dst, set()).add(src)

        for conn in data.get("cross_connections", []):
            if isinstance(conn, dict):
                src, dst = conn.get("from", ""), conn.get("to", "")
                if src and dst:
                    adjacency.setdefault(src, set()).add(dst)
                    adjacency.setdefault(dst, set()).add(src)

        # BFS
        visited: set[str] = {concept_id}
        frontier: set[str] = {concept_id}

        for _ in range(max_hops):
            next_frontier: set[str] = set()
            for node in frontier:
                for neighbor in adjacency.get(node, set()):
                    if neighbor not in visited:
                        visited.add(neighbor)
                        next_frontier.add(neighbor)
            frontier = next_frontier
            if not frontier:
                break

        visited.discard(concept_id)
        return [c for cid in visited if (c := self.get_concept(cid))]

    def get_entity_relationships(self, entity_id: str) -> list[dict]:
        """Get all relationships for an entity."""
        data = self._load()
        relationships = []

        for cluster in data.get("clusters", {}).values():
            if not isinstance(cluster, dict):
                continue
            for conn in cluster.get("connections", []):
                if isinstance(conn, dict):
                    if conn.get("from") == entity_id or conn.get("to") == entity_id:
                        relationships.append(conn)

        for conn in data.get("cross_connections", []):
            if isinstance(conn, dict):
                if conn.get("from") == entity_id or conn.get("to") == entity_id:
                    relationships.append(conn)

        return relationships

    def find_solutions(self, problem: str) -> list[dict]:
        """Find concepts that solve a problem via resolved_by edges."""
        solutions = []
        relationships = self.get_entity_relationships(problem)

        for rel in relationships:
            rel_type = rel.get("relationship", "").lower().replace(" ", "_")
            if rel_type in SOLUTION_RELATIONSHIPS and rel.get("from") == problem:
                solution_id = rel.get("to")
                solution = self.get_concept(solution_id)
                solutions.append({
                    "concept": solution_id,
                    "name": solution.get("name") if solution else solution_id,
                    "relationship": rel_type,
                    "insight": solution.get("insight") if solution else None,
                })

        return solutions

    def generate_index(self) -> str:
        """Generate progressive disclosure index for knowledge graph."""
        clusters = self.get_clusters()
        if not clusters:
            return ""

        lines = [
            "## 🧠 Domain Knowledge",
            "",
        ]

        # Collect insights
        insights = []
        problem_solutions = []

        for cluster_id, cluster in clusters.items():
            if not isinstance(cluster, dict):
                continue

            for concept in cluster.get("concepts", []):
                if isinstance(concept, dict) and concept.get("insight"):
                    insights.append((
                        concept.get("insight"),
                        concept.get("name", concept.get("id")),
                    ))

            for conn in cluster.get("connections", []):
                if isinstance(conn, dict):
                    rel_type = conn.get("relationship", "").lower().replace(" ", "_")
                    if rel_type in SOLUTION_RELATIONSHIPS:
                        problem_solutions.append({
                            "problem": conn.get("from"),
                            "solution": conn.get("to"),
                            "relationship": rel_type,
                        })

        # Key insights
        if insights:
            lines.append("### 💡 Key Insights")
            for insight, concept in insights[:10]:
                lines.append(f"- {insight} (from {concept})")
            lines.append("")

        # Problem-solution map
        if problem_solutions:
            lines.extend([
                "### 🔧 Problem → Solution Map",
                "| Problem | Solution | Via |",
                "|---------|----------|-----|",
            ])
            for ps in problem_solutions[:10]:
                lines.append(f"| {ps['problem']} | {ps['solution']} | {ps['relationship']} |")
            lines.append("")

        # Cluster overview
        lines.extend([
            "### 🗺️ Knowledge Domains",
            "| Domain | Core Idea | Concepts |",
            "|--------|-----------|----------|",
        ])
        for cluster_id, cluster in clusters.items():
            if isinstance(cluster, dict):
                core_idea = cluster.get("core_idea", "")[:40]
                concept_count = len(cluster.get("concepts", []))
                lines.append(f"| {cluster_id} | {core_idea} | {concept_count} |")

        lines.extend([
            "",
            "Use `memory_get_concept(name)` or `memory_find_solutions(problem)` for details.",
        ])

        return "\n".join(lines)
