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
    cls: "bg-[#EAF3EE] text-[#2E6F56] border-[#C5DFD1]",
    icon: CheckCircle2,
  },
  HISTORICAL: {
    cls: "bg-[#F3F2EE] text-[#5C5B55] border-[#DCDAD1]",
    icon: Clock,
  },
  DISPUTED: {
    cls: "bg-[#FCEEEE] text-[#9F3D36] border-[#EAC4C1]",
    icon: AlertTriangle,
  },
  UNCERTAIN: {
    cls: "bg-[#FBF4E4] text-[#8F6018] border-[#EAD6A8]",
    icon: HelpCircle,
  },
  ADD: {
    cls: "bg-[#E8F0EC] text-[#356157] border-[#C5D9D1]",
    icon: Plus,
  },
  UPDATE: {
    cls: "bg-[#EDF2F7] text-[#3C5A72] border-[#CAD8E4]",
    icon: GitMerge,
  },
  COEXIST: {
    cls: "bg-[#EAF4F3] text-[#2E6B66] border-[#C2DFDC]",
    icon: Layers,
  },
  FLAG: {
    cls: "bg-[#FCEEEE] text-[#9F3D36] border-[#EAC4C1]",
    icon: ShieldAlert,
  },
  UNRESOLVED: {
    cls: "bg-[#FCEEEE] text-[#9F3D36] border-[#EAC4C1]",
    icon: AlertTriangle,
  },
  RESOLVED_KEEP_A: {
    cls: "bg-[#EAF3EE] text-[#2E6F56] border-[#C5DFD1]",
    icon: CheckCircle2,
  },
  RESOLVED_KEEP_B: {
    cls: "bg-[#EAF3EE] text-[#2E6F56] border-[#C5DFD1]",
    icon: CheckCircle2,
  },
  RESOLVED_COEXIST: {
    cls: "bg-[#EAF4F3] text-[#2E6B66] border-[#C2DFDC]",
    icon: Layers,
  },
  DISMISSED: {
    cls: "bg-[#F3F2EE] text-[#77766F] border-[#E2DFD7]",
    icon: Slash,
  },
};

export function StatusBadge({ value }) {
  const key = String(value || "").toUpperCase();
  const cfg = STYLES[key] || {
    cls: "bg-[#F3F2EE] text-[#77766F] border-[#E2DFD7]",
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
