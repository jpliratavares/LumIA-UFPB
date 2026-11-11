import { defineConfig } from 'vite';

const target = process.env.VITE_API_TARGET ?? 'http://localhost:8000';
const apiPaths = ['/admin/', '/analytics/', '/api/', '/chat', '/chats', '/preindex', '/sigaa/', '/subjects'];

export default defineConfig({
  server: {
    host: '::',
    port: 8080,
    allowedHosts: ['.ngrok-free.app'],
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
