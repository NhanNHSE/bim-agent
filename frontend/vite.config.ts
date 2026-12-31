import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Khi phát triển: `npm run dev` (cổng 5173) chuyển /api sang máy chủ Python ở 8765.
// Khi dùng thật: `npm run build` ra frontend/dist, `python -m backend web` phục vụ luôn cả giao diện.
export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    proxy: { "/api": "http://127.0.0.1:8765" },
  },
  build: { outDir: "dist", emptyOutDir: true, chunkSizeWarningLimit: 1200 },
  test: { include: ["src/**/*.test.ts"] },
});
