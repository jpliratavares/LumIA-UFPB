# LumIA Web

A interface Nuclo atende discentes, docentes e operadores da LumIA. O login SIGAA inicia uma sessão JWT usada nas chamadas ao FastAPI. As rotas administrativas validam as permissões no servidor.

Na raiz do repositório, com Node.js 22.13 ou superior e a API em execução:

```sh
npm ci
npm run web:dev
npm run web:build
npm test -w apps/web
```

Abra http://localhost:8080. Em desenvolvimento, o Vite encaminha as rotas da API para http://localhost:8000. Use a variável de ambiente `VITE_API_TARGET` para apontar o proxy para outro endereço. O FastAPI também serve a interface compilada a partir de `apps/web/dist`.
