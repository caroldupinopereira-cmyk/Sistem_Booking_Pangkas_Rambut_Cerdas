import { defineConfig } from "vite";
import { fileURLToPath, URL } from "node:url";

export default defineConfig({
  resolve: { alias: { "@": fileURLToPath(new URL(".", import.meta.url)) } },
  publicDir: false,
  build: {
    outDir: "frontend/static/hero",
    emptyOutDir: true,
    manifest: true,
    rollupOptions: {
      input: { hero: "frontend/hero/main.tsx", loader: "frontend/loading/main.tsx" },
      // The loader is dynamically imported by the Flask page rather than HTML.
      preserveEntrySignatures: "exports-only",
      output: { entryFileNames: "[name].js", assetFileNames: "[name][extname]" },
    },
  },
});
