import { createLogger, defineConfig, loadEnv, type ProxyOptions } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// A tab that refreshes or a backend that restarts drops its sockets. That is normal, but Vite prints a stack
// trace each time. Vite adds its own proxy listeners after configure() runs, so only the logger can filter them.
const DROPPED = new Set(["ECONNABORTED", "ECONNRESET", "EPIPE"]);

function quietProxy(target: string) {
  const logger = createLogger();
  const logError = logger.error;
  logger.error = (msg, options) => {
    const code = (options?.error as { code?: string } | null | undefined)?.code ?? "";
    const dropped = DROPPED.has(code) && /ws proxy (socket )?error/.test(msg);
    const refused = code === "ECONNREFUSED" && /(http|ws) proxy error/.test(msg);
    if (!dropped && !refused) logError(msg, options);
  };

  let down = false;
  const configure: ProxyOptions["configure"] = (server) => {
    // The project has no Node types, so the event method is typed here.
    const proxy = server as unknown as { on(event: string, listener: (err: { code?: string }) => void): void };
    proxy.on("error", (err) => {
      if (err.code !== "ECONNREFUSED" || down) return;
      down = true;
      logger.warn(`Backend not reachable at ${target}. Screens reconnect when it is back.`, { timestamp: true });
    });
    const up = () => {
      down = false;
    };
    proxy.on("proxyRes", up);
    proxy.on("open", up);
  };
  return { logger, configure };
}

// The browser only ever talks to Vite. /api and /ws are proxied to FastAPI, so a phone on the same
// network needs one address. Set CODEZERO_HOST=0.0.0.0 to accept other devices.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  const target = env.CODEZERO_BACKEND || "http://127.0.0.1:8000";
  const host = env.CODEZERO_HOST || "127.0.0.1";
  // changeOrigin stays off so the backend can check that Origin and Host match.
  const { logger, configure } = quietProxy(target);
  const proxy = {
    "/api": { target, configure },
    "/ws": { target, ws: true, configure },
  };

  return {
    customLogger: logger,
    plugins: [react(), tailwindcss()],
    server: { host, port: 5173, strictPort: true, proxy },
    preview: { host, port: 4173, strictPort: true, proxy },
  };
});
