import { useState, useRef, useEffect, useCallback } from "react";
import MessageRenderer from "./MessageRenderer";
import HitlForm from "./HitlForm";
import QueryTimer from "./QueryTimer";
import ToolActivity from "./ToolActivity";

export default function ChatView({ endpoint }) {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [hitlRequest, setHitlRequest] = useState(null);
  const [threadId, setThreadId] = useState(null);
  const [queryStartTime, setQueryStartTime] = useState(null);
  const [activeTools, setActiveTools] = useState([]);
  const bottomRef = useRef(null);
  const abortRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, hitlRequest]);

  // Reset conversation when switching endpoints
  useEffect(() => {
    setMessages([]);
    setHitlRequest(null);
    setThreadId(null);
  }, [endpoint]);

  // Stable session id for the lifetime of this component mount
  const sessionIdRef = useRef(crypto.randomUUID());

  const sendMessage = useCallback(
    async (overrideBody = null) => {
      const body = overrideBody || {
        input: input,
        client_id: import.meta.env.VITE_CLIENT_ID || "YOUR_CLIENT_ID",
        client_type: import.meta.env.VITE_CLIENT_TYPE || "ns",
        session_id: sessionIdRef.current,
        chat_transaction_id: crypto.randomUUID(),
      };
      if (!overrideBody) {
        if (!input.trim() || streaming) return;
        setMessages((prev) => [...prev, { role: "user", content: input }]);
        setInput("");
      }

      setStreaming(true);
      setHitlRequest(null);
      setQueryStartTime(Date.now());
      setActiveTools([]);

      // Placeholder for assistant response
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: "", loading: true },
      ]);

      let accumulated = "";
      let phase1Content = "";
      let phase2Content = "";
      let currentPhase = 1;

      // Build headers — include MCP token when available
      const headers = { "Content-Type": "application/json" };
      const mcpToken = import.meta.env.VITE_MCP_NS_TOKEN;
      if (mcpToken) {
        headers["mcp_ns_token"] = mcpToken;
      }

      try {
        abortRef.current = new AbortController();
        const res = await fetch(endpoint.path, {
          method: "POST",
          headers,
          body: JSON.stringify(body),
          signal: abortRef.current.signal,
        });

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split("\n");
          buffer = lines.pop() || "";

          let eventType = "";
          for (const line of lines) {
            if (line.startsWith("event: ")) {
              eventType = line.slice(7).trim();
            } else if (line.startsWith("data: ") && eventType) {
              try {
                const data = JSON.parse(line.slice(6));

                if (eventType === "delta" && data.delta) {
                  accumulated += data.delta;
                  if (currentPhase === 1) {
                    phase1Content += data.delta;
                  } else {
                    phase2Content += data.delta;
                  }
                  setMessages((prev) => {
                    const updated = [...prev];
                    updated[updated.length - 1] = {
                      role: "assistant",
                      content: accumulated,
                      phase1: phase1Content,
                      phase2: phase2Content,
                      loading: false,
                    };
                    return updated;
                  });
                } else if (eventType === "phase") {
                  currentPhase = data.phase || 2;
                } else if (eventType === "hitl_request") {
                  setThreadId(data.thread_id);
                  setHitlRequest(data);
                } else if (eventType === "end") {
                  if (data.thread_id) setThreadId(data.thread_id);
                } else if (eventType === "tool") {
                  const toolName = data.tool || data.name || "tool";
                  const toolStatus = data.status || "start";
                  setActiveTools((prev) => {
                    const existing = prev.findIndex((t) => t.name === toolName);
                    if (existing >= 0) {
                      const updated = [...prev];
                      updated[existing] = { name: toolName, status: toolStatus };
                      return updated;
                    }
                    return [...prev, { name: toolName, status: toolStatus }];
                  });
                } else if (eventType === "heartbeat") {
                  // Connection keepalive — nothing to render
                } else if (eventType === "error") {
                  const errMsg = data.error?.message || JSON.stringify(data);
                  accumulated += `\n\n⚠️ ${errMsg}`;
                  setMessages((prev) => {
                    const updated = [...prev];
                    updated[updated.length - 1] = {
                      role: "assistant",
                      content: accumulated,
                      loading: false,
                    };
                    return updated;
                  });
                }
              } catch {
                /* skip malformed JSON */
              }
              eventType = "";
            }
          }
        }
      } catch (err) {
        if (err.name !== "AbortError") {
          setMessages((prev) => {
            const updated = [...prev];
            updated[updated.length - 1] = {
              role: "assistant",
              content: `Error: ${err.message}`,
              loading: false,
            };
            return updated;
          });
        }
      } finally {
        setStreaming(false);
      }
    },
    [input, streaming, endpoint],
  );

  const handleHitlSubmit = useCallback(
    (approvalData) => {
      setHitlRequest(null);
      sendMessage({
        resume: true,
        thread_id: threadId,
        approval: approvalData,
        client_id: import.meta.env.VITE_CLIENT_ID || "YOUR_CLIENT_ID",
        client_type: import.meta.env.VITE_CLIENT_TYPE || "ns",
        session_id: sessionIdRef.current,
      });
    },
    [threadId, sendMessage],
  );

  const handleHitlCancel = useCallback(() => {
    setHitlRequest(null);
    sendMessage({
      resume: true,
      thread_id: threadId,
      approval: { approved: false, reason: "User cancelled" },
      client_id: import.meta.env.VITE_CLIENT_ID || "YOUR_CLIENT_ID",
      client_type: import.meta.env.VITE_CLIENT_TYPE || "ns",
      session_id: sessionIdRef.current,
    });
  }, [threadId, sendMessage]);

  return (
    <div className="chat-container">
      <div className="messages">
        {messages.map((msg, i) => (
          <div key={i} className={`message ${msg.role}`}>
            <div className="message-meta">
              <span className="message-label">
                {msg.role === "user" ? "You" : "Finance Agent"}
              </span>
              {msg.role === "assistant" && msg.timestamp && (
                <span className="message-timestamp">{msg.timestamp}</span>
              )}
            </div>
            {msg.role === "assistant" ? (
              <MessageRenderer
                content={msg.content}
                phase1={msg.phase1}
                phase2={msg.phase2}
                loading={msg.loading}
              />
            ) : (
              <div className="message-text">{msg.content}</div>
            )}
          </div>
        ))}

        {streaming && (
          <div className="stream-status">
            <QueryTimer streaming={streaming} startTime={queryStartTime} />
            <ToolActivity tools={activeTools} />
          </div>
        )}

        {!streaming && queryStartTime && messages.length > 0 && messages[messages.length - 1].role === "assistant" && (
          <div className="stream-status completed">
            <QueryTimer streaming={false} startTime={queryStartTime} />
          </div>
        )}

        {hitlRequest && (
          <HitlForm
            data={hitlRequest}
            onSubmit={handleHitlSubmit}
            onCancel={handleHitlCancel}
          />
        )}

        <div ref={bottomRef} />
      </div>

      <div className="input-bar">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && sendMessage()}
          placeholder={`Ask a financial question...`}
          disabled={streaming}
        />
        <button
          onClick={() => sendMessage()}
          disabled={streaming || !input.trim()}
        >
          {streaming ? "Analyzing..." : "Ask"}
        </button>
      </div>
    </div>
  );
}
