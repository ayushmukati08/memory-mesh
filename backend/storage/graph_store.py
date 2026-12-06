"""NetworkX-backed memory graph constructed strictly from SQLite records."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import networkx as nx

from backend.models.conflict import ConflictStatus
from backend.storage.memory_repository import MemoryRepository


class GraphStore:
    """Maintains an in-memory NetworkX MultiDiGraph synchronized with SQLite."""

    def __init__(self, repo: MemoryRepository) -> None:
        self.repo = repo
        self.graph = nx.MultiDiGraph()
        self.rebuild()

    def rebuild(self) -> None:
        g = nx.MultiDiGraph()

        entities = self.repo.list_entities()
        sources = {s.id: s for s in self.repo.list_sources()}
        memories = self.repo.list_memories(limit=5000)
        relations = self.repo.list_relations()
        conflicts = self.repo.list_conflicts()

        # Entity nodes
        for ent in entities:
            g.add_node(
                f"entity:{ent.id}",
                node_type="ENTITY",
                raw_id=ent.id,
                label=ent.canonical_name,
                entity_type=ent.entity_type,
                aliases=ent.aliases,
            )

        # Source nodes
        for src_id, src in sources.items():
            g.add_node(
                f"source:{src_id}",
                node_type="SOURCE",
                raw_id=src_id,
                label=src.source_name,
                source_type=src.source_type,
                source_timestamp=src.source_timestamp,
            )

        # Context + Memory nodes
        seen_contexts = set()
        for mem in memories:
            ctx_node = f"context:{mem.context}"
            if mem.context not in seen_contexts:
                seen_contexts.add(mem.context)
                g.add_node(
                    ctx_node,
                    node_type="CONTEXT",
                    raw_id=mem.context,
                    label=mem.context,
                )

            mem_node = f"memory:{mem.id}"
            g.add_node(
                mem_node,
                node_type="MEMORY",
                raw_id=mem.id,
                label=f"{mem.attribute}: {mem.value}",
                entity_id=mem.entity_id,
                entity_name=mem.entity_name,
                attribute=mem.attribute,
                value=mem.value,
                context=mem.context,
                status=mem.status.value,
                valid_from=mem.valid_from,
                valid_to=mem.valid_to,
                confidence_score=mem.confidence_score,
            )

            # ENTITY -> MEMORY
            ent_node = f"entity:{mem.entity_id}"
            if ent_node in g:
                g.add_edge(ent_node, mem_node, edge_type="HAS_ATTRIBUTE", label=mem.attribute)

            # MEMORY -> SOURCE
            src_node = f"source:{mem.source_id}"
            if src_node in g:
                g.add_edge(mem_node, src_node, edge_type="SUPPORTED_BY", label="SUPPORTED_BY")

            # MEMORY -> CONTEXT
            g.add_edge(mem_node, ctx_node, edge_type="VALID_IN_CONTEXT", label=mem.context)

        # Memory-to-Memory relations
        for rel in relations:
            src_m = f"memory:{rel.source_memory_id}"
            dst_m = f"memory:{rel.target_memory_id}"
            if src_m in g and dst_m in g:
                g.add_edge(
                    src_m,
                    dst_m,
                    edge_type=rel.relation_type.value,
                    label=rel.relation_type.value,
                )

        # Conflict nodes & edges
        for conf in conflicts:
            conf_node = f"conflict:{conf.id}"
            g.add_node(
                conf_node,
                node_type="CONFLICT",
                raw_id=conf.id,
                label=f"Conflict ({conf.resolution_status.value})",
                conflict_type=conf.conflict_type,
                resolution_status=conf.resolution_status.value,
                explanation=conf.explanation,
            )
            ma = f"memory:{conf.memory_a_id}"
            mb = f"memory:{conf.memory_b_id}"
            if ma in g:
                g.add_edge(ma, conf_node, edge_type="CONFLICTS_WITH", label="CONFLICTS_WITH")
            if mb in g:
                g.add_edge(mb, conf_node, edge_type="CONFLICTS_WITH", label="CONFLICTS_WITH")
            if ma in g and mb in g and conf.resolution_status == ConflictStatus.UNRESOLVED:
                g.add_edge(ma, mb, edge_type="CONFLICTS_WITH", label="CONFLICTS_WITH")

        self.graph = g

    def get_entity_subgraph(self, entity_id: str) -> Dict[str, Any]:
        """Return nodes and edges centered on an entity and all its connected memories/sources/conflicts."""
        self.rebuild()
        ent_node = f"entity:{entity_id}"
        if ent_node not in self.graph:
            return {"nodes": [], "edges": []}

        selected_nodes = {ent_node}
        # 1-hop: memories of entity
        for _, target in self.graph.out_edges(ent_node):
            selected_nodes.add(target)
        # 2-hop: sources, contexts, related memories, conflicts attached to those memories
        for mem_node in list(selected_nodes):
            if mem_node.startswith("memory:"):
                for _, nbr in self.graph.out_edges(mem_node):
                    selected_nodes.add(nbr)
                for nbr, _ in self.graph.in_edges(mem_node):
                    selected_nodes.add(nbr)

        return self._serialize_nodes(selected_nodes)

    def get_full_graph(self) -> Dict[str, Any]:
        self.rebuild()
        return self._serialize_nodes(set(self.graph.nodes))

    def _serialize_nodes(self, node_ids: set[str]) -> Dict[str, Any]:
        nodes: List[Dict[str, Any]] = []
        for nid in sorted(node_ids):
            attrs = dict(self.graph.nodes[nid])
            nodes.append({"id": nid, **attrs})

        edges: List[Dict[str, Any]] = []
        seen_edges = set()
        for idx, (u, v, data) in enumerate(self.graph.edges(data=True)):
            if u in node_ids and v in node_ids:
                sig = (u, v, data.get("edge_type", ""))
                if sig in seen_edges:
                    continue
                seen_edges.add(sig)
                edges.append(
                    {
                        "id": f"edge-{idx}-{u}-{v}",
                        "source": u,
                        "target": v,
                        "edge_type": data.get("edge_type", "RELATED_TO"),
                        "label": data.get("label", ""),
                    }
                )

        return {"nodes": nodes, "edges": edges}
