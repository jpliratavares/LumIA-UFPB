import { defineConfig } from "vite";
import react from "@vitejs/plugin-react-swc";
import path from "path";
import { componentTagger } from "lovable-tagger";

const apiTarget = process.env.VITE_API_TARGET ?? "http://localhost:8000";

const apiProxy = {
  target: apiTarget,
  changeOrigin: true,
  timeout: 0,
  proxyTimeout: 0,
};

// https://vitejs.dev/config/
export default defineConfig(({ mode }) => ({
  server: {
    host: "::",
    port: 8080,
    allowedHosts: [".ngrok-free.app"],
    watch: {
      usePolling: true,
      interval: 300,
    },

    proxy: {
      "/admin": apiProxy,
      "/api": apiProxy,
      "/chat": apiProxy,
      "/preindex": apiProxy,
      "/sigaa": apiProxy,
      "/subjects": apiProxy,
    },
  },

  plugins: [react(), mode === "development" && componentTagger()].filter(Boolean),

  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
}));