import { useState, useEffect, useRef } from "react";

/**
 * Live elapsed timer that counts up while streaming, then freezes at final time.
 */
export default function QueryTimer({ streaming, startTime }) {
  const [elapsed, setElapsed] = useState(0);
  const intervalRef = useRef(null);

  useEffect(() => {
    if (streaming && startTime) {
      intervalRef.current = setInterval(() => {
        setElapsed(Date.now() - startTime);
      }, 100);
    }
    return () => clearInterval(intervalRef.current);
  }, [streaming, startTime]);

  useEffect(() => {
    if (!streaming) {
      clearInterval(intervalRef.current);
    }
  }, [streaming]);

  if (!startTime) return null;

  const secs = (elapsed / 1000).toFixed(1);
  const mins = Math.floor(elapsed / 60000);
  const display = mins > 0 ? `${mins}m ${((elapsed % 60000) / 1000).toFixed(1)}s` : `${secs}s`;

  return (
    <div className={`query-timer ${streaming ? "active" : "done"}`}>
      <span className="timer-icon">{streaming ? "⏱" : "✓"}</span>
      <span className="timer-value">{display}</span>
      {streaming && <span className="timer-label">elapsed</span>}
      {!streaming && <span className="timer-label">total</span>}
    </div>
  );
}
