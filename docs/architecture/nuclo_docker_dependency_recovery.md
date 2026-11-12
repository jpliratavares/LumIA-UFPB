# Recuperação de dependências Nuclo no Docker Compose

## Sintoma

```text
[plugin:vite:import-analysis] Failed to resolve import "nuclo" from "src/nuclo/main.ts"
```

## Causa provável

O `docker-compose.yml` monta `./apps/web:/apps/web` e `/apps/web/node_modules`. O segundo volume persiste pacotes instalados anteriormente e pode conter dependências da antiga interface React, mesmo quando `apps/web/package.json` e a imagem Docker já contêm o Nuclo. Assim, o bind mount torna visível o código atualizado, mas o volume pode preservar um `node_modules` desatualizado.

## Correção

O serviço `web` executa `npm ci --workspaces=false` **antes de iniciar o Vite**, utilizando o `apps/web/package-lock.json` atual, em vez de presumir que o volume já está atualizado. Essa instalação é intencionalmente executada a cada inicialização do container em desenvolvimento para manter o volume coerente com o checkout atual.

## Procedimento

```bash
git pull origin main
docker compose up -d --build web
docker compose logs -f web
```

Se o pacote continuar indisponível, execute `docker compose exec web npm ls nuclo` e confira o log do `npm ci`. Também é possível recriar apenas o container web; **não execute `docker compose down -v` indiscriminadamente**, pois isso poderia remover o volume persistente do ChromaDB.

## Limites

A mudança corrige o mecanismo de sincronização do container local/desenvolvimento. Ela não faz deploy no servidor do usuário, não demonstra que um ambiente remoto já recebeu o novo checkout e não verifica credenciais de acesso ao registro NPM. O workflow CI do frontend testou separadamente build/typecheck e testes do cliente Nuclo no PR anterior.
