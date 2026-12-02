import { resolve } from "node:path";
import { defineConfig } from "vite";

// Builds the lesson-side SDK as a single classic script plus one stylesheet:
//   dist/learning-sdk.js  and  dist/lesson.css  (served by the runtime at /sdk/...).
export default defineConfig({
  root: import.meta.dirname,
  build: {
    outDir: resolve(import.meta.dirname, "dist"),
    emptyOutDir: true,
    lib: {
      entry: resolve(import.meta.dirname, "src/lesson.ts"),
      name: "LearningSDK",
      formats: ["iife"],
      fileName: () => "learning-sdk.js",
      cssFileName: "lesson",
    },
    target: "es2020",
    minify: false,
  },
});
