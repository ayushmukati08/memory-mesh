import React, { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, FileText, Scale } from "lucide-react";
import { api } from "../services/api";
import { useWorkspace } from "../context/WorkspaceContext";
import { StatusBadge } from "../components/StatusBadge";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { useToast } from "../components/ToastProvider";
import { Button, EmptyState, ErrorBanner, SkeletonList } from "../components/UiPrimitives";
import { formatTemporalValue } from "../utils/formatDate";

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
    <div className="space-y-5">
      {/* Header & Filter Bar */}
      <section className="rounded-[12px] border border-[#E9E7E0] bg-[#F7F6F2] p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-2.5">
          <Scale className="h-4 w-4 text-[#9F3D36] mt-0.5 shrink-0" aria-hidden="true" />
          <div>
            <h2 className="text-[14px] font-semibold text-[#292927]">
              Conflict Comparison &amp; Resolution
            </h2>
            <p className="text-xs text-[#77766F] mt-0.5">
              Compare competing facts, inspect original source quotes, and record explicit resolution decisions.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2.5">
          <span className="mm-tabular text-xs text-[#77766F]">
            {conflicts.length} shown ({unresolvedCount} unresolved)
          </span>
          <div className="flex items-center gap-2">
            <label htmlFor="conflict-status-filter" className="text-xs text-[#77766F]">
              Show:
            </label>
            <select
              id="conflict-status-filter"
              value={statusFilter}
              onChange={(e) => handleStatusChange(e.target.value)}
              className="rounded-[8px] border border-[#E9E7E0] bg-[#FFFFFF] px-3 py-1.5 text-xs text-[#292927] min-h-[34px]"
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
                className={`rounded-[12px] border bg-[#FFFFFF] p-5 space-y-4 ${
                  isUnresolved ? "border-[#EAC4C1]" : "border-[#E9E7E0]"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-[#EFECE6]">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge value={c.resolution_status} />
                    <span className="mm-mono rounded-[6px] border border-[#E9E7E0] bg-[#FAF9F6] px-2 py-0.5 text-[11px] text-[#5C5B55]">
                      {c.conflict_type}
                    </span>
                  </div>
                  <span
                    title={c.created_at}
                    className="mm-mono mm-tabular text-[11px] text-[#68675F]"
                  >
                    {formatTemporalValue(c.created_at, "")}
                  </span>
                </div>

                {c.explanation && (
                  <p className="text-xs text-[#5C5B55] leading-relaxed">{c.explanation}</p>
                )}

                <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
                  {[
                    {
                      label: "Claim A (Existing)",
                      mem: c.memory_a,
                      src: c.source_a,
                    },
                    {
                      label: "Claim B (Incoming)",
                      mem: c.memory_b,
                      src: c.source_b,
                    },
                  ].map(({ label, mem, src }) => (
                    <div
                      key={label}
                      className="rounded-[10px] border border-[#E9E7E0] bg-[#FAF9F6] p-4 space-y-2.5 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[11px] font-semibold uppercase tracking-wider text-[#68675F]">
                          {label}
                        </span>
                        {mem && <StatusBadge value={mem.status} />}
                      </div>

                      {mem ? (
                        <>
                          <div className="space-y-1">
                            <div className="text-xs text-[#68675F]">
                              {mem.entity_name || mem.entity_id} ·{" "}
                              <span className="mm-mono text-[#477B70]">{mem.attribute}</span>
                            </div>
                            <div className="rounded-[7px] border border-[#E9E7E0] bg-[#FFFFFF] px-3 py-2 text-sm font-semibold text-[#292927]">
                              {mem.value}
                            </div>
                          </div>

                          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-[#68675F] mm-tabular">
                            <span>
                              Context: <strong className="text-[#292927] font-medium">{mem.context}</strong>
                            </span>
                            <span>
                              Confidence:{" "}
                              <strong className="mm-mono text-[#292927] font-medium">
                                {Number(mem.confidence_score).toFixed(2)}
                              </strong>
                            </span>
                            <span
                              title={`${mem.valid_from || "Unspecified"} → ${mem.valid_to || "Present"}`}
                              className="mm-mono text-[#52514B]"
                            >
                              {formatTemporalValue(mem.valid_from, "Unspecified")} → {formatTemporalValue(mem.valid_to, "Present")}
                            </span>
                          </div>

                          {src && (
                            <div className="pt-2 border-t border-[#EFECE6] space-y-1.5">
                              <div className="flex items-center gap-1.5 text-[11px] text-[#68675F]">
                                <FileText className="h-3 w-3 text-[#68675F]" aria-hidden="true" />
                                <span className="font-medium text-[#292927]">{src.source_name}</span>
                                <span className="mm-mono text-[#68675F]">({src.source_type})</span>
                              </div>
                              <blockquote className="rounded-[6px] border-s-2 border-[#477B70]/40 bg-[#FFFFFF] px-2.5 py-1.5 text-[11px] text-[#5C5B55] italic leading-relaxed">
                                &ldquo;{src.original_content}&rdquo;
                              </blockquote>
                            </div>
                          )}
                        </>
                      ) : (
                        <div className="text-[#77766F]">Memory record unavailable</div>
                      )}
                    </div>
                  ))}
                </div>

                {isUnresolved && (
                  <div className="flex flex-wrap items-center gap-2 pt-2.5 border-t border-[#EFECE6]">
                    <Button
                      variant="secondary"
                      size="xs"
                      disabled={busyId === c.id}
                      onClick={() => setPendingAction({ conflictId: c.id, resolution: "keep_a" })}
                      className="border-[#C7DFD3] bg-[#EAF3EE]/60 text-[#2E6F56] hover:bg-[#EAF3EE]"
                    >
                      Keep Claim A (Supersede B)
                    </Button>
                    <Button
                      variant="secondary"
                      size="xs"
                      disabled={busyId === c.id}
                      onClick={() => setPendingAction({ conflictId: c.id, resolution: "keep_b" })}
                      className="border-[#B8D2C6] bg-[#E8F0EC]/60 text-[#2F584F] hover:bg-[#E8F0EC]"
                    >
                      Keep Claim B (Supersede A)
                    </Button>
                    <Button
                      variant="secondary"
                      size="xs"
                      disabled={busyId === c.id}
                      onClick={() => setPendingAction({ conflictId: c.id, resolution: "coexist" })}
                      className="border-[#EBD4A7] bg-[#FBF4E4]/60 text-[#8F6018] hover:bg-[#FBF4E4]"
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
