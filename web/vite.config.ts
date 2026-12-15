import { chmodSync } from "node:fs";
import { join } from "node:path";
import { defineConfig } from "vite";
import { fixtureServer } from "./fixtures/server";
export default defineConfig(({ mode }) => ({
  base: "./",
  define: {
    __FIXTURES__: JSON.stringify(mode === "fixtures"),
    __DEMO_CLOCK__: JSON.stringify(process.env.BR_CLOCK_MODE !== "business"),
  },
  plugins:
    mode === "fixtures"
      ? [fixtureServer()]
      : [
          {
            name: "sco-static-permissions",
            apply: "build",
            // The SCO bind mount is read-only and IRIS runs under a different UID.
            writeBundle({ dir }, bundle) {
              if (!dir || process.platform === "win32") return;
              chmodSync(dir, 0o755);
              chmodSync(join(dir, "assets"), 0o755);
              for (const file of Object.keys(bundle))
                chmodSync(join(dir, file), 0o644);
            },
          },
        ],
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
            "/api": process.env.BR_API_TARGET || "http://127.0.0.1:52773",
            "/csp": process.env.BR_API_TARGET || "http://127.0.0.1:52773",
          },
        }
      : {}),
  },
}));
