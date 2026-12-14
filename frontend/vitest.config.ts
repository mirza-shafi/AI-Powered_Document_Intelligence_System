import path from "node:path";

import { defineConfig } from "vitest/config";

export default defineConfig({
  // Vite 8 transforms TSX with oxc; use React's automatic runtime like Next does.
  oxc: { jsx: { runtime: "automatic" } },
  resolve: { alias: { "@": path.resolve(__dirname, "src") } },
  test: {
    environment: "jsdom",
    setupFiles: ["./tests/setup.ts"],
    include: ["tests/**/*.test.{ts,tsx}"],
    restoreMocks: true,
  },
});
