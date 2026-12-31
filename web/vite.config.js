import { readFileSync } from "node:fs";
import { defineConfig } from "vite";
export default defineConfig({
  plugins: [
    {
      name: "asset-licenses",
      generateBundle() {
        const licenses = ["lucide", "@fontsource-variable/inter"].map(
          (name) =>
            name +
            "\n\n" +
            readFileSync("node_modules/" + name + "/LICENSE", "utf8"),
        );
        this.emitFile({
          type: "asset",
          fileName: "licenses.txt",
          source: licenses.join("\n\n"),
        });
      },
    },
  ],
  server: {
    proxy: {
      "/api": "http://127.0.0.1:8080",
      "/stream": "http://127.0.0.1:8080",
    },
  },
});
