import React from "react";
import { Handle, Position } from "@xyflow/react";

/**
 * Custom obsidian node card giving MemoryMesh's graph a coherent semantic hierarchy.
 */
export function MemoryGraphNode({ data }) {
  const { label, nodeType, status, palette, borderColor, isSelected, isDimmed } = data;
  const mutedHistorical = nodeType === "MEMORY" && status === "HISTORICAL";

  return (
    <div
      style={{
        backgroundColor: palette.bg,
        borderColor: isSelected ? "#f1f4f9" : borderColor,
        opacity: isDimmed ? 0.3 : 1,
      }}
      className={`rounded-[10px] border px-3 py-2.5 text-left transition-opacity ${
        isSelected ? "ring-2 ring-[#5ea2ff]/60" : ""
      }`}
    >
      <Handle
        type="target"
        position={Position.Left}
        className="!w-2 !h-2 !bg-[#46506e] !border-[#090a0f]"
      />

      <div className="flex items-center justify-between gap-2 mb-1">
        <span
          style={{
            backgroundColor: palette.badgeBg,
            color: palette.badgeText,
          }}
          className="rounded px-1.5 py-0.5 text-[9.5px] font-semibold uppercase tracking-[0.06em]"
        >
          {nodeType}
        </span>
        {status && (
          <span
            className={`text-[9.5px] font-medium uppercase tracking-wide ${
              status === "ACTIVE"
                ? "text-emerald-300"
                : status === "DISPUTED"
                ? "text-rose-300"
                : "text-[#8a94aa]"
            }`}
          >
            {status}
          </span>
        )}
      </div>

      <div
        className={`text-[12px] font-medium leading-snug break-words ${
          mutedHistorical ? "text-[#9ca6bd]" : "text-[#f1f4f9]"
        }`}
      >
        {label}
      </div>

      <Handle
        type="source"
        position={Position.Right}
        className="!w-2 !h-2 !bg-[#46506e] !border-[#090a0f]"
      />
    </div>
  );
}
