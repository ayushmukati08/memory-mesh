import React, { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, FileText, Scale } from "lucide-react";
import { api } from "../services/api";
import { useWorkspace } from "../context/WorkspaceContext";
import { StatusBadge } from "../components/StatusBadge";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { useToast } from "../components/ToastProvider";
import { Button, EmptyState, ErrorBanner, SkeletonList } from "../components/UiPrimitives";

const RESOLUTION_META = {
  keep_a: {
    label: "Keep Claim A (Supersede B)",
    title: "Keep Claim A & Supersede Claim B?",
    description:
      "Claim A will remain ACTIVE while Claim B transitions to HISTORICAL with an audit entry.",
    confirmLabel: "Keep Claim A",
    destructive: true,
  },
  keep_b: {
    label: "Keep Claim B (Supersede A)",
    title: "Keep Claim B & Supersede Claim A?",
    description:
      "Claim B will become ACTIVE while Claim A transitions to HISTORICAL with an audit entry.",
    confirmLabel: "Keep Claim B",
    destructive: true,
  },
  coexist: {
    label: "Allow Both to Coexist",
    title: "Allow Both Claims to Coexist?",
    description:
      "Both claims will be marked active in their respective contexts/scopes without superseding either record.",
    confirmLabel: "Allow Coexistence",
    destructive: false,
  },
  dismiss: {
    label: "Dismiss",
    title: "Dismiss Conflict Flag?",
    description:
      "The conflict will be marked DISMISSED while leaving underlying memory records unchanged.",
    confirmLabel: "Dismiss Conflict",
    destructive: true,
  },
};

export function ConflictExplorerPage() {
  const {
    conflictState,
    setConflictState,
    refreshKey,
    refreshStats,
    updateRouteParams,
  } = useWorkspace();
  const { statusFilter, conflicts } = conflictState;
  const { notify } = useToast();

  const [busyId, setBusyId] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [pendingAction, setPendingAction] = useState(null);

  const loadConflicts = async (status = statusFilter) => {
    setError("");
    setLoading(true);
    try {
      const res = await api.listConflicts(status);
      setConflictState((prev) => ({
        ...prev,
        conflicts: res.conflicts || [],
        loaded: true,
      }));
    } catch (err) {
      setError(err.message || "Failed to load conflicts.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadConflicts(statusFilter);
  }, [refreshKey, statusFilter]);

  const handleStatusChange = (nextStatus) => {
    setConflictState((prev) => ({
      ...prev,
      statusFilter: nextStatus,
    }));
    updateRouteParams({ status: nextStatus });
  };

  const executeResolve = async () => {
    if (!pendingAction) return;
    const { conflictId, resolution } = pendingAction;
    setBusyId(conflictId);
    setError("");
    try {
      await api.resolveConflict(conflictId, {
        resolution,
        explanation: `Resolved via Conflict Explorer (${resolution})`,
      });
      setPendingAction(null);
      await loadConflicts(statusFilter);
      refreshStats();
      notify({
        title: "Conflict updated",
        description: RESOLUTION_META[resolution]?.label || resolution,
        tone: "success",
      });
    } catch (err) {
      setError(err.message || "Failed to resolve conflict.");
    } finally {
      setBusyId("");
    }
  };

  const unresolvedCount = conflicts.filter((c) => c.resolution_status === "UNRESOLVED").length;

  return (
    <div className="space-y-4">
      {/* Header & Filter Bar */}
      <section className="rounded-[12px] border border-[#202534] bg-[#12151d] p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-2.5">
          <Scale className="h-4 w-4 text-rose-400 mt-0.5 shrink-0" aria-hidden="true" />
          <div>
            <h2 className="text-[14px] font-semibold text-[#f1f4f9]">
              Conflict Comparison &amp; Resolution
            </h2>
            <p className="text-xs text-[#8a94aa] mt-0.5">
              Compare competing facts, inspect original source quotes, and record explicit resolution decisions.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2.5">
          <span className="mm-tabular text-xs text-[#8a94aa]">
            {conflicts.length} shown ({unresolvedCount} unresolved)
          </span>
          <div className="flex items-center gap-2">
            <label htmlFor="conflict-status-filter" className="text-xs text-[#8a94aa]">
              Show:
            </label>
            <select
              id="conflict-status-filter"
              value={statusFilter}
              onChange={(e) => handleStatusChange(e.target.value)}
              className="rounded-[8px] border border-[#32394f] bg-[#0b0d13] px-3 py-1.5 text-xs text-[#f1f4f9] min-h-[34px]"
            >
              <option value="UNRESOLVED">Unresolved Only</option>
              <option value="all">All Conflicts</option>
            </select>
          </div>
        </div>
      </section>

      <ErrorBanner message={error} onRetry={() => loadConflicts(statusFilter)} />

      {loading && conflicts.length === 0 ? (
        <SkeletonList rows={2} />
      ) : conflicts.length === 0 ? (
        <EmptyState
          icon={CheckCircle2}
          title="No conflicts in this view"
          description={
            statusFilter === "UNRESOLVED"
              ? "All detected contradictions have been resolved or dismissed."
              : "No contradiction flags have been recorded yet."
          }
          action={
            statusFilter === "UNRESOLVED" ? (
              <Button variant="secondary" size="sm" onClick={() => handleStatusChange("all")}>
                View All Conflicts
              </Button>
            ) : null
          }
        />
      ) : (
        <div className="space-y-4">
          {conflicts.map((c) => {
            const isUnresolved = c.resolution_status === "UNRESOLVED";
            return (
              <article
                key={c.id}
                className={`rounded-[12px] border bg-[#12151d] p-5 space-y-4 ${
                  isUnresolved ? "border-rose-500/35" : "border-[#202534]"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-[#202534]">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge value={c.resolution_status} />
                    <span className="mm-mono rounded-[6px] border border-[#252b3b] bg-[#0b0d13] px-2 py-0.5 text-[11px] text-[#b6c0d4]">
                      {c.conflict_type}
                    </span>
                  </div>
                  <span className="mm-mono mm-tabular text-[11px] text-[#8a94aa]">
                    {c.created_at}
                  </span>
                </div>

                {c.explanation && (
                  <p className="text-xs text-[#d6deeb] leading-relaxed">{c.explanation}</p>
                )}

                <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
                  {[
                    {
                      label: "Claim A (Existing)",
                      mem: c.memory_a,
                      src: c.source_a,
                      accent: "border-[#2b3246]",
                    },
                    {
                      label: "Claim B (Incoming)",
                      mem: c.memory_b,
                      src: c.source_b,
                      accent: "border-[#2b3246]",
                    },
                  ].map(({ label, mem, src, accent }) => (
                    <div
                      key={label}
                      className={`rounded-[10px] border ${accent} bg-[#0b0d13] p-4 space-y-2.5 text-xs`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[11px] font-semibold uppercase tracking-wider text-[#8a94aa]">
                          {label}
                        </span>
                        {mem && <StatusBadge value={mem.status} />}
                      </div>

                      {mem ? (
                        <>
                          <div className="space-y-1">
                            <div className="text-xs text-[#8a94aa]">
                              {mem.entity_name || mem.entity_id} ·{" "}
                              <span className="mm-mono text-[#5ea2ff]">{mem.attribute}</span>
                            </div>
                            <div className="rounded-[7px] border border-[#202534] bg-[#12151d] px-3 py-2 text-sm font-semibold text-[#f1f4f9]">
                              {mem.value}
                            </div>
                          </div>

                          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-[#8a94aa] mm-tabular">
                            <span>
                              Context: <strong className="text-[#d6deeb] font-medium">{mem.context}</strong>
                            </span>
                            <span>
                              Confidence:{" "}
                              <strong className="mm-mono text-[#d6deeb] font-medium">
                                {Number(mem.confidence_score).toFixed(2)}
                              </strong>
                            </span>
                            <span className="mm-mono">
                              {mem.valid_from || "Unspecified"} → {mem.valid_to || "Present"}
                            </span>
                          </div>

                          {src && (
                            <div className="pt-2 border-t border-[#1d2230] space-y-1.5">
                              <div className="flex items-center gap-1.5 text-[11px] text-[#b6c0d4]">
                                <FileText className="h-3 w-3 text-[#8a94aa]" aria-hidden="true" />
                                <span className="font-medium text-[#f1f4f9]">{src.source_name}</span>
                                <span className="mm-mono text-[#8a94aa]">({src.source_type})</span>
                              </div>
                              <blockquote className="rounded-[6px] border-s-2 border-[#32394f] bg-[#12151d] px-2.5 py-1.5 text-[11px] text-[#b6c0d4] italic leading-relaxed">
                                &ldquo;{src.original_content}&rdquo;
                              </blockquote>
                            </div>
                          )}
                        </>
                      ) : (
                        <div className="text-[#8a94aa]">Memory record unavailable</div>
                      )}
                    </div>
                  ))}
                </div>

                {isUnresolved && (
                  <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-[#202534]">
                    <Button
                      variant="secondary"
                      size="xs"
                      disabled={busyId === c.id}
                      onClick={() => setPendingAction({ conflictId: c.id, resolution: "keep_a" })}
                      className="border-emerald-500/35 text-emerald-200 hover:bg-emerald-500/15"
                    >
                      Keep Claim A (Supersede B)
                    </Button>
                    <Button
                      variant="secondary"
                      size="xs"
                      disabled={busyId === c.id}
                      onClick={() => setPendingAction({ conflictId: c.id, resolution: "keep_b" })}
                      className="border-[#5ea2ff]/40 text-[#8fc0ff] hover:bg-[#5ea2ff]/15"
                    >
                      Keep Claim B (Supersede A)
                    </Button>
                    <Button
                      variant="secondary"
                      size="xs"
                      disabled={busyId === c.id}
                      onClick={() => setPendingAction({ conflictId: c.id, resolution: "coexist" })}
                      className="border-teal-400/35 text-teal-200 hover:bg-teal-500/15"
                    >
                      Allow Both to Coexist
                    </Button>
                    <Button
                      variant="ghost"
                      size="xs"
                      disabled={busyId === c.id}
                      onClick={() => setPendingAction({ conflictId: c.id, resolution: "dismiss" })}
                    >
                      Dismiss
                    </Button>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}

      <ConfirmDialog
        open={Boolean(pendingAction)}
        title={pendingAction ? RESOLUTION_META[pendingAction.resolution]?.title : ""}
        message={pendingAction ? RESOLUTION_META[pendingAction.resolution]?.description : ""}
        confirmLabel={
          pendingAction ? RESOLUTION_META[pendingAction.resolution]?.confirmLabel : "Confirm"
        }
        destructive={Boolean(
          pendingAction && RESOLUTION_META[pendingAction.resolution]?.destructive
        )}
        busy={Boolean(busyId)}
        onCancel={() => setPendingAction(null)}
        onConfirm={executeResolve}
      />
    </div>
  );
}
