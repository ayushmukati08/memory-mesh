import { MarkerType } from "@xyflow/react";

export const NODE_COLORS = {
  ENTITY: {
    bg: "#0e1726",
    border: "#5ea2ff",
    accent: "#5ea2ff",
    badgeBg: "rgb(94 162 255 / 0.14)",
    badgeText: "#8fc0ff",
    text: "#f1f4f9",
  },
  MEMORY: {
    bg: "#12151d",
    border: "#46506e",
    accent: "#94a3b8",
    badgeBg: "rgb(148 163 184 / 0.14)",
    badgeText: "#cbd5e1",
    text: "#f1f4f9",
  },
  SOURCE: {
    bg: "#0e1815",
    border: "#34d399",
    accent: "#34d399",
    badgeBg: "rgb(52 211 153 / 0.14)",
    badgeText: "#6ee7b7",
    text: "#ecfdf5",
  },
  CONTEXT: {
    bg: "#161426",
    border: "#a78bfa",
    accent: "#a78bfa",
    badgeBg: "rgb(167 139 250 / 0.14)",
    badgeText: "#c4b5fd",
    text: "#f5f3ff",
  },
  CONFLICT: {
    bg: "#1c1016",
    border: "#fb7185",
    accent: "#fb7185",
    badgeBg: "rgb(251 113 133 / 0.14)",
    badgeText: "#fda4af",
    text: "#fff1f2",
  },
};

export const EDGE_COLORS = {
  HAS_ATTRIBUTE: "#5ea2ff",
  SUPPORTED_BY: "#34d399",
  SUPERSEDES: "#a78bfa",
  CONFLICTS_WITH: "#fb7185",
  VALID_IN_CONTEXT: "#818cf8",
  RELATED_TO: "#2dd4bf",
  SUPPORTS: "#34d399",
};

export const NODE_WIDTH = 236;

export function layoutGraph(rawNodes, rawEdges, { selectedNodeId = "" } = {}) {
  const byType = {
    ENTITY: [],
    MEMORY: [],
    CONTEXT: [],
    SOURCE: [],
    CONFLICT: [],
  };
  rawNodes.forEach((n) => {
    (byType[n.node_type] || byType.MEMORY).push(n);
  });

  const colX = {
    ENTITY: 40,
    MEMORY: 380,
    CONTEXT: 740,
    SOURCE: 1080,
    CONFLICT: 1420,
  };

  // Connected neighborhood detection for clarity on selection
  const connectedIds = new Set();
  if (selectedNodeId) {
    connectedIds.add(selectedNodeId);
    rawEdges.forEach((e) => {
      if (e.source === selectedNodeId) connectedIds.add(e.target);
      if (e.target === selectedNodeId) connectedIds.add(e.source);
    });
  }

  const flowNodes = [];
  Object.entries(byType).forEach(([ntype, list]) => {
    list.forEach((n, idx) => {
      const palette = NODE_COLORS[ntype] || NODE_COLORS.MEMORY;
      const yOffset = 40 + idx * 108;
      const isActiveMemory = ntype === "MEMORY" && n.status === "ACTIVE";
      const isDisputedMemory = ntype === "MEMORY" && n.status === "DISPUTED";
      const isHistoricalMemory = ntype === "MEMORY" && n.status === "HISTORICAL";

      const borderColor = isDisputedMemory
        ? "#fb7185"
        : isActiveMemory
        ? "#34d399"
        : isHistoricalMemory
        ? "#32394f"
        : palette.border;

      const isSelected = selectedNodeId === n.id;
      const isDimmed = Boolean(selectedNodeId && !connectedIds.has(n.id));

      flowNodes.push({
        id: n.id,
        type: "memoryMeshNode",
        position: { x: colX[ntype] ?? 320, y: yOffset },
        data: {
          label: n.label,
          nodeType: ntype,
          status: n.status || "",
          palette,
          borderColor,
          isSelected,
          isDimmed,
          raw: n,
        },
        style: {
          width: NODE_WIDTH,
          background: "transparent",
          border: "none",
          padding: 0,
        },
      });
    });
  });

  const flowEdges = rawEdges.map((e) => {
    const color = EDGE_COLORS[e.edge_type] || "#64748b";
    const highlighted =
      selectedNodeId && (e.source === selectedNodeId || e.target === selectedNodeId);
    const dimmed = Boolean(selectedNodeId && !highlighted);

    return {
      id: e.id,
      source: e.source,
      target: e.target,
      type: "smoothstep",
      label: e.label || e.edge_type,
      animated: e.edge_type === "CONFLICTS_WITH",
      style: {
        stroke: color,
        strokeWidth: highlighted ? 2.4 : 1.5,
        opacity: dimmed ? 0.22 : highlighted ? 1 : 0.78,
      },
      labelStyle: {
        fill: highlighted ? "#f1f4f9" : "#9ca6bd",
        fontSize: 10,
        fontWeight: highlighted ? 600 : 500,
      },
      labelBgStyle: {
        fill: "#0d0f15",
        fillOpacity: dimmed ? 0.35 : 0.92,
      },
      labelBgPadding: [6, 3],
      labelBgBorderRadius: 4,
      markerEnd: { type: MarkerType.ArrowClosed, color },
    };
  });

  return { flowNodes, flowEdges };
}
