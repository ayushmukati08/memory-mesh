import React from "react";
import { AlertTriangle, Inbox, RefreshCw } from "lucide-react";

/**
 * Monochrome geometric mesh logo mark for MemoryMesh.
 */
export function MemoryMeshLogo({ className = "h-5 w-5" }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true" className={className}>
      <path
        d="M5 17V7l7 5 7-5v10M5 17l7-5 7 5"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
        opacity="0.55"
      />
      <circle cx="5" cy="7" r="2" fill="currentColor" />
      <circle cx="19" cy="7" r="2" fill="currentColor" />
      <circle cx="12" cy="12" r="2.2" fill="currentColor" />
      <circle cx="5" cy="17" r="2" fill="currentColor" opacity="0.8" />
      <circle cx="19" cy="17" r="2" fill="currentColor" opacity="0.8" />
    </svg>
  );
}

const BUTTON_VARIANTS = {
  primary:
    "bg-[#477B70] text-white hover:bg-[#3B695F] border border-transparent font-medium",
  secondary:
    "bg-white text-[#292927] hover:bg-[#F7F6F2] border border-[#DCDAD1] font-medium",
  ghost:
    "bg-transparent text-[#77766F] hover:bg-[#EFECE6] hover:text-[#292927] border border-transparent font-medium",
  danger:
    "bg-[#FCEEEE] text-[#9F3D36] hover:bg-[#F8DFDF] border border-[#EAC4C1] font-medium",
  dangerSolid:
    "bg-[#A9443C] text-white hover:bg-[#923831] border border-transparent font-medium",
};

const BUTTON_SIZES = {
  xs: "min-h-[28px] px-2.5 py-1 text-xs rounded-[6px]",
  sm: "min-h-[34px] px-3 py-1.5 text-xs rounded-[7px]",
  md: "min-h-[38px] px-4 py-2 text-[13px] rounded-[8px]",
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
      className={`inline-flex items-center justify-center rounded border border-[#DCDAD1] bg-[#FAF9F6] px-1.5 py-0.5 text-[10px] font-medium text-[#77766F] mm-mono leading-none ${className}`}
    >
      {children}
    </kbd>
  );
}

export function SurfacePanel({ className = "", children, ...rest }) {
  return (
    <section
      className={`rounded-[10px] border border-[#E9E7E0] bg-white ${className}`}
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
    <div className="space-y-4 py-2" role="status" aria-label="Loading content">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="space-y-2 border-b border-[#E9E7E0] pb-4 last:border-0">
          <SkeletonBlock className="h-3.5 w-2/5" />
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
        <div key={r} className="grid grid-cols-6 gap-3 py-2 border-b border-[#EFECE6] last:border-0">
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
    <div className="px-6 py-12 text-center">
      <div className="mx-auto mb-3 flex h-9 w-9 items-center justify-center rounded-full bg-[#F3F2EE] text-[#77766F]">
        <Icon className="h-4 w-4" aria-hidden="true" />
      </div>
      <div className="text-sm font-medium text-[#292927]">{title}</div>
      {description && (
        <p className="mx-auto mt-1 max-w-md text-xs text-[#77766F] leading-relaxed">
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
      className="flex flex-wrap items-center justify-between gap-3 rounded-[8px] border border-[#EAC4C1] bg-[#FCEEEE] px-3.5 py-2.5 text-xs text-[#8C332C]"
    >
      <div className="flex items-start gap-2 min-w-0">
        <AlertTriangle className="h-4 w-4 shrink-0 text-[#A9443C] mt-0.5" aria-hidden="true" />
        <span className="leading-relaxed break-words">{message}</span>
      </div>
      {onRetry && (
        <Button variant="danger" size="xs" onClick={onRetry} className="shrink-0">
          <RefreshCw className="h-3 w-3" aria-hidden="true" />
          {retryLabel}
        </Button>
      )}
    </div>
  );
}
