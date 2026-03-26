import { useState } from "react";
import ChatView from "./components/ChatView";
import "./App.css";
import "./styles/chat.css";

const ENDPOINTS = [
  { key: "read", label: "Read", path: "/lc_wf/read" },
  { key: "create", label: "Create", path: "/lc_wf/create" },
  { key: "update", label: "Update", path: "/lc_wf/update" },
];

export default function App() {
  const [endpoint, setEndpoint] = useState(ENDPOINTS[0]);

  return (
    <div className="app">
      <header className="app-header">
        <h1>oCFO Finance Agent</h1>
        <div className="endpoint-selector">
          {ENDPOINTS.map((ep) => (
            <button
              key={ep.key}
              className={`ep-btn ${endpoint.key === ep.key ? "active" : ""}`}
              onClick={() => setEndpoint(ep)}
            >
              {ep.label}
            </button>
          ))}
        </div>
      </header>
      <ChatView endpoint={endpoint} />
    </div>
  );
}
