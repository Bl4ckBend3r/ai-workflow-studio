import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';

const apiPort = process.env.STUDIO_API_PORT ?? '8000';
if (!/^[0-9]{1,5}$/.test(apiPort) || Number(apiPort) < 1 || Number(apiPort) > 65535) {
  throw new Error('STUDIO_API_PORT musi być liczbą z zakresu 1–65535');
}

export default defineConfig({
  plugins: [react()],
  server: {
    fs: {allow: ['.', '../backend/ports.json', '../backend/editorial.json']},
    host: '127.0.0.1',
    strictPort: true,
    port: 5173,
    proxy: {'/api': {target: `http://127.0.0.1:${Number(apiPort)}`, changeOrigin: false}},
  },
});
