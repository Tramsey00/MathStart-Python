import { fileURLToPath } from "node:url";
import { reactRouter } from "@react-router/dev/vite";
import { defineConfig } from "vite";
import { productionBoundaryPlugin } from "./scripts/production-boundary.mjs";
import { shellReferencePlugin } from "./scripts/shell-reference.mjs";
import { developmentContentPlugin, developmentServerOptions } from './scripts/dev-proxy.mjs';

export default defineConfig({
  plugins: [shellReferencePlugin(), productionBoundaryPlugin(), developmentContentPlugin(process.env), reactRouter()],
  // The hero imports Three only after hydration. Discover it before the
  // first request so Vite does not rebuild dependencies and reload the page.
  optimizeDeps: { include: ['three', '@base-ui/react/dialog', '@base-ui/react/select', 'ajv-formats/dist/formats.js'] },
  server: {
    host: "127.0.0.1",
    port: 5171,
    strictPort: true,
    ...developmentServerOptions(process.env),
    fs: {
      allow: [fileURLToPath(new URL("..", import.meta.url))],
      deny: ['.env', '.env.*', '*.{crt,pem}', '**/.git/**', '**/var/**', '**/specs/exercises/**'],
    },
  },
});
