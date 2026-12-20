# Piloto do backend

O arquivo compose.backend.yml inicia a API em 127.0.0.1:8100 e mantém o ChromaDB na rede interna. Use Docker Compose v2 em um host persistente. O piloto usa volumes próprios e não importa automaticamente os cursos e os usuários da instalação de desenvolvimento.

Defina SECRET_KEY e ADMIN_PASSWORD com valores aleatórios independentes e estáveis no gerenciador de segredos do host. Para inferência, defina GROQ_API_KEY no servidor. Não versione esses valores. Use ADMIN_UPLOADERS para indicar usuários autorizados quando necessário.

```sh
docker compose -f compose.backend.yml up -d --build --wait --wait-timeout 180
curl --fail http://127.0.0.1:8100/health
curl --fail http://127.0.0.1:8100/readyz
docker compose -f compose.backend.yml stop
```

/health verifica o processo. /readyz verifica a leitura da tabela de estudantes e o heartbeat do ChromaDB remoto. Esses endpoints não validam embeddings, Groq ou SIGAA. Faça backup dos volumes records e vectors antes de migrar dados. Não use down -v no piloto.

O workflow backend-integration recria os containers com os mesmos volumes temporários e confere SQLite e busca vetorial com vetores sintéticos. Ao final, descarta apenas o projeto de CI. Não requer credenciais reais. Não serve tráfego público.

Para disponibilizar a aplicação, ainda é preciso configurar HTTPS, autenticação e restrições de acesso no host escolhido, revisar as rotas e origens do SIGAA e testar a integração antes de remover o modo de prévia na Vercel. Nunca encaminhe a porta do ChromaDB à internet.
