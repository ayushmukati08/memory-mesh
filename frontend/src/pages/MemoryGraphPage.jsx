import React, { useEffect, useMemo, useState } from "react";
import {
  Background,
  Controls,
  MiniMap,
  ReactFlow,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { ArrowRight, Clock, Database, Eye, Network, RotateCcw, X } from "lucide-react";
import { api } from "../services/api";
import { useWorkspace } from "../context/WorkspaceContext";
import { layoutGraph, NODE_COLORS } from "../utils/graphLayout";
import { MemoryGraphNode } from "../components/MemoryGraphNode";
import { StatusBadge } from "../components/StatusBadge";
import { Button, EmptyState, ErrorBanner, SkeletonBlock } from "../components/UiPrimitives";

const NODE_TYPES = {
  memoryMeshNode: MemoryGraphNode,
};

const LEGEND_TYPES = ["ENTITY", "MEMORY", "CONTEXT", "SOURCE", "CONFLICT"];

export function MemoryGraphPage() {
  const { graphState, setGraphState, refreshKey, updateRouteParams, navigate } = useWorkspace();
  const { entities, selectedEntityId, statusFilter, searchText, graphData } = graphState;

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [selectedNodeId, setSelectedNodeId] = useState("");
  const [reloadNonce, setReloadNonce] = useState(0);

  useEffect(() => {
    let cancelled = false;
    api
      .listEntities()
      .then((res) => {
        if (!cancelled) {
          setGraphState((prev) => ({
            ...prev,
            entities: res.entities || [],
          }));
        }
      })
      .catch((err) => {
        if (!cancelled) setError(err?.message || "Failed to load entities for graph scope.");
      });
    return () => {
      cancelled = true;
    };
  }, [refreshKey, reloadNonce]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError("");
    const loader =
      selectedEntityId === "ALL"
        ? api.getFullGraph()
        : api.getEntityGraph(selectedEntityId);
    loader
      .then((res) => {
        if (!cancelled) {
          setGraphState((prev) => ({
            ...prev,
            graphData: res || { nodes: [], edges: [] },
            loadedKey: `${selectedEntityId}:${refreshKey}`,
          }));
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err?.message || "Failed to load memory graph.");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedEntityId, refreshKey, reloadNonce]);

  const updateGraphFilters = (patch) => {
    const next = {
      selectedEntityId: patch.selectedEntityId ?? selectedEntityId,
      statusFilter: patch.statusFilter ?? statusFilter,
      searchText: patch.searchText ?? searchText,
    };
    setGraphState((prev) => ({ ...prev, ...patch }));
    updateRouteParams({
      entity: next.selectedEntityId === "ALL" ? "" : next.selectedEntityId,
      status: next.statusFilter === "ALL" ? "" : next.statusFilter,
      q: next.searchText,
    });
  };

  const resetFilters = () => {
    setSelectedNodeId("");
    updateGraphFilters({
      selectedEntityId: "ALL",
      statusFilter: "ALL",
      searchText: "",
    });
  };

  const { flowNodes, flowEdges, nodeMap, neighborEdges } = useMemo(() => {
    const rawNodes = graphData.nodes || [];
    const rawEdges = graphData.edges || [];
    const query = (searchText || "").trim().toLowerCase();

    const visibleNodeIds = new Set();
    const map = new Map();
    const filteredNodes = rawNodes.filter((n) => {
      if (statusFilter !== "ALL" && n.node_type === "MEMORY" && n.status !== statusFilter) {
        return false;
      }
      if (query && n.node_type !== "ENTITY") {
        const labelMatch = String(n.label || "").toLowerCase().includes(query);
        const typeMatch = String(n.node_type || "").toLowerCase().includes(query);
        if (!labelMatch && !typeMatch) {
          return false;
        }
      }
      visibleNodeIds.add(n.id);
      map.set(n.id, n);
      return true;
    });

    const filteredEdges = rawEdges.filter(
      (e) => visibleNodeIds.has(e.source) && visibleNodeIds.has(e.target)
    );
    const activeSelection = visibleNodeIds.has(selectedNodeId) ? selectedNodeId : "";
    const layout = layoutGraph(filteredNodes, filteredEdges, {
      selectedNodeId: activeSelection,
    });

    const rels = activeSelection
      ? filteredEdges.filter((e) => e.source === activeSelection || e.target === activeSelection)
      : [];

    return {
      ...layout,
      nodeMap: map,
      neighborEdges: rels,
    };
  }, [graphData, statusFilter, searchText, selectedNodeId]);

  const selectedRawNode = selectedNodeId ? nodeMap.get(selectedNodeId) || null : null;
  const hasFilters = selectedEntityId !== "ALL" || statusFilter !== "ALL" || Boolean(searchText);

  return (
    <div className="space-y-5">
      {/* Control & Legend Header */}
      <section className="rounded-[12px] border border-[#E9E7E0] bg-[#F7F6F2] p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-start gap-2.5">
            <Network className="h-4 w-4 text-[#477B70] mt-0.5 shrink-0" aria-hidden="true" />
            <div>
              <h2 className="text-[14px] font-semibold text-[#292927]">Knowledge Topology</h2>
              <p className="text-xs text-[#68675F] mt-0.5">
                Click any node to highlight its neighborhood and inspect connected provenance edges.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <div className="flex items-center gap-1.5">
              <label htmlFor="graph-entity" className="text-xs text-[#68675F]">
                Scope:
              </label>
              <select
                id="graph-entity"
                value={selectedEntityId}
                onChange={(e) => updateGraphFilters({ selectedEntityId: e.target.value })}
                className="rounded-[8px] border border-[#E9E7E0] bg-[#FFFFFF] px-2.5 py-1.5 text-xs text-[#292927] min-h-[34px]"
              >
                <option value="ALL">Full Memory Graph</option>
                {entities.map((ent) => (
                  <option key={ent.id} value={ent.id}>
                    {ent.canonical_name}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex items-center gap-1.5">
              <label htmlFor="graph-status" className="text-xs text-[#68675F]">
                Status:
              </label>
              <select
                id="graph-status"
                value={statusFilter}
                onChange={(e) => updateGraphFilters({ statusFilter: e.target.value })}
                className="rounded-[8px] border border-[#E9E7E0] bg-[#FFFFFF] px-2.5 py-1.5 text-xs text-[#292927] min-h-[34px]"
              >
                <option value="ALL">All Statuses</option>
                <option value="ACTIVE">ACTIVE</option>
                <option value="HISTORICAL">HISTORICAL</option>
                <option value="DISPUTED">DISPUTED</option>
              </select>
            </div>

            <div className="flex items-center gap-1.5">
              <label htmlFor="graph-search" className="text-xs text-[#68675F]">
                Filter:
              </label>
              <input
                id="graph-search"
                type="text"
                value={searchText}
                onChange={(e) => updateGraphFilters({ searchText: e.target.value })}
                placeholder="Search nodes..."
                className="rounded-[8px] border border-[#E9E7E0] bg-[#FFFFFF] px-2.5 py-1.5 text-xs text-[#292927] placeholder:text-[#77766F] w-36 min-h-[34px]"
              />
            </div>

            {hasFilters && (
              <Button variant="ghost" size="xs" onClick={resetFilters}>
                <RotateCcw className="h-3 w-3" aria-hidden="true" />
                Reset
              </Button>
            )}
          </div>
        </div>

        {/* Semantic Legend */}
        <div className="flex flex-wrap items-center justify-between gap-2 pt-2.5 border-t border-[#E9E7E0] text-[11px]">
          <div className="flex flex-wrap items-center gap-2">
            {LEGEND_TYPES.map((t) => {
              const pal = NODE_COLORS[t];
              return (
                <span
                  key={t}
                  className="inline-flex items-center gap-1.5 rounded-[6px] border border-[#E9E7E0] bg-[#FFFFFF] px-2 py-0.5 text-[#5C5B55]"
                >
                  <span
                    className="h-2 w-2 rounded-full"
                    style={{ backgroundColor: pal.accent }}
                    aria-hidden="true"
                  />
                  {t}
                </span>
              );
            })}
          </div>
          <span className="mm-tabular text-[#68675F]">
            {flowNodes.length} nodes · {flowEdges.length} edges
          </span>
        </div>
      </section>

      <ErrorBanner message={error} onRetry={() => setReloadNonce((n) => n + 1)} />

      {/* Main Graph Viewport + Optional Node Inspector */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
        <div
          className={`${
            selectedRawNode ? "lg:col-span-8" : "lg:col-span-12"
          } h-[460px] sm:h-[580px] rounded-[12px] border border-[#E9E7E0] bg-[#FAF9F6] overflow-hidden`}
        >
          {loading && flowNodes.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center gap-3 p-6">
              <SkeletonBlock className="h-8 w-48" />
              <SkeletonBlock className="h-4 w-72" />
            </div>
          ) : flowNodes.length === 0 ? (
            <div className="flex h-full items-center justify-center p-6">
              <EmptyState
                icon={Network}
                title={
                  error
                    ? "Unable to load memory graph"
                    : !hasFilters && (graphData.nodes || []).length === 0
                    ? "No matching nodes — knowledge graph is empty"
                    : "No matching nodes in current graph filter"
                }
                description={
                  !hasFilters && (graphData.nodes || []).length === 0
                    ? "Ingest memories in Add Memory to populate entities, facts, sources, and relationships."
                    : "Adjust scope, status, or search text to inspect connected entities and memories."
                }
                action={
                  hasFilters ? (
                    <Button variant="secondary" size="sm" onClick={resetFilters}>
                      Reset filters
                    </Button>
                  ) : null
                }
              />
            </div>
          ) : (
            <ReactFlow
              nodes={flowNodes}
              edges={flowEdges}
              nodeTypes={NODE_TYPES}
              onlyRenderVisibleElements
              minZoom={0.2}
              maxZoom={1.8}
              onNodeClick={(_event, node) =>
                setSelectedNodeId((prev) => (prev === node.id ? "" : node.id))
              }
              onPaneClick={() => setSelectedNodeId("")}
              fitView
              fitViewOptions={{ padding: 0.22 }}
            >
              <Background color="#DCDAD1" gap={24} size={1} />
              <Controls />
              <MiniMap
                style={{ width: 152, height: 96 }}
                nodeColor={(n) => n.data?.palette?.accent || "#477B70"}
                nodeStrokeColor="#E9E7E0"
                nodeBorderRadius={4}
                maskColor="rgb(250 249 246 / 0.72)"
              />
            </ReactFlow>
          )}
        </div>

        {selectedRawNode && (
          <aside className="lg:col-span-4 rounded-[12px] border border-[#E9E7E0] bg-[#FFFFFF] p-4 flex flex-col gap-3 max-h-[580px] overflow-y-auto">
            <div className="flex items-start justify-between gap-2 pb-3 border-b border-[#EFECE6]">
              <div className="min-w-0 space-y-1">
                <div className="flex items-center gap-2">
                  <span className="rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider bg-[#F3F2EE] border border-[#E9E7E0] text-[#477B70]">
                    {selectedRawNode.node_type}
                  </span>
                  {selectedRawNode.status && <StatusBadge value={selectedRawNode.status} />}
                </div>
                <h3 className="text-sm font-semibold text-[#292927] break-words">
                  {selectedRawNode.label}
                </h3>
                <div className="text-[11px] mm-mono text-[#77766F] truncate">
                  {selectedRawNode.id}
                </div>
              </div>
              <button
                type="button"
                aria-label="Close node inspector"
                onClick={() => setSelectedNodeId("")}
                className="min-h-[28px] min-w-[28px] inline-flex items-center justify-center rounded-[6px] text-[#77766F] hover:bg-[#F3F2EE] hover:text-[#292927]"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>

            {/* Contextual Deep Links */}
            {selectedRawNode.node_type === "ENTITY" && (
              <div className="flex flex-wrap gap-2">
                <Button
                  variant="secondary"
                  size="xs"
                  onClick={() => navigate("/timeline", { entity: selectedRawNode.id })}
                >
                  <Clock className="h-3 w-3 text-[#477B70]" aria-hidden="true" />
                  Open Timeline
                </Button>
                <Button
                  variant="secondary"
                  size="xs"
                  onClick={() => navigate("/memories", { entity: selectedRawNode.label })}
                >
                  <Database className="h-3 w-3 text-[#477B70]" aria-hidden="true" />
                  Filter Explorer
                </Button>
              </div>
            )}

            {selectedRawNode.node_type === "MEMORY" && (
              <div>
                <Button
                  variant="secondary"
                  size="xs"
                  onClick={() => navigate("/memories", { memory: selectedRawNode.id })}
                >
                  <Eye className="h-3 w-3 text-[#477B70]" aria-hidden="true" />
                  Inspect Provenance
                </Button>
              </div>
            )}

            {/* Connected Edges */}
            <div className="space-y-2">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-[#68675F]">
                Connected Edges ({neighborEdges.length})
              </div>
              {neighborEdges.length === 0 ? (
                <p className="text-xs text-[#68675F]">No visible edges for this node.</p>
              ) : (
                <ul className="space-y-1.5">
                  {neighborEdges.map((edge) => {
                    const isOutgoing = edge.source === selectedRawNode.id;
                    const peerId = isOutgoing ? edge.target : edge.source;
                    const peer = nodeMap.get(peerId);
                    return (
                      <li key={edge.id}>
                        <button
                          type="button"
                          onClick={() => setSelectedNodeId(peerId)}
                          className="w-full rounded-[8px] border border-[#E9E7E0] bg-[#FAF9F6] px-3 py-2 text-left hover:border-[#DCDAD1] hover:bg-[#F3F2EE] transition-colors"
                        >
                          <div className="flex items-center justify-between gap-2 text-[10px] mm-mono text-[#68675F]">
                            <span>
                              {isOutgoing ? "OUTGOING" : "INCOMING"} · {edge.edge_type}
                            </span>
                            <ArrowRight className="h-3 w-3 shrink-0" aria-hidden="true" />
                          </div>
                          <div className="mt-0.5 text-xs font-medium text-[#292927] truncate">
                            {peer ? peer.label : peerId}
                          </div>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          </aside>
        )}
      </div>
    </div>
  );
}
