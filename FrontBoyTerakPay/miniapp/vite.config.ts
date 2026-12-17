import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import path from "node:path";

export default defineConfig({
  // Mini App `/app/` yo'li ostida beriladi — domen ildizini admin paneli
  // egallaydi. Telegram WebApp tugmasi https://app.boyterak.uz/app/... ni
  // ochadi (eski https://boyterak.nyrosoft.uz/app/ ham ishlaydi).
  base: "/app/",
  plugins: [react(), tailwindcss()],
  test: {
    environment: "jsdom",
    setupFiles: "./src/test/setup.ts",
    globals: true,
    exclude: ["e2e/**", "node_modules/**", "dist/**"],
  },
  resolve: {
    alias: { "@": path.resolve(__dirname, "./src") },
  },
  build: {
    // Mini App mobil tarmoqda ochiladi — bundle kichik bo'lishi muhim.
    target: "es2020",
    sourcemap: false,
  },
});
