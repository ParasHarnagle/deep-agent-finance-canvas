import { useMemo, useState } from "react";
import DOMPurify from "dompurify";
import FinanceRenderer from "./FinanceRenderer";

/**
 * Parse content into segments: plain text (markdown) and <mao-widget> blocks.
 */
function parseSegments(content) {
  if (!content) return [];

  const segments = [];
  const regex = /<mao-widget>([\s\S]*?)<\/mao-widget>/g;
  let lastIndex = 0;
  let match;

  while ((match = regex.exec(content)) !== null) {
    if (match.index > lastIndex) {
      const text = content.slice(lastIndex, match.index).trim();
      if (text) segments.push({ type: "markdown", content: text });
    }
    segments.push({ type: "widget", content: match[1] });
    lastIndex = regex.lastIndex;
  }

  if (lastIndex < content.length) {
    const text = content.slice(lastIndex).trim();
    if (text) segments.push({ type: "markdown", content: text });
  }

  return segments;
}

/**
 * Render a <mao-widget> HTML block inside a sandboxed iframe.
 */
function WidgetFrame({ html }) {
  const sanitized = useMemo(() => {
    return DOMPurify.sanitize(html, {
      ALLOWED_TAGS: [
        "div", "span", "p", "h1", "h2", "h3", "h4", "h5", "h6",
        "table", "thead", "tbody", "tfoot", "tr", "th", "td", "caption",
        "ul", "ol", "li", "dl", "dt", "dd",
        "strong", "em", "b", "i", "br", "hr",
        "details", "summary", "pre", "code",
        "style",
        "sup", "sub", "small",
        // SVG for charts & visualizations
        "svg", "g", "rect", "circle", "ellipse", "line", "polyline",
        "polygon", "path", "text", "tspan", "defs", "linearGradient",
        "radialGradient", "stop", "clipPath", "mask", "pattern",
        "use", "title", "desc",
      ],
      ALLOWED_ATTR: [
        "style", "class", "colspan", "rowspan", "open",
        // SVG attributes
        "viewBox", "xmlns", "fill", "stroke", "stroke-width",
        "stroke-linecap", "stroke-linejoin", "stroke-dasharray",
        "d", "x", "y", "x1", "y1", "x2", "y2",
        "cx", "cy", "r", "rx", "ry",
        "width", "height", "transform", "text-anchor",
        "dominant-baseline", "font-size", "font-weight", "font-family",
        "opacity", "fill-opacity", "stroke-opacity",
        "offset", "stop-color", "stop-opacity",
        "gradientUnits", "gradientTransform",
        "points", "id", "clip-path", "href",
      ],
      ALLOW_DATA_ATTR: false,
      ADD_URI_SAFE_ATTR: ["href"],
    });
  }, [html]);

  const srcDoc = `<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8"/>
<style>
/* ── Finance Design System ─────────────────────────────── */
:root {
  --bg-primary:    #0b0f19;
  --bg-card:       #111827;
  --bg-elevated:   #1a2236;
  --text-primary:  #f1f5f9;
  --text-secondary:#94a3b8;
  --text-muted:    #64748b;
  --accent:        #3b82f6;
  --positive:      #34d399;
  --negative:      #f87171;
  --warning:       #fbbf24;
  --border:        rgba(148,163,184,0.12);
  --font-display:  'Georgia', 'Times New Roman', serif;
  --font-body:     -apple-system, BlinkMacSystemFont, 'Helvetica Neue', sans-serif;
  --font-mono:     'SF Mono', 'Cascadia Code', 'Fira Code', monospace;
  --radius:        12px;
  --space-xs:      4px;
  --space-sm:      8px;
  --space-md:      16px;
  --space-lg:      24px;
  --space-xl:      32px;
}
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
body {
  margin: 0; padding: var(--space-lg);
  font-family: var(--font-body);
  font-size: 14px;
  color: var(--text-primary);
  background: var(--bg-primary);
  line-height: 1.6;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}

/* ── Typography ────────────────────────────────────────── */
h1, h2, h3 {
  font-family: var(--font-display);
  color: var(--text-primary);
  letter-spacing: -0.02em;
  line-height: 1.2;
}
h1 { font-size: 1.6em; font-weight: 700; margin-bottom: var(--space-sm); }
h2 { font-size: 1.25em; font-weight: 600; margin-bottom: var(--space-sm); }
h3 { font-size: 1.05em; font-weight: 600; margin-bottom: var(--space-xs); }
h4, h5, h6 {
  font-family: var(--font-body);
  font-size: 0.75em; font-weight: 600;
  text-transform: uppercase; letter-spacing: 0.08em;
  color: var(--text-muted);
  margin-bottom: var(--space-xs);
}
p { color: var(--text-secondary); margin-bottom: var(--space-md); font-size: 0.875em; }
strong { color: var(--text-primary); }
small { color: var(--text-muted); font-size: 0.8em; }

/* ── Data Tables ───────────────────────────────────────── */
table {
  width: 100%; border-collapse: collapse;
  font-size: 0.875em;
  font-variant-numeric: tabular-nums;
  font-feature-settings: 'tnum';
}
thead { background: var(--bg-elevated); }
th {
  padding: 12px var(--space-md);
  text-align: left;
  font-size: 0.72em; font-weight: 600;
  text-transform: uppercase; letter-spacing: 0.06em;
  color: var(--text-muted);
  border-bottom: 1px solid var(--border);
  white-space: nowrap;
}
td {
  padding: 11px var(--space-md);
  color: var(--text-primary);
  border-bottom: 1px solid var(--border);
}
tbody tr { transition: background 0.15s ease; }
tbody tr:hover { background: var(--bg-elevated); }
tbody tr:nth-child(even) { background: rgba(26,34,54,0.35); }
tbody tr:nth-child(even):hover { background: var(--bg-elevated); }
th.num, td.num {
  text-align: right;
  font-family: var(--font-mono);
  font-size: 0.85em;
}

/* ── Cards & Containers ────────────────────────────────── */
.mw-root {
  /* Allow widget HTML to override variables */
  --bg-primary:    #0b0f19;
  --bg-card:       #111827;
  --bg-elevated:   #1a2236;
  --text-primary:  #f1f5f9;
  --text-secondary:#94a3b8;
  --text-muted:    #64748b;
  --accent:        #3b82f6;
  --positive:      #34d399;
  --negative:      #f87171;
  --warning:       #fbbf24;
  --border:        rgba(148,163,184,0.12);
  --font-display:  'Georgia', 'Times New Roman', serif;
  --font-body:     -apple-system, BlinkMacSystemFont, 'Helvetica Neue', sans-serif;
  --font-mono:     'SF Mono', 'Cascadia Code', 'Fira Code', monospace;
}

/* ── Financial Colour Classes ──────────────────────────── */
.mw-pos { color: var(--positive) !important; }
.mw-neg { color: var(--negative) !important; }
.mw-warn { color: var(--warning) !important; }
.mw-accent { color: var(--accent) !important; }
.mw-muted { color: var(--text-muted) !important; }

/* ── Table container with rounded border ───────────────── */
.mw-table-wrap {
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  overflow: hidden;
  margin-bottom: var(--space-md);
}
.mw-table { width: 100%; border-collapse: collapse; }
.mw-table .mw-total {
  background: var(--bg-elevated);
  font-weight: 600;
}
.mw-table .mw-total td { border-top: 2px solid var(--border); }

/* ── KPI / Summary Card helpers ────────────────────────── */
div[style*="grid"] {
  gap: var(--space-md);
}

/* ── Report Header ─────────────────────────────────────── */
.mw-header {
  margin-bottom: 28px; padding-bottom: 20px;
  border-bottom: 1px solid var(--border);
}
.mw-header h1, .mw-header .mw-title {
  font-family: var(--font-display);
  font-size: 1.6em; font-weight: 700;
  letter-spacing: -0.02em;
  margin-bottom: 4px;
}
.mw-header .mw-subtitle {
  font-size: 0.85em; color: var(--text-muted);
}

/* ── Details / SuiteQL blocks ──────────────────────────── */
details {
  margin-top: var(--space-md);
}
details summary {
  cursor: pointer;
  font-size: 0.8em; font-weight: 500;
  color: var(--text-muted);
  letter-spacing: 0.04em;
  text-transform: uppercase;
  padding: var(--space-sm) 0;
  user-select: none;
  list-style: none;
}
details summary::-webkit-details-marker { display: none; }
details summary::before { content: '▸ '; }
details[open] summary::before { content: '▾ '; }
pre {
  background: var(--bg-elevated);
  color: var(--text-secondary);
  padding: var(--space-md) 20px;
  border-radius: 8px;
  font-family: var(--font-mono);
  font-size: 0.78em; line-height: 1.7;
  overflow-x: auto;
  border: 1px solid var(--border);
  margin-top: var(--space-sm);
}
code {
  font-family: var(--font-mono);
  font-size: 0.88em;
}

/* ── Status Cards ──────────────────────────────────────── */
.mw-success {
  background: rgba(52,211,153,0.08);
  border: 1px solid rgba(52,211,153,0.2);
  border-left: 3px solid var(--positive);
  border-radius: var(--radius);
  padding: 20px;
}
.mw-error {
  background: rgba(248,113,113,0.06);
  border: 1px solid rgba(248,113,113,0.2);
  border-left: 3px solid var(--negative);
  border-radius: var(--radius);
  padding: 20px;
}

/* ── Financial Statement Tables ────────────────────────── */
.mw-stmt { width:100%; border-collapse:collapse; font-size:0.875em; font-variant-numeric:tabular-nums; font-feature-settings:'tnum'; }
.mw-stmt td, .mw-stmt th { padding:8px 16px; }
.mw-stmt thead { background: var(--bg-elevated); }
.mw-stmt th {
  text-align:left; font-size:0.72em; font-weight:600;
  text-transform:uppercase; letter-spacing:0.06em;
  color:var(--text-muted); border-bottom:1px solid var(--border);
  white-space:nowrap;
}
.mw-stmt th.num, .mw-stmt td.num {
  text-align:right; font-family:var(--font-mono); font-size:0.85em;
}
.mw-stmt tbody tr { transition:background 0.15s ease; }
.mw-stmt tbody tr:hover { background:var(--bg-elevated); }
.mw-stmt-section td {
  font-size:0.78em; font-weight:600; text-transform:uppercase;
  letter-spacing:0.06em; color:var(--accent);
  padding-top:18px; padding-bottom:8px;
  border-bottom:1px solid var(--border);
  background:transparent;
}
.mw-stmt-subtotal td {
  border-top:1px solid var(--border);
  border-bottom:1px solid var(--border);
  font-weight:600; color:var(--text-primary);
  background:rgba(26,34,54,0.25);
}
.mw-stmt-total td {
  border-top:2px solid var(--text-muted);
  border-bottom:2px solid var(--text-muted);
  font-weight:700; color:var(--text-primary);
  background:var(--bg-elevated);
  padding-top:12px; padding-bottom:12px;
}
.mw-indent-1 td:first-child { padding-left:36px; }
.mw-indent-2 td:first-child { padding-left:56px; }

/* ── AR/AP Aging Report ────────────────────────────────── */
.mw-aging { margin-bottom: var(--space-lg); }
.mw-aging-row {
  display:flex; align-items:center; gap:12px;
  padding:10px 0; border-bottom:1px solid var(--border);
}
.mw-aging-row:last-child { border-bottom:none; }
.mw-aging-bucket {
  flex:0 0 100px;
  font-size:0.8em; font-weight:600;
  color:var(--text-secondary);
}
.mw-aging-bar {
  flex:1; height:20px;
  background:var(--bg-elevated);
  border-radius:4px; overflow:hidden;
}
.mw-aging-fill {
  height:100%; border-radius:4px;
  transition:width 0.5s ease;
}
.mw-aging-fill.current { background:var(--accent); }
.mw-aging-fill.days30 { background:var(--warning); }
.mw-aging-fill.days60 { background:#f97316; }
.mw-aging-fill.days90 { background:var(--negative); }
.mw-aging-fill.days120 { background:#dc2626; }
.mw-aging-amt {
  flex:0 0 110px; text-align:right;
  font-family:var(--font-mono); font-size:0.85em;
  font-variant-numeric:tabular-nums;
}
.mw-aging-pct {
  flex:0 0 50px; text-align:right;
  font-size:0.8em; color:var(--text-muted);
}

/* ── Dividers ──────────────────────────────────────────── */
hr {
  border: none;
  border-top: 1px solid var(--border);
  margin: var(--space-lg) 0;
}

/* ── Lists ─────────────────────────────────────────────── */
ul, ol {
  padding-left: var(--space-lg);
  color: var(--text-secondary);
  font-size: 0.875em;
  margin-bottom: var(--space-md);
}
li { margin-bottom: var(--space-xs); }
li::marker { color: var(--text-muted); }

/* ── SVG Charts & Visualizations ───────────────────────── */
svg {
  overflow: visible;
  font-family: var(--font-body);
}
svg text {
  fill: var(--text-secondary);
  font-size: 11px;
}
svg .mw-axis line, svg .mw-axis path {
  stroke: var(--border);
  stroke-width: 1;
}
svg .mw-axis text {
  fill: var(--text-muted);
  font-size: 10px;
  font-family: var(--font-mono);
}
svg .mw-grid line {
  stroke: var(--border);
  stroke-dasharray: 3 3;
}
svg .mw-bar { transition: opacity 0.15s ease; }
svg .mw-bar:hover { opacity: 0.8; }
svg .mw-label {
  fill: var(--text-primary);
  font-size: 11px;
  font-weight: 600;
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
}
svg .mw-legend text {
  fill: var(--text-secondary);
  font-size: 11px;
}

/* ── CSS-only Horizontal Bar Chart ─────────────────────── */
.mw-hbar {
  display: flex; align-items: center;
  gap: var(--space-sm);
  margin-bottom: 6px;
}
.mw-hbar-label {
  flex: 0 0 120px;
  font-size: 0.8em; color: var(--text-secondary);
  text-align: right;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.mw-hbar-track {
  flex: 1; height: 22px;
  background: var(--bg-elevated);
  border-radius: 4px; overflow: hidden;
}
.mw-hbar-fill {
  height: 100%;
  border-radius: 4px;
  background: var(--accent);
  transition: width 0.6s ease;
  min-width: 2px;
}
.mw-hbar-fill.pos { background: var(--positive); }
.mw-hbar-fill.neg { background: var(--negative); }
.mw-hbar-fill.warn { background: var(--warning); }
.mw-hbar-value {
  flex: 0 0 80px;
  font-size: 0.8em;
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
  color: var(--text-primary);
}

/* ── CSS-only Sparkline / Mini Metric ──────────────────── */
.mw-metric-row {
  display: flex; align-items: baseline;
  gap: var(--space-md);
  padding: var(--space-sm) 0;
  border-bottom: 1px solid var(--border);
}
.mw-metric-row:last-child { border-bottom: none; }
.mw-metric-label {
  flex: 1;
  font-size: 0.85em; color: var(--text-secondary);
}
.mw-metric-value {
  font-family: var(--font-mono);
  font-size: 1.05em; font-weight: 600;
  font-variant-numeric: tabular-nums;
  color: var(--text-primary);
}
.mw-metric-delta {
  font-size: 0.8em; font-weight: 600;
  font-family: var(--font-mono);
  padding: 2px 6px; border-radius: 4px;
}
.mw-metric-delta.up {
  color: var(--positive);
  background: rgba(52,211,153,0.1);
}
.mw-metric-delta.down {
  color: var(--negative);
  background: rgba(248,113,113,0.1);
}

/* ── Percentage gauge (CSS arc) ────────────────────────── */
.mw-gauge {
  position: relative;
  width: 100px; height: 50px;
  overflow: hidden;
  margin: 0 auto var(--space-sm);
}
.mw-gauge::before {
  content: '';
  display: block;
  width: 100px; height: 100px;
  border-radius: 50%;
  border: 8px solid var(--bg-elevated);
  border-bottom-color: transparent;
  border-left-color: transparent;
  transform: rotate(-45deg);
}

/* ── Chart Container ───────────────────────────────────── */
.mw-chart-wrap {
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: var(--space-lg);
  margin-bottom: var(--space-md);
}
.mw-chart-title {
  font-family: var(--font-display);
  font-size: 1.1em; font-weight: 600;
  color: var(--text-primary);
  margin-bottom: var(--space-xs);
}
.mw-chart-subtitle {
  font-size: 0.8em;
  color: var(--text-muted);
  margin-bottom: var(--space-md);
}

/* ── Animations ────────────────────────────────────────── */
@keyframes mw-fadeIn {
  from { opacity: 0; transform: translateY(8px); }
  to   { opacity: 1; transform: translateY(0); }
}
.mw-root { animation: mw-fadeIn 0.35s ease-out; }
.mw-root > div { animation: mw-fadeIn 0.4s ease-out both; }
.mw-root > div:nth-child(2) { animation-delay: 0.06s; }
.mw-root > div:nth-child(3) { animation-delay: 0.12s; }
.mw-root > div:nth-child(4) { animation-delay: 0.18s; }
.mw-root > div:nth-child(5) { animation-delay: 0.24s; }

/* ── Scrollbar ─────────────────────────────────────────── */
::-webkit-scrollbar { width: 6px; height: 6px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: var(--border); border-radius: 3px; }
::-webkit-scrollbar-thumb:hover { background: var(--text-muted); }
</style>
</head>
<body>${sanitized}</body>
</html>`;

  return (
    <iframe
      srcDoc={srcDoc}
      sandbox="allow-same-origin"
      className="widget-iframe"
      title="Agent widget"
      onLoad={(e) => {
        const frame = e.target;
        try {
          const h = frame.contentDocument.body.scrollHeight;
          frame.style.height = `${h + 20}px`;
        } catch {
          /* cross-origin fallback */
        }
      }}
    />
  );
}

/**
 * Collapsible phase section with Bloomberg-style accordion header.
 */
function PhaseAccordion({ label, icon, defaultOpen, children, accentColor }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className={`phase-accordion ${open ? "open" : ""}`}>
      <button
        className="phase-accordion-header"
        onClick={() => setOpen(!open)}
        style={{ "--phase-accent": accentColor }}
      >
        <span className="phase-accordion-icon">{icon}</span>
        <span className="phase-accordion-label">{label}</span>
        <span className={`phase-accordion-arrow ${open ? "open" : ""}`}>&#9656;</span>
      </button>
      {open && <div className="phase-accordion-body">{children}</div>}
    </div>
  );
}

/**
 * Render Phase content (segments with widgets or plain markdown).
 */
function PhaseContent({ content }) {
  const segments = useMemo(() => parseSegments(content), [content]);

  if (segments.length === 0 && content) {
    return <FinanceRenderer content={content} />;
  }

  return (
    <>
      {segments.map((seg, i) =>
        seg.type === "widget" ? (
          <WidgetFrame key={i} html={seg.content} />
        ) : (
          <div key={i} className="message-body">
            <FinanceRenderer content={seg.content} />
          </div>
        ),
      )}
    </>
  );
}

export default function MessageRenderer({ content, phase1, phase2, loading }) {
  const hasPhases = phase1 || phase2;

  if (!content && loading) {
    return (
      <div className="message-loading">
        <div className="loading-dots">
          <span /><span /><span />
        </div>
        <span>Analyzing...</span>
      </div>
    );
  }

  // Two-phase mode: show collapsible accordions
  if (hasPhases) {
    return (
      <div className="phase-container">
        {phase1 && (
          <PhaseAccordion
            label="Agent Reasoning"
            icon="&#9881;"
            defaultOpen={false}
            accentColor="#4f8ff7"
          >
            <PhaseContent content={phase1} />
          </PhaseAccordion>
        )}
        {phase2 && (
          <PhaseAccordion
            label="Formatted Report"
            icon="&#9632;"
            defaultOpen={true}
            accentColor="#34d399"
          >
            <PhaseContent content={phase2} />
          </PhaseAccordion>
        )}
        {loading && <span className="cursor-blink">&#9610;</span>}
      </div>
    );
  }

  // Fallback: single-phase (no phase split)
  const segments = useMemo(() => parseSegments(content), [content]);

  if (segments.length === 0 && content) {
    return (
      <div className="message-body">
        <FinanceRenderer content={content} />
      </div>
    );
  }

  return (
    <div className="message-segments">
      {segments.map((seg, i) =>
        seg.type === "widget" ? (
          <WidgetFrame key={i} html={seg.content} />
        ) : (
          <div key={i} className="message-body">
            <FinanceRenderer content={seg.content} />
          </div>
        ),
      )}
      {loading && <span className="cursor-blink">&#9610;</span>}
    </div>
  );
}
