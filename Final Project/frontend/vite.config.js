import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const extraHosts = (process.env.VITE_ALLOWED_HOSTS || "")
  .split(",")
  .map((h) => h.trim())
  .filter(Boolean);

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    allowedHosts: [".trycloudflare.com", ...extraHosts],
    proxy: { "/api": { target: "http://127.0.0.1:8000", changeOrigin: true } },
  },
});
