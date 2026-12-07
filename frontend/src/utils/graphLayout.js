import { MarkerType } from "@xyflow/react";

export const NODE_COLORS = {
  ENTITY: {
    bg: "#E8F0EC",
    border: "#477B70",
    accent: "#477B70",
    badgeBg: "#D7E6DF",
    badgeText: "#2F584F",
    text: "#292927",
  },
  MEMORY: {
    bg: "#FFFFFF",
    border: "#DCDAD1",
    accent: "#68675F",
    badgeBg: "#F3F2EE",
    badgeText: "#5C5B55",
    text: "#292927",
  },
  SOURCE: {
    bg: "#EDF3F6",
    border: "#5A8296",
    accent: "#5A8296",
    badgeBg: "#DCE8EE",
    badgeText: "#39596A",
    text: "#292927",
  },
  CONTEXT: {
    bg: "#FBF4E4",
    border: "#C99A3B",
    accent: "#C99A3B",
    badgeBg: "#F4E7C8",
    badgeText: "#7C5515",
    text: "#292927",
  },
  CONFLICT: {
    bg: "#FCEEEE",
    border: "#C2635B",
    accent: "#C2635B",
    badgeBg: "#F7DCDA",
    badgeText: "#8E352E",
    text: "#292927",
  },
};

export const EDGE_COLORS = {
  HAS_ATTRIBUTE: "#477B70",
  SUPPORTED_BY: "#5A8296",
  SUPERSEDES: "#8F6018",
  CONFLICTS_WITH: "#C2635B",
  VALID_IN_CONTEXT: "#C99A3B",
  RELATED_TO: "#477B70",
  SUPPORTS: "#2E6F56",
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
        ? "#C2635B"
        : isActiveMemory
        ? "#477B70"
        : isHistoricalMemory
        ? "#DCDAD1"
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
    const color = EDGE_COLORS[e.edge_type] || "#68675F";
    const highlighted =
      selectedNodeId && (e.source === selectedNodeId || e.target === selectedNodeId);
    const dimmed = Boolean(selectedNodeId && !highlighted);

    return {
      id: e.id,
      source: e.source,
      target: e.target,
      type: "smoothstep",
      label: e.edge_type === "HAS_ATTRIBUTE" ? "" : e.label || e.edge_type,
      animated: e.edge_type === "CONFLICTS_WITH",
      style: {
        stroke: color,
        strokeWidth: highlighted ? 2 : 1.35,
        opacity: dimmed ? 0.25 : highlighted ? 1 : 0.82,
      },
      labelStyle: {
        fill: highlighted ? "#292927" : "#4E4D47",
        fontSize: 10.5,
        fontWeight: highlighted ? 600 : 500,
      },
      labelBgStyle: {
        fill: "#FAF9F6",
        fillOpacity: dimmed ? 0.55 : 0.96,
      },
      labelBgPadding: [6, 3],
      labelBgBorderRadius: 4,
      markerEnd: { type: MarkerType.ArrowClosed, color },
    };
  });

  return { flowNodes, flowEdges };
}
