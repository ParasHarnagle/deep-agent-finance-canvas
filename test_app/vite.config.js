import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import fs from "fs";
import path from "path";

// Read the MCP token from a local token file at dev-server startup.
// Place your MCP access token in ./mcp_token.txt (git-ignored).
// Restart vite after refreshing the token file.
const TOKEN_FILE = path.resolve(__dirname, "mcp_token.txt");
let mcpNsToken = "";
try {
  mcpNsToken = fs.readFileSync(TOKEN_FILE, "utf-8").trim();
  console.log("\u2705 Loaded MCP NS token from", TOKEN_FILE, `(${mcpNsToken.length} chars)`);
} catch (e) {
  console.warn("\u26A0\uFE0F  Could not read MCP token file:", TOKEN_FILE, e.message);
}

export default defineConfig({
  plugins: [react()],
  define: {
    // Inject as a string constant available via import.meta.env
    "import.meta.env.VITE_MCP_NS_TOKEN": JSON.stringify(mcpNsToken),
  },
  server: {
    port: 3000,
    proxy: {
      "/lc_wf": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
});
