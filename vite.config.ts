import { defineConfig } from "vite";
import { fileURLToPath, URL } from "node:url";
export default defineConfig({ resolve: { alias: { "@": fileURLToPath(new URL(".", import.meta.url)) } }, publicDir: false, build: { outDir: "frontend/static/hero", emptyOutDir: true, manifest: true, rollupOptions: { input: "frontend/hero/main.tsx", output: { entryFileNames: "hero.js", assetFileNames: "hero.[ext]" } } } });
