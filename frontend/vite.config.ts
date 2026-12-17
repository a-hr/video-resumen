import { fileURLToPath } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  server: {
    host: "127.0.0.1",
    port: 5173,
    // La pone `resumen serve --dev` si la API no está en el puerto de siempre
    proxy: { "/api": process.env.RESUMEN_API ?? "http://127.0.0.1:8000" },
  },
});
