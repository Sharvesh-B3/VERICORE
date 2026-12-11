import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// fs.allow ['..'] lets src/samples.js glob ../docs/sample_response.json (repo root).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    fs: { allow: ['..'] },
    proxy: { '/api': 'http://localhost:8000' },
  },
});
