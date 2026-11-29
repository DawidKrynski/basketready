import { defineConfig } from "vite";
import { fixtureServer } from "./fixtures/server";
export default defineConfig(({ mode }) => ({
  base: "./",
  define: {
    __FIXTURES__: JSON.stringify(mode === "fixtures"),
    __DEMO_CLOCK__: JSON.stringify(process.env.BR_CLOCK_MODE !== "business"),
  },
  plugins: mode === "fixtures" ? [fixtureServer()] : [],
  build: {
    outDir: "static",
    emptyOutDir: true,
    sourcemap: false,
    target: "es2022",
  },
  server: {
    port: 5178,
    strictPort: true,
    ...(mode !== "fixtures"
      ? {
          proxy: {
            "/api": process.env.BR_API_TARGET || "http://127.0.0.1:52783",
            "/csp": process.env.BR_API_TARGET || "http://127.0.0.1:52783",
          },
        }
      : {}),
  },
}));
