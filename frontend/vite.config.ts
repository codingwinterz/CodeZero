import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// The browser only ever talks to Vite. /api and /ws are proxied to FastAPI, so a phone on the same
// network needs one address. Set CODEZERO_HOST=0.0.0.0 to accept other devices.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  const target = env.CODEZERO_BACKEND || "http://127.0.0.1:8000";
  const host = env.CODEZERO_HOST || "127.0.0.1";
  // changeOrigin stays off so the backend can check that Origin and Host match.
  const proxy = {
    "/api": { target },
    "/ws": { target, ws: true },
  };

  return {
    plugins: [react(), tailwindcss()],
    server: { host, port: 5173, strictPort: true, proxy },
    preview: { host, port: 4173, strictPort: true, proxy },
  };
});
