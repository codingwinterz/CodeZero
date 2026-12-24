import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// The browser talks to Vite on the same origin for /api (proxied to FastAPI),
// while WebSockets connect directly to FastAPI in dev to avoid Windows proxy ECONNABORTED noise.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  const backend = env.CODEZERO_BACKEND || "http://127.0.0.1:8000";
  const wsTarget = `${backend.replace(/^http/, "ws").replace(/\/$/, "")}/ws`;
  const proxy = {
    "/api": { target: backend, changeOrigin: true },
  };

  return {
    define: {
      __CODEZERO_DEV_WS_URL__: JSON.stringify(wsTarget),
    },
    plugins: [react(), tailwindcss()],
    server: { port: 5173, proxy },
    preview: { port: 4173, proxy },
  };
});
