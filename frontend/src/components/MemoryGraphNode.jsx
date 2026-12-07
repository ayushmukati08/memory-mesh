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
        borderColor: isSelected ? "#477B70" : borderColor,
        opacity: isDimmed ? 0.3 : 1,
      }}
      className={`rounded-[10px] border px-3 py-2.5 text-left transition-opacity shadow-[0_1px_2px_rgb(41_41_39_/_0.05)] ${
        isSelected ? "ring-2 ring-[#477B70]/35" : ""
      }`}
    >
      <Handle
        type="target"
        position={Position.Left}
        className="!w-2 !h-2 !bg-[#77766F] !border-[#FAF9F6]"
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
                ? "text-[#2E6F56]"
                : status === "DISPUTED"
                ? "text-[#9F3D36]"
                : "text-[#5C5B55]"
            }`}
          >
            {status}
          </span>
        )}
      </div>

      <div
        className={`text-[12.5px] font-medium leading-snug break-words ${
          mutedHistorical ? "text-[#5C5B55]" : "text-[#292927]"
        }`}
      >
        {label}
      </div>

      <Handle
        type="source"
        position={Position.Right}
        className="!w-2 !h-2 !bg-[#77766F] !border-[#FAF9F6]"
      />
    </div>
  );
}
