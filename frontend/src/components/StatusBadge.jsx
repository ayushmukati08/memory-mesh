import React from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  GitMerge,
  HelpCircle,
  Layers,
  Plus,
  ShieldAlert,
  Slash,
} from "lucide-react";

const STYLES = {
  ACTIVE: {
    cls: "bg-emerald-500/12 text-emerald-300 border-emerald-500/35",
    icon: CheckCircle2,
  },
  HISTORICAL: {
    cls: "bg-slate-400/10 text-slate-300 border-slate-500/35",
    icon: Clock,
  },
  DISPUTED: {
    cls: "bg-rose-500/12 text-rose-300 border-rose-500/38",
    icon: AlertTriangle,
  },
  UNCERTAIN: {
    cls: "bg-amber-500/12 text-amber-300 border-amber-500/38",
    icon: HelpCircle,
  },
  ADD: {
    cls: "bg-[#5ea2ff]/12 text-[#8fc0ff] border-[#5ea2ff]/40",
    icon: Plus,
  },
  UPDATE: {
    cls: "bg-indigo-400/12 text-indigo-300 border-indigo-400/38",
    icon: GitMerge,
  },
  COEXIST: {
    cls: "bg-teal-400/12 text-teal-300 border-teal-400/38",
    icon: Layers,
  },
  FLAG: {
    cls: "bg-rose-500/12 text-rose-300 border-rose-500/38",
    icon: ShieldAlert,
  },
  UNRESOLVED: {
    cls: "bg-rose-500/12 text-rose-300 border-rose-500/38",
    icon: AlertTriangle,
  },
  RESOLVED_KEEP_A: {
    cls: "bg-emerald-500/12 text-emerald-300 border-emerald-500/35",
    icon: CheckCircle2,
  },
  RESOLVED_KEEP_B: {
    cls: "bg-emerald-500/12 text-emerald-300 border-emerald-500/35",
    icon: CheckCircle2,
  },
  RESOLVED_COEXIST: {
    cls: "bg-teal-400/12 text-teal-300 border-teal-400/38",
    icon: Layers,
  },
  DISMISSED: {
    cls: "bg-slate-400/10 text-slate-300 border-slate-500/35",
    icon: Slash,
  },
};

export function StatusBadge({ value }) {
  const key = String(value || "").toUpperCase();
  const cfg = STYLES[key] || {
    cls: "bg-slate-600/20 text-slate-200 border-slate-500/40",
    icon: HelpCircle,
  };
  const Icon = cfg.icon;
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium tracking-wide whitespace-nowrap ${cfg.cls}`}
    >
      <Icon className="h-3 w-3 shrink-0" aria-hidden="true" />
      <span>{key || "UNKNOWN"}</span>
    </span>
  );
}
