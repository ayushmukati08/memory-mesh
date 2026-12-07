import React, { useRef, useState } from "react";
import { ArrowRight, CheckCircle2, FileUp, PlusCircle, Sparkles, X } from "lucide-react";
import { api } from "../services/api";
import { useWorkspace } from "../context/WorkspaceContext";
import { StatusBadge } from "../components/StatusBadge";
import { useToast } from "../components/ToastProvider";
import { Button, EmptyState, ErrorBanner, Kbd, SkeletonList } from "../components/UiPrimitives";

const DEFAULT_SOURCE_NAME = "Web Console";

export function MemoryInputPage() {
  const { inputState, setInputState, refreshStats, navigate } = useWorkspace();
  const { content, sourceType, sourceName, observedAt, file, result } = inputState;
  const { notify } = useToast();

  const [submitting, setSubmitting] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const [error, setError] = useState("");
  const fileInputRef = useRef(null);
  const autoSourceNameRef = useRef(null);

  const updateField = (field, value) => {
    setInputState((prev) => ({
      ...prev,
      [field]: value,
    }));
  };

  const applySelectedFile = (chosen) => {
    setInputState((prev) => {
      let nextSourceName = prev.sourceName;
      if (chosen) {
        const trimmedSource = prev.sourceName.trim();
        if (
          !trimmedSource ||
          trimmedSource === DEFAULT_SOURCE_NAME ||
          prev.sourceName === autoSourceNameRef.current
        ) {
          nextSourceName = chosen.name;
          autoSourceNameRef.current = chosen.name;
        }
      } else if (autoSourceNameRef.current && prev.sourceName === autoSourceNameRef.current) {
        nextSourceName = DEFAULT_SOURCE_NAME;
        autoSourceNameRef.current = null;
      }
      return {
        ...prev,
        file: chosen,
        sourceName: nextSourceName,
      };
    });
  };

  const clearSelectedFile = () => {
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
    applySelectedFile(null);
  };

  const handleSubmit = async (e) => {
    e?.preventDefault?.();
    setError("");
    if (!file && !content.trim()) {
      setError("Enter a statement or select a text document to ingest.");
      return;
    }

    setSubmitting(true);
    try {
      let data;
      if (file) {
        data = await api.ingestFile({
          file,
          source_type: sourceType === "user_input" ? "document" : sourceType,
          source_name: sourceName.trim() || file.name,
          observed_at: observedAt || null,
        });
      } else {
        data = await api.ingestText({
          content: content.trim(),
          source_type: sourceType,
          source_name: sourceName.trim() || DEFAULT_SOURCE_NAME,
          observed_at: observedAt || null,
        });
      }
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
      setInputState((prev) => ({
        ...prev,
        content: file ? prev.content : "",
        file: null,
        sourceName:
          autoSourceNameRef.current && prev.sourceName === autoSourceNameRef.current
            ? DEFAULT_SOURCE_NAME
            : prev.sourceName,
        result: data,
      }));
      autoSourceNameRef.current = null;
      refreshStats();
      notify({
        title: `Ingestion complete: ${data.action || "Processed"}`,
        description: `${data.extracted_facts?.length || 0} structured facts evaluated.`,
        tone: "success",
      });
    } catch (err) {
      setError(err.message || "Failed to ingest memory.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragActive(false);
    const dropped = e.dataTransfer?.files?.[0] || null;
    if (dropped) {
      applySelectedFile(dropped);
      setError("");
    }
  };

  const actionTone =
    result?.action === "ADD"
      ? "border-[#C7DFD3] bg-[#EAF3EE]"
      : result?.action === "UPDATE"
      ? "border-[#B8D2C6] bg-[#E8F0EC]"
      : result?.action === "COEXIST"
      ? "border-[#EBD4A7] bg-[#FBF4E4]"
      : result?.action === "FLAG"
      ? "border-[#EAC4C1] bg-[#FCEEEE]"
      : "border-[#E9E7E0] bg-[#FAF9F6]";

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
      {/* Structured Entry Sheet */}
      <section className="lg:col-span-7 rounded-[14px] border border-[#E9E7E0] bg-[#FFFFFF] p-6">
        <div className="flex items-start justify-between gap-3 pb-4 border-b border-[#EFECE6]">
          <div>
            <h2
              id="memory-input-heading"
              className="text-[15px] font-semibold text-[#292927] flex items-center gap-2"
            >
              <PlusCircle className="h-4 w-4 text-[#477B70]" aria-hidden="true" />
              Ingest New Information
            </h2>
            <p className="text-xs text-[#68675F] mt-1">
              Submit natural-language statements or upload a UTF-8 document (.txt, .md, .csv, .log, .json).
            </p>
          </div>
          <span className="mm-mono mm-tabular text-[11px] text-[#68675F] shrink-0">
            {content.length} chars
          </span>
        </div>

        <form onSubmit={handleSubmit} aria-labelledby="memory-input-heading" className="mt-5 space-y-5">
          <div className="space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <label htmlFor="memory-content" className="block text-xs font-medium text-[#5C5B55]">
                Statement or Notes
              </label>
              <span className="text-[11px] text-[#68675F] hidden sm:inline-flex items-center gap-1">
                <Kbd>Ctrl</Kbd>+<Kbd>↵</Kbd> to ingest
              </span>
            </div>
            <textarea
              id="memory-content"
              name="content"
              rows={6}
              value={content}
              onChange={(e) => {
                updateField("content", e.target.value);
                if (error) setError("");
              }}
              onKeyDown={(e) => {
                if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
                  e.preventDefault();
                  handleSubmit();
                }
              }}
              placeholder="e.g. Project Atlas migrated its primary database to PostgreSQL 16 in March 2026."
              className="w-full rounded-[10px] border border-[#E9E7E0] bg-[#FAF9F6] px-4 py-3 text-[14px] text-[#292927] placeholder:text-[#99978F] leading-relaxed"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="space-y-1.5">
              <label htmlFor="source-type" className="block text-xs font-medium text-[#5C5B55]">
                Source Type
              </label>
              <select
                id="source-type"
                name="source_type"
                value={sourceType}
                onChange={(e) => updateField("sourceType", e.target.value)}
                className="w-full rounded-[8px] border border-[#E9E7E0] bg-[#FAF9F6] px-3 py-2 text-xs text-[#292927] min-h-[38px]"
              >
                <option value="user_input">User Input</option>
                <option value="document">Uploaded Document</option>
                <option value="deployment_report">Deployment Report</option>
                <option value="official_report">Official Report</option>
                <option value="conversation">Conversation Session</option>
                <option value="external_reference">External Reference</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="source-name" className="block text-xs font-medium text-[#5C5B55]">
                Source Name
              </label>
              <input
                id="source-name"
                name="source_name"
                type="text"
                value={sourceName}
                onChange={(e) => {
                  autoSourceNameRef.current = null;
                  updateField("sourceName", e.target.value);
                }}
                className="w-full rounded-[8px] border border-[#E9E7E0] bg-[#FAF9F6] px-3 py-2 text-xs text-[#292927] min-h-[38px]"
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="observed-at" className="block text-xs font-medium text-[#5C5B55]">
                Observation Time (Optional)
              </label>
              <input
                id="observed-at"
                name="observed_at"
                type="date"
                value={observedAt}
                onChange={(e) => updateField("observedAt", e.target.value)}
                className="w-full rounded-[8px] border border-[#E9E7E0] bg-[#FAF9F6] px-3 py-2 text-xs text-[#292927] min-h-[38px]"
              />
            </div>
          </div>

          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={handleDrop}
            className={`rounded-[10px] border border-dashed p-3.5 transition-colors ${
              dragActive
                ? "border-[#477B70] bg-[#E8F0EC]"
                : "border-[#DCDAD1] bg-[#FAF9F6]"
            }`}
          >
            <label
              htmlFor="doc-upload"
              className="flex items-center gap-2 text-xs font-medium text-[#5C5B55] cursor-pointer"
            >
              <FileUp className="h-4 w-4 text-[#477B70]" aria-hidden="true" />
              Optional Document Upload (drag &amp; drop or browse)
            </label>
            <input
              ref={fileInputRef}
              id="doc-upload"
              name="file"
              type="file"
              accept=".txt,.md,.csv,.log,.json"
              onChange={(e) => applySelectedFile(e.target.files?.[0] || null)}
              className="mt-2 block w-full text-xs text-[#77766F] file:mr-3 file:rounded-[7px] file:border file:border-[#DCDAD1] file:bg-[#FFFFFF] file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-[#292927] hover:file:bg-[#F3F2EE]"
            />
            {file && (
              <div className="mt-2.5 flex items-center justify-between gap-2 rounded-[8px] border border-[#E9E7E0] bg-[#FFFFFF] px-3 py-1.5 text-xs">
                <span className="text-[#477B70] font-medium truncate">
                  {file.name}{" "}
                  <span className="mm-mono text-[11px] text-[#77766F]">
                    ({Math.max(1, Math.round(file.size / 1024))} KB)
                  </span>
                </span>
                <button
                  type="button"
                  onClick={clearSelectedFile}
                  aria-label="Clear selected file"
                  className="min-h-[24px] min-w-[24px] inline-flex items-center justify-center rounded text-[#77766F] hover:bg-[#F3F2EE] hover:text-[#292927]"
                >
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            )}
          </div>

          <ErrorBanner message={error} />

          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <Button variant="primary" size="md" type="submit" disabled={submitting}>
              <Sparkles className="h-4 w-4" aria-hidden="true" />
              {submitting ? "Analyzing & Resolving..." : "Extract & Resolve Memory"}
            </Button>
          </div>
        </form>
      </section>

      {/* Understated Resolution Feedback Area */}
      <section
        className="lg:col-span-5 rounded-[14px] border border-[#E9E7E0] bg-[#F7F6F2] p-5 sm:p-6 space-y-4"
        aria-live="polite"
      >
        <div className="flex items-start justify-between gap-2 pb-3.5 border-b border-[#E9E7E0]">
          <div>
            <h2 className="text-[15px] font-semibold text-[#292927]">Resolution Decision</h2>
            <p className="text-xs text-[#68675F] mt-0.5">
              Extracted claims, confidence breakdown, and conflict action.
            </p>
          </div>
          {result && (
            <span className="inline-flex items-center gap-1 text-[11px] font-medium text-[#2E6F56] shrink-0">
              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
              Recorded
            </span>
          )}
        </div>

        {submitting ? (
          <SkeletonList rows={2} />
        ) : !result ? (
          <EmptyState
            icon={Sparkles}
            title="Awaiting memory input"
            description="Submit text or a document to inspect extracted entity claims, conflict checks, and the ADD / UPDATE / COEXIST / FLAG decision."
          />
        ) : (
          <div className="space-y-4 text-sm">
            <div className={`flex items-center justify-between gap-3 rounded-[10px] border p-4 ${actionTone}`}>
              <div>
                <div className="text-[10px] font-semibold uppercase tracking-wider text-[#68675F]">
                  Action Taken
                </div>
                <div className="mt-1.5">
                  <StatusBadge value={result.action} />
                </div>
              </div>
              <div className="text-right">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-[#68675F]">
                  Confidence
                </div>
                <div className="text-base font-semibold mm-mono mm-tabular text-[#292927] mt-0.5">
                  {Number(result.confidence || 0).toFixed(3)}
                </div>
              </div>
            </div>

            <div className="space-y-1">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#68675F]">
                Explanation
              </div>
              <p className="text-xs text-[#292927] leading-relaxed">{result.explanation}</p>
            </div>

            <div className="space-y-2 pt-2 border-t border-[#E9E7E0]">
              <div className="flex items-center justify-between">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-[#68675F]">
                  Extracted Facts ({result.extracted_facts?.length || 0})
                </div>
                {result.extracted_facts?.[0]?.entity && (
                  <button
                    type="button"
                    onClick={() =>
                      navigate("/memories", { entity: result.extracted_facts[0].entity })
                    }
                    className="inline-flex items-center gap-1 text-[11px] font-medium text-[#477B70] hover:underline"
                  >
                    Inspect in Explorer
                    <ArrowRight className="h-3 w-3" aria-hidden="true" />
                  </button>
                )}
              </div>
              <ul className="space-y-2">
                {(result.extracted_facts || []).map((f, idx) => (
                  <li
                    key={idx}
                    className="rounded-[8px] border border-[#E9E7E0] bg-[#FFFFFF] p-3 text-xs space-y-1"
                  >
                    <div className="font-medium text-[#292927]">
                      {f.entity}{" "}
                      <span className="text-[#77766F] font-normal">/</span>{" "}
                      <span className="mm-mono text-[11px] text-[#477B70]">{f.attribute}</span> ={" "}
                      <span className="text-[#2E6F56] font-semibold">{f.value}</span>
                    </div>
                    <div className="text-[11px] mm-mono text-[#68675F]">
                      context: {f.context}
                      {f.valid_from ? ` · valid_from: ${f.valid_from}` : ""}
                      {f.valid_to ? ` · valid_to: ${f.valid_to}` : ""}
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
