import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
export default defineConfig({
  plugins:[react()], base:"/static/fresh-chat-ui/",
  build:{outDir:"../static/fresh-chat-ui",emptyOutDir:true,cssCodeSplit:false,
    rollupOptions:{input:"src/main.tsx",output:{entryFileNames:"entry.js",chunkFileNames:"chunks/[name]-[hash].js",assetFileNames:(asset)=>asset.name?.endsWith(".css")?"style.css":"assets/[name]-[hash][extname]"}},
  },
});
