import { defineConfig } from "vite"
import tailwindcss from "@tailwindcss/vite"
import { svelte } from "@sveltejs/vite-plugin-svelte"

// One file with everything in it: app.py serves it as it is, and the page's security policy stays "nothing from outside"
const oneFile = () => ({
  name: "one-file",
  enforce: "post",
  generateBundle(_, out) {
    const page = Object.values(out).find((f) => f.fileName.endsWith(".html"))
    for (const f of Object.values(out)) {
      if (f.type === "chunk")
        page.source = page.source.replace(
          /<script type="module"[^>]*><\/script>/,
          () => `<script type="module">${f.code.replaceAll("</script", "<\\/script")}</script>`,
        )
      else if (f.fileName.endsWith(".css"))
        page.source = page.source.replace(/<link rel="stylesheet"[^>]*>/, () => `<style>${f.source}</style>`)
      else continue
      delete out[f.fileName]
    }
  },
})

export default defineConfig({
  plugins: [tailwindcss(), svelte(), oneFile()],
  build: {
    outDir: "../src/amoire/web",
    emptyOutDir: false,
    modulePreload: false,
    assetsInlineLimit: 1e6,
    rollupOptions: { input: "index.html" },
  },
  server: { proxy: { "/api": { target: "http://127.0.0.1:4747", changeOrigin: true } } },
})
