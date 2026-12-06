import React from "react";
import { AlertTriangle, Inbox, RefreshCw } from "lucide-react";

/**
 * Custom architectural mesh node mark for MemoryMesh (no generic icon swap).
 */
export function MemoryMeshLogo({ className = "h-5 w-5" }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      className={className}
    >
      <path
        d="M5 17V7l7 5 7-5v10M5 17l7-5 7 5"
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinecap="round"
        strokeLinejoin="round"
        opacity="0.7"
      />
      <circle cx="5" cy="7" r="2.2" fill="currentColor" />
      <circle cx="19" cy="7" r="2.2" fill="currentColor" />
      <circle cx="12" cy="12" r="2.4" fill="currentColor" />
      <circle cx="5" cy="17" r="2.2" fill="currentColor" opacity="0.85" />
      <circle cx="19" cy="17" r="2.2" fill="currentColor" opacity="0.85" />
    </svg>
  );
}

const BUTTON_VARIANTS = {
  primary:
    "bg-[#5ea2ff] text-[#07101f] hover:bg-[#75b0ff] border border-transparent font-semibold",
  secondary:
    "bg-[#171b26] text-[#f1f4f9] hover:bg-[#1f2535] border border-[#32394f] font-medium",
  ghost:
    "bg-transparent text-[#b6c0d4] hover:bg-[#1c212f] hover:text-[#f1f4f9] border border-transparent font-medium",
  danger:
    "bg-rose-500/15 text-rose-200 hover:bg-rose-500/25 border border-rose-500/40 font-medium",
  dangerSolid:
    "bg-rose-500 text-white hover:bg-rose-400 border border-transparent font-semibold",
};

const BUTTON_SIZES = {
  xs: "min-h-[28px] px-2.5 py-1 text-xs rounded-[7px]",
  sm: "min-h-[34px] px-3 py-1.5 text-xs rounded-[8px]",
  md: "min-h-[38px] px-4 py-2 text-[13px] rounded-[9px]",
};

export function Button({
  variant = "secondary",
  size = "md",
  type = "button",
  className = "",
  children,
  ...rest
}) {
  return (
    <button
      type={type}
      className={`inline-flex items-center justify-center gap-1.5 transition-colors disabled:opacity-50 disabled:pointer-events-none ${BUTTON_VARIANTS[variant] || BUTTON_VARIANTS.secondary} ${BUTTON_SIZES[size] || BUTTON_SIZES.md} ${className}`}
      {...rest}
    >
      {children}
    </button>
  );
}

export function Kbd({ children, className = "" }) {
  return (
    <kbd
      className={`inline-flex items-center justify-center rounded border border-[#32394f] bg-[#0b0d13] px-1.5 py-0.5 text-[10px] font-medium text-[#b6c0d4] mm-mono leading-none ${className}`}
    >
      {children}
    </kbd>
  );
}

export function SurfacePanel({ className = "", children, ...rest }) {
  return (
    <section
      className={`rounded-[12px] border border-[#202534] bg-[#12151d] ${className}`}
      {...rest}
    >
      {children}
    </section>
  );
}

export function SkeletonBlock({ className = "h-4 w-full" }) {
  return <div aria-hidden="true" className={`mm-skeleton rounded-[6px] ${className}`} />;
}

export function SkeletonList({ rows = 3 }) {
  return (
    <div className="space-y-3" role="status" aria-label="Loading content">
      {Array.from({ length: rows }).map((_, i) => (
        <div
          key={i}
          className="rounded-[12px] border border-[#202534] bg-[#12151d] p-4 space-y-2.5"
        >
          <div className="flex items-center justify-between gap-4">
            <SkeletonBlock className="h-3.5 w-2/5" />
            <SkeletonBlock className="h-5 w-20 rounded-full" />
          </div>
          <SkeletonBlock className="h-3.5 w-4/5" />
          <SkeletonBlock className="h-3 w-3/5" />
        </div>
      ))}
    </div>
  );
}

export function SkeletonTable({ rows = 5, cols = 6 }) {
  return (
    <div className="p-4 space-y-2.5" role="status" aria-label="Loading records">
      {Array.from({ length: rows }).map((_, r) => (
        <div key={r} className="grid grid-cols-6 gap-3 py-2 border-b border-[#202534] last:border-0">
          {Array.from({ length: cols }).map((__, c) => (
            <SkeletonBlock key={c} className="h-3.5 w-full" />
          ))}
        </div>
      ))}
    </div>
  );
}

export function EmptyState({ icon: Icon = Inbox, title, description, action = null }) {
  return (
    <div className="rounded-[12px] border border-dashed border-[#272e40] bg-[#10131b] px-6 py-10 text-center">
      <div className="mx-auto mb-3 flex h-10 w-10 items-center justify-center rounded-[10px] border border-[#283044] bg-[#161a25] text-[#8a94aa]">
        <Icon className="h-5 w-5" aria-hidden="true" />
      </div>
      <div className="text-sm font-medium text-[#f1f4f9]">{title}</div>
      {description && (
        <p className="mx-auto mt-1 max-w-md text-xs text-[#8a94aa] leading-relaxed">
          {description}
        </p>
      )}
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </div>
  );
}

export function ErrorBanner({ message, onRetry = null, retryLabel = "Retry" }) {
  if (!message) return null;
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-3 rounded-[10px] border border-rose-500/40 bg-rose-500/12 px-4 py-2.5 text-xs text-rose-200"
    >
      <div className="flex items-start gap-2 min-w-0">
        <AlertTriangle className="h-4 w-4 shrink-0 text-rose-400 mt-0.5" aria-hidden="true" />
        <span className="leading-relaxed break-words">{message}</span>
      </div>
      {onRetry && (
        <Button
          variant="danger"
          size="xs"
          onClick={onRetry}
          className="shrink-0"
        >
          <RefreshCw className="h-3 w-3" aria-hidden="true" />
          {retryLabel}
        </Button>
      )}
    </div>
  );
}
