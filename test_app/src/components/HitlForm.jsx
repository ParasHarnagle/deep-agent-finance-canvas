import { useState, useMemo } from "react";

/**
 * Dynamic HITL approval form.
 *
 * Renders editable fields from the agent's draft data and lets the user
 * approve (with optional modifications) or cancel.
 */
export default function HitlForm({ data, onSubmit, onCancel }) {
  const draft = data.draft || {};
  const [formData, setFormData] = useState(draft);

  const fields = useMemo(() => {
    return Object.entries(draft).map(([key, value]) => ({
      key,
      label: key
        .replace(/_/g, " ")
        .replace(/\b\w/g, (c) => c.toUpperCase()),
      value,
      type:
        typeof value === "number"
          ? "number"
          : typeof value === "boolean"
            ? "checkbox"
            : "text",
    }));
  }, [draft]);

  const handleChange = (key, value) => {
    setFormData((prev) => ({ ...prev, [key]: value }));
  };

  return (
    <div className="hitl-form">
      <div className="hitl-header">
        <h3>Review &amp; Approve</h3>
        <p className="hitl-tool">
          {data.tool_name?.replace(/_/g, " ") || "Approval Required"}
        </p>
      </div>

      <div className="hitl-fields">
        {fields.map((f) => (
          <div key={f.key} className="hitl-field">
            <label htmlFor={`hitl-${f.key}`}>{f.label}</label>
            {f.type === "checkbox" ? (
              <input
                id={`hitl-${f.key}`}
                type="checkbox"
                checked={!!formData[f.key]}
                onChange={(e) => handleChange(f.key, e.target.checked)}
              />
            ) : (
              <input
                id={`hitl-${f.key}`}
                type={f.type}
                value={formData[f.key] ?? ""}
                onChange={(e) =>
                  handleChange(
                    f.key,
                    f.type === "number" ? +e.target.value : e.target.value,
                  )
                }
              />
            )}
          </div>
        ))}
      </div>

      <div className="hitl-actions">
        <button
          className="hitl-approve"
          onClick={() => onSubmit({ approved: true, data: formData })}
        >
          Approve
        </button>
        <button className="hitl-reject" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </div>
  );
}
