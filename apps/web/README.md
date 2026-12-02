# LumIA Web (Nuclo)

Frontend da LumIA servido pelo Vite. A UI ativa fica em `src/nuclo/` (Nuclo + TypeScript), com entry em `index.html` → `src/nuclo/main.ts`.

```sh
npm ci
npm run dev
```

Build:

```sh
npm run build
```

Variável opcional: `VITE_API_TARGET` (proxy da API no dev, padrão `http://localhost:8000`).