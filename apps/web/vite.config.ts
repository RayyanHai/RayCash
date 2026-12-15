import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import path from 'path';
import {defineConfig} from 'vite';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, '.'),
    },
  },
  server: {
    // Port 3000 matches the backend CORS allowlist (app.main:CORSMiddleware).
    port: 3000,
    strictPort: true,
  },
  preview: {
    // Keep `vite preview` on 3000 too so it stays within the CORS allowlist.
    port: 3000,
    strictPort: true,
  },
});
