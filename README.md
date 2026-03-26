# Deep Agent Finance Canvas

A **two-phase Deep Agent** prototype built on **LangGraph** that generates production-grade financial infographics, ERP-style reports, and interactive data visualisations — streamed as **Server-Sent Events (SSE)** to a **React + Vite** canvas.

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│  React Canvas (test_app/)                               │
│  MessageRenderer → sandboxed iframe with design system  │
└────────────────────────┬────────────────────────────────┘
                         │ SSE /lc_wf/stream
┌────────────────────────▼────────────────────────────────┐
│  FastAPI Server (server.py + routes.py)                  │
├─────────────────────────────────────────────────────────┤
│  Phase 1 – Reasoning Agent (Sonnet)                     │
│    • LangGraph state machine with tool nodes             │
│    • MCP tool integration (ERP / CRM connectors)         │
│    • Skills-based prompt injection (SKILL.md files)       │
├─────────────────────────────────────────────────────────┤
│  Phase 2 – Formatter Agent (Haiku / Sonnet)              │
│    • response_format SKILL.md (970+ lines)               │
│    • Financial statement widgets, charts, KPI cards       │
│    • Outputs semantic HTML streamed to the canvas         │
└─────────────────────────────────────────────────────────┘
```

### Key Concepts

| Concept | Description |
|---------|-------------|
| **Skills Pattern** | Each agent capability is a self-contained `SKILL.md` file loaded at runtime — finance_read, finance_create, finance_update, response_format |
| **Two-Phase Pipeline** | Phase 1 reasons over data + calls tools → Phase 2 formats the result into rich financial HTML using the response_format skill |
| **SSE Canvas** | The React frontend renders streamed HTML inside a sandboxed iframe with a full design system (280+ CSS variables, financial statement classes) |
| **MCP Adapter** | `mcp_adapter.py` converts MCP `AgentTool` objects into LangChain `StructuredTool` instances for LangGraph compatibility |

## Project Structure

```
deep-agent-finance-canvas/
├── server.py              # Standalone FastAPI server (uvicorn)
├── routes.py              # /lc_wf/stream SSE endpoint
├── config.py              # Model IDs, regions, settings
├── generators.py          # LangGraph graph builder + streaming generator
├── sse.py                 # SSE formatting helpers
├── mcp_adapter.py         # MCP → LangChain tool adapter
├── context_loader.py      # Few-shot + episodic memory injection
├── _import_fix.py         # Module shimming for standalone mode
├── agents/
│   ├── deep_agent.py      # Phase 1 reasoning agent
│   ├── read_agent.py      # Read-specialised sub-agent
│   ├── create_agent.py    # Create-specialised sub-agent
│   └── update_agent.py    # Update-specialised sub-agent
├── skills/
│   ├── finance_read/SKILL.md
│   ├── finance_create/SKILL.md
│   ├── finance_update/SKILL.md
│   └── response_format/SKILL.md   # 970-line formatting bible
├── test_app/                       # React + Vite frontend
│   ├── src/components/
│   │   ├── ChatView.jsx            # Chat interface + SSE consumer
│   │   ├── MessageRenderer.jsx     # Sandboxed iframe renderer + design system
│   │   ├── FinanceRenderer.jsx     # Financial data formatting
│   │   ├── ToolActivity.jsx        # Tool call visualisation
│   │   ├── HitlForm.jsx            # Human-in-the-loop approval form
│   │   └── QueryTimer.jsx          # Execution timer
│   └── src/styles/chat.css         # Dark finance theme
└── requirements.txt
```

## Quick Start

### Prerequisites
- Python 3.11+
- Node.js 18+
- AWS credentials configured (for Bedrock) **or** `ANTHROPIC_API_KEY` env var

### Backend

```bash
# Create and activate a virtualenv
python -m venv .venv && source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Set environment variables
export AWS_REGION=us-east-1          # or your Bedrock region
# export ANTHROPIC_API_KEY=sk-...   # alternative: direct Anthropic API

# Run the server
python -m lc_workflows.server
# → Listening on http://localhost:8000
```

### Frontend

```bash
cd test_app
npm install

# (Optional) Place an MCP access token for ERP connectors
echo "your-token-here" > mcp_token.txt

npm run dev
# → http://localhost:3000  (proxies /lc_wf → :8000)
```

### Try It

Open http://localhost:3000 and type a query like:

- *"Show me AR aging by customer"*
- *"What's the cash flow statement for last quarter?"*
- *"Compare budget vs actual for Q3"*

The agent will reason, call tools (if configured), and stream a formatted financial report to the canvas.

## Configuration

All settings are in `config.py`:

| Setting | Default | Description |
|---------|---------|-------------|
| `model_id` | `us.anthropic.claude-sonnet-4-5-20250929-v1:0` | Phase 1 reasoning model |
| `formatter_model_id` | `global.anthropic.claude-haiku-4-5-20251001-v1:0` | Phase 2 formatting model |
| `max_tool_calls` | `15` | Max tool invocations per request |
| `temperature` | `0.1` | LLM temperature |
| `max_tokens` | `16384` | Max output tokens |

## Visualisation Capabilities

The response_format skill (`skills/response_format/SKILL.md`) supports:

- **Financial Statements** — Income Statement (P&L), Balance Sheet, Cash Flow Statement, Trial Balance
- **Reports** — AR/AP Aging, Budget vs Actual Variance, Customer/Vendor Concentration
- **Charts** — SVG Bar, Horizontal Bar, Waterfall, CSS Donut, Sparklines
- **Dashboards** — Working Capital KPI, Margin Analysis, Multi-KPI cards
- **Tables** — Sortable data tables with conditional formatting

All rendered inside a sandboxed iframe with a Bloomberg-inspired dark finance design system.

## License

MIT
