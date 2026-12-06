import React, { useEffect, useMemo, useState } from "react";
import { CheckCircle2, Clock, FileText, GitCommitHorizontal, History, X } from "lucide-react";
import { api } from "../services/api";
import { useWorkspace } from "../context/WorkspaceContext";
import { StatusBadge } from "../components/StatusBadge";
import { Button, EmptyState, ErrorBanner, SkeletonList } from "../components/UiPrimitives";

export function MemoryTimelinePage() {
  const { timelineState, setTimelineState, refreshKey, updateRouteParams } = useWorkspace();
  const { entities, selectedEntityId, dateFilter, timelineData } = timelineState;

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [reloadNonce, setReloadNonce] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setError("");
    api
      .listEntities()
      .then((res) => {
        if (cancelled) return;
        const list = res.entities || [];
        let nextEntityId = selectedEntityId;
        if (list.length > 0 && (!nextEntityId || !list.some((e) => e.id === nextEntityId))) {
          nextEntityId = list[0].id;
        }
        setTimelineState((prev) => ({
          ...prev,
          entities: list,
          selectedEntityId: nextEntityId,
          loadedEntities: true,
        }));
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err?.message || "Failed to load entities.");
      });
    return () => {
      cancelled = true;
    };
  }, [refreshKey, reloadNonce]);

  useEffect(() => {
    if (!selectedEntityId) {
      setTimelineState((prev) => ({ ...prev, timelineData: null }));
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError("");
    api
      .getEntityHistory(selectedEntityId)
      .then((res) => {
        if (cancelled) return;
        setTimelineState((prev) => ({ ...prev, timelineData: res }));
      })
      .catch((err) => {
        if (cancelled) return;
        setTimelineState((prev) => ({ ...prev, timelineData: null }));
        setError(err?.message || "Failed to load entity timeline.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedEntityId, refreshKey, reloadNonce]);

  const handleEntityChange = (nextEntityId) => {
    setTimelineState((prev) => ({ ...prev, selectedEntityId: nextEntityId }));
    updateRouteParams({ entity: nextEntityId, date: dateFilter });
  };

  const handleDateFilterChange = (nextDate) => {
    setTimelineState((prev) => ({ ...prev, dateFilter: nextDate }));
    updateRouteParams({ entity: selectedEntityId, date: nextDate });
  };

  const filteredTimelineByAttr = useMemo(() => {
    const raw = timelineData?.timeline_by_attribute || {};
    const q = (dateFilter || "").trim().toLowerCase();
    if (!q) return raw;
    const filtered = {};
    Object.entries(raw).forEach(([attr, items]) => {
      const matched = items.filter((item) => {
        const hay = `${item.valid_from || ""} ${item.valid_to || ""} ${item.observed_at || ""}`.toLowerCase();
        return hay.includes(q);
      });
      if (matched.length > 0) {
        filtered[attr] = matched;
      }
    });
    return filtered;
  }, [timelineData, dateFilter]);

  const totalEvents = useMemo(
    () => Object.values(filteredTimelineByAttr).reduce((acc, list) => acc + list.length, 0),
    [filteredTimelineByAttr]
  );

  return (
    <div className="space-y-4">
      {/* Toolbar */}
      <section className="rounded-[12px] border border-[#202534] bg-[#12151d] p-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-start gap-2.5">
          <Clock className="h-4 w-4 text-[#5ea2ff] mt-0.5 shrink-0" aria-hidden="true" />
          <div>
            <h2 className="text-[14px] font-semibold text-[#f1f4f9]">Attribute Chronology</h2>
            <p className="text-xs text-[#8a94aa] mt-0.5">
              Compare active state against superseded historical values derived from SQLite validity intervals.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2">
            <label htmlFor="timeline-entity" className="text-xs text-[#8a94aa]">
              Entity:
            </label>
            <select
              id="timeline-entity"
              value={selectedEntityId}
              onChange={(e) => handleEntityChange(e.target.value)}
              className="rounded-[8px] border border-[#32394f] bg-[#0b0d13] px-3 py-1.5 text-xs text-[#f1f4f9] min-w-[200px] min-h-[34px]"
            >
              {entities.length === 0 ? (
                <option value="">No entities stored yet</option>
              ) : (
                entities.map((ent) => (
                  <option key={ent.id} value={ent.id}>
                    {ent.canonical_name} ({ent.entity_type})
                  </option>
                ))
              )}
            </select>
          </div>

          <div className="flex items-center gap-1.5">
            <label htmlFor="timeline-date-filter" className="text-xs text-[#8a94aa]">
              Date:
            </label>
            <div className="relative flex items-center">
              <input
                id="timeline-date-filter"
                type="text"
                value={dateFilter}
                onChange={(e) => handleDateFilterChange(e.target.value)}
                placeholder="e.g. 2026-04"
                className="rounded-[8px] border border-[#32394f] bg-[#0b0d13] px-3 py-1.5 text-xs text-[#f1f4f9] placeholder:text-[#6f788f] w-36 min-h-[34px]"
              />
              {dateFilter && (
                <button
                  type="button"
                  aria-label="Clear date filter"
                  onClick={() => handleDateFilterChange("")}
                  className="ms-1 min-h-[28px] min-w-[28px] inline-flex items-center justify-center rounded-[6px] text-[#8a94aa] hover:bg-[#1c212f] hover:text-white"
                >
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              )}
            </div>
          </div>

          {timelineData && (
            <span className="mm-tabular text-xs text-[#8a94aa]">
              {Object.keys(filteredTimelineByAttr).length} attributes · {totalEvents} records
            </span>
          )}
        </div>
      </section>

      <ErrorBanner message={error} onRetry={() => setReloadNonce((n) => n + 1)} />

      {loading && !timelineData ? (
        <SkeletonList rows={3} />
      ) : !timelineData || Object.keys(filteredTimelineByAttr).length === 0 ? (
        <EmptyState
          icon={Clock}
          title={
            dateFilter
              ? "No timeline events match the selected date filter"
              : "No timeline events for this entity"
          }
          description={
            dateFilter
              ? `No validity or observation dates matched "${dateFilter}".`
              : "Select an entity with stored memories to view its temporal evolution."
          }
          action={
            dateFilter ? (
              <Button variant="secondary" size="sm" onClick={() => handleDateFilterChange("")}>
                Clear date filter
              </Button>
            ) : null
          }
        />
      ) : (
        <div className="space-y-4">
          {Object.entries(filteredTimelineByAttr).map(([attr, items]) => (
            <section
              key={attr}
              className="rounded-[12px] border border-[#202534] bg-[#12151d] p-5"
            >
              <div className="flex items-center justify-between gap-2 pb-3 mb-4 border-b border-[#202534]">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[#8a94aa]">
                  Attribute: <span className="mm-mono text-[13px] text-[#5ea2ff] lowercase">{attr}</span>
                </h3>
                <span className="mm-tabular text-[11px] text-[#8a94aa]">
                  {items.length} event{items.length === 1 ? "" : "s"}
                </span>
              </div>

              <ol className="relative border-s border-[#283044] ms-3 space-y-4">
                {items.map((item) => {
                  const isActive = item.status === "ACTIVE";
                  const isDisputed = item.status === "DISPUTED";
                  const isHistorical = item.status === "HISTORICAL";

                  const nodeStyle = isActive
                    ? "border-emerald-400/70 bg-[#121918] text-emerald-400"
                    : isDisputed
                    ? "border-rose-400/70 bg-[#1b1216] text-rose-400"
                    : "border-[#3b435c] bg-[#12151d] text-[#8a94aa]";

                  const cardStyle = isActive
                    ? "border-emerald-500/30 bg-[#0e1514]"
                    : isDisputed
                    ? "border-rose-500/35 bg-[#171014]"
                    : "border-[#202534] bg-[#0b0d13]";

                  return (
                    <li key={item.id} className="ms-6">
                      <span
                        className={`absolute -start-3 flex h-6 w-6 items-center justify-center rounded-full border ${nodeStyle}`}
                      >
                        {isActive ? (
                          <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                        ) : isHistorical ? (
                          <History className="h-3 w-3" aria-hidden="true" />
                        ) : (
                          <GitCommitHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
                        )}
                      </span>

                      <div className={`rounded-[10px] border p-3.5 space-y-2 ${cardStyle}`}>
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div
                            className={`text-[15px] font-semibold ${
                              isHistorical ? "text-[#9ca6bd]" : "text-[#f1f4f9]"
                            }`}
                          >
                            {item.value}
                          </div>
                          <div className="flex items-center gap-2">
                            <span className="rounded-[6px] border border-[#252b3b] bg-[#12151d] px-2 py-0.5 text-[11px] text-[#b6c0d4]">
                              context: {item.context}
                            </span>
                            <StatusBadge value={item.status} />
                          </div>
                        </div>

                        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-[11px] text-[#8a94aa] mm-tabular">
                          <div>
                            Valid From:{" "}
                            <span className="mm-mono text-[#d6deeb]">
                              {item.valid_from || "Unspecified"}
                            </span>
                          </div>
                          <div>
                            Valid To:{" "}
                            <span className="mm-mono text-[#d6deeb]">
                              {item.valid_to || "Current / Open"}
                            </span>
                          </div>
                          <div className="flex items-center gap-1 min-w-0">
                            <FileText className="h-3 w-3 shrink-0" aria-hidden="true" />
                            <span className="truncate text-[#d6deeb]">
                              {item.source_name || item.source_type}
                            </span>
                          </div>
                        </div>
                      </div>
                    </li>
                  );
                })}
              </ol>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
