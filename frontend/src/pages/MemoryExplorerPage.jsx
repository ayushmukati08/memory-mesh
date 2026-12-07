import React, { useEffect, useMemo, useState } from "react";
import { Database, Eye, Filter, RotateCcw } from "lucide-react";
import { api } from "../services/api";
import { useWorkspace } from "../context/WorkspaceContext";
import { StatusBadge } from "../components/StatusBadge";
import { ProvenanceDialog } from "../components/ProvenanceDialog";
import { Button, EmptyState, ErrorBanner, SkeletonTable } from "../components/UiPrimitives";
import { formatTemporalValue } from "../utils/formatDate";

const EMPTY_FILTERS = {
  entity: "",
  attribute: "",
  status: "",
  context: "",
  date: "",
};

export function MemoryExplorerPage() {
  const { explorerState, setExplorerState, refreshKey, route, search, updateRouteParams } =
    useWorkspace();
  const { filters, memories, entities, selectedMemoryId, selectedDetail } = explorerState;

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const activeFilterCount = useMemo(
    () => Object.values(filters).filter((v) => String(v || "").trim().length > 0).length,
    [filters]
  );

  const loadData = async (activeFilters = filters) => {
    setLoading(true);
    setError("");
    try {
      const [memRes, entRes] = await Promise.all([
        api.listMemories(activeFilters),
        api.listEntities(),
      ]);
      setExplorerState((prev) => ({
        ...prev,
        memories: memRes.memories || [],
        entities: entRes.entities || [],
        loaded: true,
      }));
    } catch (err) {
      setError(err?.message || "Failed to load stored memories.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData(filters);
  }, [refreshKey, route === "/memories" ? search : ""]);

  useEffect(() => {
    if (!selectedMemoryId) {
      if (selectedDetail) {
        setExplorerState((prev) => ({ ...prev, selectedDetail: null }));
      }
      return;
    }
    if (selectedDetail?.memory?.id === selectedMemoryId) {
      return;
    }
    api
      .getMemoryDetail(selectedMemoryId)
      .then((detail) => {
        setExplorerState((prev) => ({ ...prev, selectedDetail: detail }));
      })
      .catch((err) => {
        setError(err?.message || "Failed to load memory provenance details.");
      });
  }, [selectedMemoryId]);

  const setFilterField = (field, val) => {
    setExplorerState((prev) => ({
      ...prev,
      filters: {
        ...prev.filters,
        [field]: val,
      },
    }));
  };

  const syncUrl = (nextFilters, nextMemoryId = selectedMemoryId) => {
    updateRouteParams({
      ...nextFilters,
      memory: nextMemoryId || "",
    });
  };

  const handleFilterSubmit = (e) => {
    e.preventDefault();
    syncUrl(filters, selectedMemoryId);
    loadData(filters);
  };

  const resetFilters = () => {
    setExplorerState((prev) => ({
      ...prev,
      filters: EMPTY_FILTERS,
    }));
    syncUrl(EMPTY_FILTERS, selectedMemoryId);
    loadData(EMPTY_FILTERS);
  };

  const inspectProvenance = async (memoryId) => {
    setError("");
    try {
      const detail = await api.getMemoryDetail(memoryId);
      setExplorerState((prev) => ({
        ...prev,
        selectedMemoryId: memoryId,
        selectedDetail: detail,
      }));
      syncUrl(filters, memoryId);
    } catch (err) {
      setError(err?.message || "Failed to load memory provenance details.");
    }
  };

  const closeProvenance = () => {
    setExplorerState((prev) => ({
      ...prev,
      selectedMemoryId: "",
      selectedDetail: null,
    }));
    syncUrl(filters, "");
  };

  return (
    <div className="space-y-5">
      {/* Flat Filter Toolbar */}
      <section className="rounded-[12px] border border-[#E9E7E0] bg-[#F7F6F2] p-4">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div className="flex items-center gap-2">
            <Database className="h-4 w-4 text-[#477B70]" aria-hidden="true" />
            <h2 className="text-[14px] font-semibold text-[#292927]">Structured Memory Records</h2>
            {activeFilterCount > 0 && (
              <span className="mm-tabular rounded-full border border-[#B8D2C6] bg-[#E8F0EC] px-2 py-0.5 text-[10px] font-medium text-[#2F584F]">
                {activeFilterCount} filter{activeFilterCount === 1 ? "" : "s"} active
              </span>
            )}
          </div>
          <span className="mm-tabular text-xs text-[#68675F]">
            {entities.length} entities · {memories.length} memories shown
          </span>
        </div>

        <search>
          <form onSubmit={handleFilterSubmit} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5">
            <div>
              <label htmlFor="flt-entity" className="block text-[11px] text-[#68675F] mb-1">
                Entity
              </label>
              <input
                id="flt-entity"
                name="entity"
                type="text"
                value={filters.entity}
                onChange={(e) => setFilterField("entity", e.target.value)}
                placeholder="e.g. Project Atlas"
                className="w-full rounded-[8px] border border-[#E9E7E0] bg-[#FFFFFF] px-2.5 py-1.5 text-xs text-[#292927] placeholder:text-[#77766F] min-h-[34px]"
              />
            </div>
            <div>
              <label htmlFor="flt-attr" className="block text-[11px] text-[#68675F] mb-1">
                Attribute
              </label>
              <input
                id="flt-attr"
                name="attribute"
                type="text"
                value={filters.attribute}
                onChange={(e) => setFilterField("attribute", e.target.value)}
                placeholder="project_lead"
                className="w-full rounded-[8px] border border-[#E9E7E0] bg-[#FFFFFF] px-2.5 py-1.5 text-xs text-[#292927] placeholder:text-[#77766F] min-h-[34px]"
              />
            </div>
            <div>
              <label htmlFor="flt-status" className="block text-[11px] text-[#68675F] mb-1">
                Status
              </label>
              <select
                id="flt-status"
                name="status"
                value={filters.status}
                onChange={(e) => setFilterField("status", e.target.value)}
                className="w-full rounded-[8px] border border-[#E9E7E0] bg-[#FFFFFF] px-2.5 py-1.5 text-xs text-[#292927] min-h-[34px]"
              >
                <option value="">All Statuses</option>
                <option value="ACTIVE">ACTIVE</option>
                <option value="HISTORICAL">HISTORICAL</option>
                <option value="DISPUTED">DISPUTED</option>
                <option value="UNCERTAIN">UNCERTAIN</option>
              </select>
            </div>
            <div>
              <label htmlFor="flt-ctx" className="block text-[11px] text-[#68675F] mb-1">
                Context
              </label>
              <input
                id="flt-ctx"
                name="context"
                type="text"
                value={filters.context}
                onChange={(e) => setFilterField("context", e.target.value)}
                placeholder="general"
                className="w-full rounded-[8px] border border-[#E9E7E0] bg-[#FFFFFF] px-2.5 py-1.5 text-xs text-[#292927] placeholder:text-[#77766F] min-h-[34px]"
              />
            </div>
            <div>
              <label htmlFor="flt-date" className="block text-[11px] text-[#68675F] mb-1">
                Valid On Date
              </label>
              <input
                id="flt-date"
                name="date"
                type="text"
                value={filters.date}
                onChange={(e) => setFilterField("date", e.target.value)}
                placeholder="2026-02-15 or February"
                className="w-full rounded-[8px] border border-[#E9E7E0] bg-[#FFFFFF] px-2.5 py-1.5 text-xs text-[#292927] placeholder:text-[#77766F] min-h-[34px]"
              />
            </div>
            <div className="flex items-end gap-2">
              <Button variant="primary" size="sm" type="submit" className="flex-1">
                <Filter className="h-3.5 w-3.5" aria-hidden="true" />
                Filter
              </Button>
              <Button variant="secondary" size="sm" type="button" onClick={resetFilters}>
                Reset
              </Button>
            </div>
          </form>
        </search>
      </section>

      <ErrorBanner message={error} onRetry={() => loadData(filters)} />

      {/* Clean Notion-style Data Table */}
      <section className="rounded-[12px] border border-[#E9E7E0] bg-[#FFFFFF] overflow-hidden">
        {loading && memories.length === 0 ? (
          <SkeletonTable rows={6} cols={6} />
        ) : memories.length === 0 ? (
          <div className="p-4">
            <EmptyState
              icon={Database}
              title="No stored memories match the current filter"
              description="Try broadening your entity, attribute, status, or validity date filters."
              action={
                activeFilterCount > 0 ? (
                  <Button variant="secondary" size="sm" onClick={resetFilters}>
                    <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                    Clear filters
                  </Button>
                ) : null
              }
            />
          </div>
        ) : (
          <div
            tabIndex={0}
            role="region"
            aria-labelledby="memory-table-caption"
            className="memory-table-wrapper"
          >
            <table className="memory-table text-left text-[13px]">
              <caption id="memory-table-caption" className="sr-only">
                Stored structured memories with validity dates, provenance, confidence, and status
              </caption>
              <thead className="bg-[#FAF9F6] text-[11px] font-semibold uppercase tracking-wider text-[#68675F] border-b border-[#E9E7E0]">
                <tr>
                  <th scope="col" className="py-2.5 px-3.5 bg-[#FAF9F6]">Entity</th>
                  <th scope="col" className="py-2.5 px-3 bg-[#FAF9F6]">Attribute</th>
                  <th scope="col" className="py-2.5 px-3 bg-[#FAF9F6]">Value</th>
                  <th scope="col" className="py-2.5 px-3 bg-[#FAF9F6]">Context</th>
                  <th scope="col" className="py-2.5 px-3 bg-[#FAF9F6]">Validity</th>
                  <th scope="col" className="py-2.5 px-3 bg-[#FAF9F6]">Source</th>
                  <th scope="col" className="py-2.5 px-3 bg-[#FAF9F6]">Confidence</th>
                  <th scope="col" className="py-2.5 px-3 bg-[#FAF9F6]">Status</th>
                  <th scope="col" className="py-2.5 px-3.5 bg-[#FAF9F6] text-right">Inspect</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EFECE6]">
                {memories.map((m) => {
                  const selected = selectedMemoryId === m.id;
                  const conf = Number(m.confidence_score || 0);
                  const muted = m.status === "HISTORICAL";
                  return (
                    <tr
                      key={m.id}
                      className={`transition-colors ${
                        selected
                          ? "bg-[#E8F0EC]"
                          : muted
                          ? "bg-[#FAF9F6]/70 hover:bg-[#F3F2EE]"
                          : "hover:bg-[#FAF9F6]"
                      }`}
                    >
                      <th
                        scope="row"
                        className={`py-3 px-3.5 font-medium text-[#292927] whitespace-nowrap ${
                          selected ? "bg-[#E8F0EC]" : "bg-[#FFFFFF]"
                        }`}
                      >
                        {m.entity_name || m.entity_id}
                      </th>
                      <td data-label="Attribute" className="py-3 px-3 mm-mono text-xs text-[#477B70]">
                        {m.attribute}
                      </td>
                      <td
                        data-label="Value"
                        className={`py-3 px-3 font-medium ${
                          muted ? "text-[#68675F]" : "text-[#292927]"
                        }`}
                      >
                        {m.value}
                      </td>
                      <td data-label="Context" className="py-3 px-3 text-xs">
                        <span className="rounded-[6px] border border-[#E9E7E0] bg-[#FAF9F6] px-2 py-0.5 text-[#52514B]">
                          {m.context}
                        </span>
                      </td>
                      <td
                        data-label="Validity"
                        title={`${m.valid_from || "Unspecified"} → ${m.valid_to || "Present"}`}
                        className="py-3 px-3 mm-mono mm-tabular text-[11px] text-[#5C5B55] whitespace-nowrap"
                      >
                        {formatTemporalValue(m.valid_from, "—")} → {formatTemporalValue(m.valid_to, "Present")}
                      </td>
                      <td data-label="Source" className="py-3 px-3 text-xs text-[#45443E]">
                        {m.source_name || m.source_type || m.source_id.slice(0, 8)}
                      </td>
                      <td data-label="Confidence" className="py-3 px-3 mm-mono mm-tabular text-xs font-medium text-[#3D3C38]">
                        {conf.toFixed(2)}
                      </td>
                      <td data-label="Status" className="py-3 px-3">
                        <StatusBadge value={m.status} />
                      </td>
                      <td data-label="Inspect" className="py-3 px-3.5 text-right whitespace-nowrap">
                        <Button
                          variant="secondary"
                          size="xs"
                          onClick={() => inspectProvenance(m.id)}
                        >
                          <Eye className="h-3 w-3 text-[#68675F]" aria-hidden="true" />
                          Provenance
                        </Button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <ProvenanceDialog detail={selectedDetail} onClose={closeProvenance} />
    </div>
  );
}
