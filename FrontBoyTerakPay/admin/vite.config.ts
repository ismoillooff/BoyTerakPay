import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import path from "node:path";

export default defineConfig({
  // Admin paneli domen ILDIZIDA: https://boyterak.nyrosoft.uz/
  base: "/",
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(import.meta.dirname, "./src") } },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    globals: true,
    exclude: ["e2e/**", "node_modules/**", "dist/**"],
  },
  build: {
    target: "es2022",
    sourcemap: false,
    rollupOptions: {
      output: {
        // React'ni alohida chunk'ga ajratamiz — sahifalar o'zgarganda
        // brauzer uni qayta yuklamaydi.
        manualChunks(id) {
          if (id.includes("node_modules/react") || id.includes("node_modules/@remix-run")) {
            return "react";
          }
          return undefined;
        },
      },
    },
  },
});
/// <reference types="vitest" />
