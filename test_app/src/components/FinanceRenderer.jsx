import { useState, useMemo } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

/**
 * Detect whether a markdown table row contains financial/numeric data.
 */
function isFinancialValue(text) {
  if (!text) return false;
  return /^[\s]*[\-]?\$?[\d,]+\.?\d*[\s]*%?$/.test(text.trim());
}

/**
 * Format currency values with proper styling.
 */
function formatCurrency(text) {
  if (!text) return text;
  const trimmed = text.trim();
  // Detect negative values
  const isNegative = trimmed.startsWith("-") || trimmed.startsWith("(");
  return { text: trimmed, isNegative };
}

/**
 * Finance-aware Markdown renderer.
 * - Tables get financial styling (right-aligned numbers, negative in red)
 * - Headers detected as report titles
 * - Collapsible SuiteQL query blocks
 */
export default function FinanceRenderer({ content }) {
  const [expandedQueries, setExpandedQueries] = useState({});

  // Detect and extract SuiteQL/SQL blocks for collapsible display
  const { segments } = useMemo(() => {
    if (!content) return { segments: [] };

    const segs = [];
    // Match ```sql ... ``` or SuiteQL code blocks
    const sqlRegex = /```(?:sql|suiteql)\s*\n([\s\S]*?)```/gi;
    let lastIndex = 0;
    let match;
    let queryIndex = 0;

    while ((match = sqlRegex.exec(content)) !== null) {
      if (match.index > lastIndex) {
        segs.push({ type: "markdown", content: content.slice(lastIndex, match.index) });
      }
      segs.push({ type: "sql", content: match[1].trim(), id: queryIndex++ });
      lastIndex = sqlRegex.lastIndex;
    }

    if (lastIndex < content.length) {
      segs.push({ type: "markdown", content: content.slice(lastIndex) });
    }

    return { segments: segs.length > 0 ? segs : [{ type: "markdown", content }] };
  }, [content]);

  const toggleQuery = (id) => {
    setExpandedQueries((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const customComponents = {
    table: ({ children, ...props }) => (
      <div className="fin-table-wrapper">
        <table className="fin-table" {...props}>{children}</table>
      </div>
    ),
    thead: ({ children, ...props }) => (
      <thead className="fin-thead" {...props}>{children}</thead>
    ),
    th: ({ children, ...props }) => (
      <th className="fin-th" {...props}>{children}</th>
    ),
    td: ({ children, ...props }) => {
      const text = typeof children === "string" ? children :
        Array.isArray(children) ? children.join("") : String(children || "");
      const isNumeric = isFinancialValue(text);
      const { isNegative } = isNumeric ? formatCurrency(text) : { isNegative: false };
      return (
        <td
          className={`fin-td ${isNumeric ? "fin-numeric" : ""} ${isNegative ? "fin-negative" : ""}`}
          {...props}
        >
          {children}
        </td>
      );
    },
    h1: ({ children, ...props }) => (
      <h1 className="fin-report-title" {...props}>{children}</h1>
    ),
    h2: ({ children, ...props }) => (
      <h2 className="fin-section-title" {...props}>{children}</h2>
    ),
    h3: ({ children, ...props }) => (
      <h3 className="fin-subsection" {...props}>{children}</h3>
    ),
    strong: ({ children, ...props }) => {
      const text = typeof children === "string" ? children :
        Array.isArray(children) ? children.join("") : "";
      // Detect summary/total rows
      const isSummary = /total|net income|gross profit|ebitda|revenue/i.test(text);
      return (
        <strong className={isSummary ? "fin-summary-label" : ""} {...props}>
          {children}
        </strong>
      );
    },
  };

  return (
    <div className="fin-report">
      {segments.map((seg, i) =>
        seg.type === "sql" ? (
          <div key={i} className="fin-sql-block">
            <button
              className="fin-sql-toggle"
              onClick={() => toggleQuery(seg.id)}
            >
              <span className="fin-sql-icon">⟨/⟩</span>
              <span>View SuiteQL Query</span>
              <span className={`fin-sql-arrow ${expandedQueries[seg.id] ? "open" : ""}`}>▸</span>
            </button>
            {expandedQueries[seg.id] && (
              <pre className="fin-sql-code">
                <code>{seg.content}</code>
              </pre>
            )}
          </div>
        ) : (
          <div key={i} className="fin-markdown-section">
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              components={customComponents}
            >
              {seg.content}
            </ReactMarkdown>
          </div>
        )
      )}
    </div>
  );
}
