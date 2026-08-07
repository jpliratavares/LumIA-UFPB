import { defineConfig } from "vite";
import react from "@vitejs/plugin-react-swc";
import path from "path";
import { componentTagger } from "lovable-tagger";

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
      "/admin": process.env.VITE_API_TARGET ?? "http://localhost:8000",
      "/analytics": process.env.VITE_API_TARGET ?? "http://localhost:8000",
      "/api": process.env.VITE_API_TARGET ?? "http://localhost:8000",
      "/chat": process.env.VITE_API_TARGET ?? "http://localhost:8000",
      "/preindex": process.env.VITE_API_TARGET ?? "http://localhost:8000",
      "/sigaa": process.env.VITE_API_TARGET ?? "http://localhost:8000",
      "/subjects": process.env.VITE_API_TARGET ?? "http://localhost:8000",
    },
  },

  plugins: [react(), mode === "development" && componentTagger()].filter(Boolean),

  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
}));
