"""Hybrid vector, keyword, metadata and GraphRAG context for route proposals."""

from __future__ import annotations

from typing import Any

from backend.nis.engineering.knowledge import CanonicalKnowledgeService


class HybridRoutingRetriever:
    """Uses the shared, persistent canonical knowledge index."""

    def retrieve(
        self,
        *,
        query: str,
        graph_paths: list[dict[str, Any]],
        target_ids: list[str],
        protocol: str | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        service = CanonicalKnowledgeService().build()
        retrieved = service.retrieve(
            query,
            selected_object_ids=target_ids,
            filters=None,
            graph_depth=3,
            limit=limit,
        )
        context: list[dict[str, Any]] = [
            {
                "source": "knowledge_graph",
                "retrieval_sources": ["graph"],
                "paths": graph_paths,
                "score": max((float(path.get("score", 0)) for path in graph_paths), default=0.0),
                "reason": "Candidate network paths from the canonical engineering graph.",
                "evidence": [],
            },
            {
                "source": "protocol_rules",
                "retrieval_sources": ["metadata"],
                "protocol": protocol or "CUSTOM",
                "rule": "Endpoints require compatible protocols or an explicit gateway transformation.",
                "score": 0.9,
                "reason": "Technology-specific routing guardrail.",
                "evidence": [],
            },
        ]
        context.extend(retrieved)
        return context
