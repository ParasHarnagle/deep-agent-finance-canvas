import { useState, useMemo } from "react";

/**
 * ToolActivity — shows live tool invocation status during streaming.
 * Each tool call gets a pill with name + status (running/done).
 */
export default function ToolActivity({ tools }) {
  if (!tools || tools.length === 0) return null;

  return (
    <div className="tool-activity">
      {tools.map((t, i) => (
        <div key={i} className={`tool-pill ${t.status}`}>
          <span className="tool-pill-icon">
            {t.status === "start" ? "⟳" : t.status === "error" ? "✗" : "✓"}
          </span>
          <span className="tool-pill-name">{t.name || "tool"}</span>
          {t.status === "start" && <span className="tool-spinner" />}
        </div>
      ))}
    </div>
  );
}
