import React, { useEffect, useRef } from "react";
import { Calendar, FileText, GitBranch, History, X } from "lucide-react";
import { StatusBadge } from "./StatusBadge";
import { closeDialogAnimated } from "../utils/topLayer";

/**
 * Native <dialog> modal inspecting memory provenance, validity, relations, and audit history.
 */
export function ProvenanceDialog({ detail, onClose }) {
  const dialogRef = useRef(null);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (detail) {
      if (!dlg.open) {
        dlg.removeAttribute("data-closing");
        dlg.showModal();
      }
    } else if (dlg.open) {
      closeDialogAnimated(dlg);
    }
  }, [detail]);

  const handleCancel = (e) => {
    e.preventDefault();
    onClose();
  };

  const memory = detail?.memory;
  const source = detail?.source;
  const entity = detail?.entity;

  return (
    <dialog
      ref={dialogRef}
      closedby="any"
      onCancel={handleCancel}
      onClose={() => {
        if (dialogRef.current) {
          dialogRef.current.returnValue = "";
        }
        onClose();
      }}
      aria-labelledby="provenance-dialog-title"
      className="mm-dialog m-auto w-[min(94dvw,780px)] rounded-[14px] border border-[#32394f] bg-[#12151d] p-0 text-[#f1f4f9] shadow-[0_24px_60px_rgb(0_0_0_/_0.72)]"
    >
      {detail && memory && (
        <div className="flex flex-col max-h-[86dvh]">
          <div className="flex items-center justify-between gap-4 border-b border-[#202534] bg-[#0d0f15] px-5 py-4">
            <div className="min-w-0">
              <h1 id="provenance-dialog-title" className="text-[15px] font-semibold text-[#f1f4f9]">
                Memory Provenance &amp; Audit Trail
              </h1>
              <p className="text-[11px] text-[#8a94aa] mm-mono mt-0.5 truncate">{memory.id}</p>
            </div>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close provenance dialog"
              className="min-h-[32px] min-w-[32px] inline-flex items-center justify-center rounded-[8px] border border-transparent text-[#8a94aa] hover:border-[#32394f] hover:bg-[#1c212f] hover:text-white"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>

          <div className="overflow-y-auto p-5 space-y-5 text-sm">
            <section className="rounded-[10px] border border-[#202534] bg-[#0b0d13] p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-sm font-semibold text-[#f1f4f9]">
                  {entity?.canonical_name || memory.entity_id}{" "}
                  <span className="text-[#8a94aa] font-normal mx-1">/</span>
                  <span className="mm-mono text-[13px] text-[#5ea2ff]">{memory.attribute}</span>
                </div>
                <StatusBadge value={memory.status} />
              </div>

              <div className="rounded-[8px] border border-emerald-500/25 bg-emerald-500/8 px-3 py-2 text-[15px] font-medium text-emerald-300">
                {memory.value}
              </div>

              <dl className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 pt-1 text-xs">
                <div>
                  <dt className="text-[11px] text-[#8a94aa]">Context</dt>
                  <dd className="text-[#f1f4f9] mt-0.5 font-medium">{memory.context}</dd>
                </div>
                <div>
                  <dt className="text-[11px] text-[#8a94aa]">Confidence</dt>
                  <dd className="text-[#f1f4f9] mt-0.5 mm-mono mm-tabular font-medium">
                    {Number(memory.confidence_score).toFixed(3)}
                  </dd>
                </div>
                <div>
                  <dt className="text-[11px] text-[#8a94aa] flex items-center gap-1">
                    <Calendar className="h-3 w-3" aria-hidden="true" />
                    Validity Window
                  </dt>
                  <dd className="text-[#f1f4f9] mt-0.5 mm-mono text-[11px]">
                    {memory.valid_from || "Unknown"} → {memory.valid_to || "Present"}
                  </dd>
                </div>
                <div>
                  <dt className="text-[11px] text-[#8a94aa]">Observed At</dt>
                  <dd className="text-[#b6c0d4] mt-0.5 mm-mono text-[11px] truncate">{memory.observed_at}</dd>
                </div>
                <div className="sm:col-span-2">
                  <dt className="text-[11px] text-[#8a94aa]">Recorded At</dt>
                  <dd className="text-[#b6c0d4] mt-0.5 mm-mono text-[11px] truncate">{memory.recorded_at}</dd>
                </div>
              </dl>
            </section>

            {source && (
              <section className="rounded-[10px] border border-[#202534] bg-[#0b0d13] p-4 space-y-2.5">
                <h2 className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#8a94aa]">
                  <FileText className="h-3.5 w-3.5 text-[#5ea2ff]" aria-hidden="true" />
                  Source Provenance
                </h2>
                <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-xs text-[#b6c0d4]">
                  <div>
                    Source: <span className="font-medium text-[#f1f4f9]">{source.source_name}</span>
                  </div>
                  <div>
                    Type: <span className="mm-mono text-[11px] text-[#f1f4f9]">{source.source_type}</span>
                  </div>
                  <div>
                    Timestamp: <span className="mm-mono text-[11px] text-[#b6c0d4]">{source.source_timestamp}</span>
                  </div>
                </div>
                <blockquote className="rounded-[8px] border-s-2 border-[#5ea2ff]/60 bg-[#12151d] px-3.5 py-2.5 text-xs text-[#d6deeb] italic leading-relaxed">
                  &ldquo;{source.original_content}&rdquo;
                </blockquote>
              </section>
            )}

            <section className="space-y-2.5">
              <h2 className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#8a94aa]">
                <History className="h-3.5 w-3.5 text-[#8a94aa]" aria-hidden="true" />
                Operation History ({detail.operations?.length || 0})
              </h2>
              {detail.operations?.length ? (
                <ul className="space-y-2">
                  {detail.operations.map((op) => (
                    <li
                      key={op.id}
                      className="rounded-[10px] border border-[#202534] bg-[#0b0d13] p-3 text-xs space-y-1.5"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <StatusBadge value={op.action} />
                        <span className="text-[11px] mm-mono mm-tabular text-[#8a94aa]">{op.created_at}</span>
                      </div>
                      <p className="text-[#d6deeb] leading-relaxed">{op.explanation}</p>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-[#8a94aa]">No operations logged.</p>
              )}
            </section>

            {detail.relations?.length > 0 && (
              <section className="space-y-2.5">
                <h2 className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#8a94aa]">
                  <GitBranch className="h-3.5 w-3.5 text-[#8a94aa]" aria-hidden="true" />
                  Graph Relations ({detail.relations.length})
                </h2>
                <ul className="space-y-1.5 text-xs">
                  {detail.relations.map((rel) => (
                    <li
                      key={rel.id}
                      className="rounded-[8px] border border-[#202534] bg-[#0b0d13] px-3 py-2 mm-mono text-[#b6c0d4]"
                    >
                      {rel.source_memory_id.slice(0, 8)} —[{rel.relation_type}]→{" "}
                      {rel.target_memory_id.slice(0, 8)}
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </div>
        </div>
      )}
    </dialog>
  );
}
