import { resolve } from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  root: import.meta.dirname,
  plugins: [react(), tailwindcss()],
  build: { outDir: resolve(import.meta.dirname, "dist"), emptyOutDir: true, target: "es2020" },
  // `npm run dev:portal` proxies to a running `los serve` (portal token is read from the served page in production).
  server: { proxy: { "/api": "http://127.0.0.1:8765", "/artifacts": "http://127.0.0.1:8765", "/sdk": "http://127.0.0.1:8765" } },
});
