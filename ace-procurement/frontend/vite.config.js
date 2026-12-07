import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development the React app calls /api/... and Vite forwards it to Django.

const additionalAllowedHosts = (process.env.VITE_ALLOWED_HOSTS ?? "")
  .split(",")
  .map((host) => host.trim())
  .filter(Boolean);

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    allowedHosts: [".trycloudflare.com", ...additionalAllowedHosts],
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
});
