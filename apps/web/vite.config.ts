import { defineConfig } from 'vite';

const target = process.env.VITE_API_TARGET ?? 'http://localhost:8000';
const apiPaths = ['/admin/', '/analytics/', '/guided/', '/api/', '/chat', '/chats', '/preindex', '/sigaa/', '/subjects'];

const usePolling = process.env.VITE_DEV_POLLING === '1';
const pollingInterval = Number(process.env.VITE_DEV_POLLING_INTERVAL ?? 1000);

export default defineConfig({
  server: {
    host: '::',
    port: 8080,
    allowedHosts: ['.ngrok-free.app'],
    watch: {
      usePolling,
      interval: usePolling && Number.isFinite(pollingInterval) ? pollingInterval : undefined,
    },
    proxy: Object.fromEntries(apiPaths.map(path => [path, {
      target,
      bypass(request) {
        if (path === '/chat' && request.method === 'GET' &&
            request.url?.startsWith('/chat/') && request.headers.accept?.includes('text/html')) {
          return '/index.html';
        }
      },
    }])),
  },
});
