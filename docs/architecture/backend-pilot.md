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

## Piloto no Google Compute Engine

A aplicação precisa de um host Linux persistente. O piloto foi desenhado para Ubuntu 24.04 LTS amd64 com 2 vCPUs e 8 GB como ponto de partida. Não há medição de capacidade para turmas. A e2-standard-2 é faturável, inclusive quando o custo é abatido de créditos. Verifique o saldo de avaliação, a estimativa da região, o preço do IPv4, o disco, a saída de rede e o prazo antes de criar recursos. Alertas de orçamento não são um teto. Não use dados reais antes de revisar os controles de acesso e tratamento de dados da instituição.

1. Em um projeto dedicado com faturamento verificado, habilite Compute Engine. Escolha rede e região aprovadas para o piloto. Use uma VM sem conta de serviço anexada. Reserve espaço para imagens Docker, cache e banco. O exemplo abaixo cria recursos faturáveis se executado. Não roda no CI.
2. Configure DNS A de api.lumia.jplt.dev para o IPv4 da VM. Use IP estável ou atualize DNS após troca de IP. Permita portas públicas 80 e 443 apenas para a VM do gateway. Restrinja SSH ao canal autorizado de administração e deploy. O runner precisa de conectividade SSH com o host. Caso só aceite IP fixo, use um runner de deploy em rede privada ou um canal dedicado. Não abra o ChromaDB ou a porta 8100.
3. Execute bash infra/bootstrap.sh como usuário de implantação no host. Habilite acesso Docker apenas para uma identidade de implantação confiável, pois Docker confere controle do host. Configure chave SSH exclusiva, desabilite encaminhamentos para ela e valide a chave pública do host pelo console. Preserve ~/lumia/runtime.env com permissão 600 fora do checkout. Configure GROQ_API_KEY nesse arquivo, sem copiar segredos para Vite, Git ou logs.
4. No GitHub, crie o ambiente production restrito à main. Defina LUMIA_DEPLOY_HOST e LUMIA_DEPLOY_USER como variáveis e LUMIA_SSH_KEY e LUMIA_KNOWN_HOSTS como segredos desse ambiente. O último deve conter a entrada OpenSSH verificada do host que será acessado. Habilite a variável de repositório LUMIA_DEPLOY_ENABLED=true somente quando a rede, o DNS e as credenciais estiverem prontos.
5. Depois do merge, selecione o workflow Backend and ChromaDB integration na main e execute manualmente se necessário. O deploy exige web e integration aprovados. Nunca roda em PR. O benchmark DOK e o deploy do frontend na Vercel são independentes. O host compila o commit testado e verifica /readyz local e público. Se falhar, tenta reconstruir a release anterior. Esse procedimento não desfaz migrações de banco. Faça backup antes de atualizar. Monitore espaço em disco e conserve a release atual e a anterior.
6. Em modo closed o Caddy publica somente /readyz. Verifique HTTPS, autenticação, limites de requisições no perímetro e políticas de dados com um piloto controlado. Confirme download dos embeddings, consulta ao corpus sintético e uma resposta real da Groq. Após autorização para acesso externo, altere LUMIA_API_MODE para live no host e execute o workflow novamente. O gateway permite rotas específicas, sem administração, desenvolvimento ou upload. Confirme CORS e login de teste autorizado.
7. Na Vercel, defina VITE_LUMIA_LIVE=1 apenas em produção e refaça o deploy. A raiz continua institucional e /app abre a autenticação apenas em https://lumia.jplt.dev. A ausência da variável mantém a prévia. Para suspender o acesso feche o gateway primeiro, reinicie o serviço com a configuração atualizada e desative a variável na Vercel.
8. No UptimeRobot, crie um monitor HTTPS para https://api.lumia.jplt.dev/readyz a cada 5 minutos e selecione o contato de alerta. Teste a notificação em janela controlada. O monitor não testa inferência ou disponibilidade do SIGAA.

Exemplo de provisionamento manual em uma rede já configurada, após revisar o custo e escolher projeto e zona. Não associa permissões de administração do Google Cloud à API.

```sh
gcloud compute instances create lumia-pilot \
  --project="${PROJECT_ID:?}" --zone="${ZONE:?}" --subnet="${SUBNET:?}" \
  --machine-type=e2-standard-2 --image-project=ubuntu-os-cloud \
  --image-family=ubuntu-2404-lts-amd64 --boot-disk-size=50GB \
  --boot-disk-type=pd-standard --no-service-account --no-scopes --tags=lumia-pilot
```

Referências oficiais
- https://cloud.google.com/free/docs/free-cloud-features
- https://cloud.google.com/sdk/gcloud/reference/compute/instances/create
- https://cloud.google.com/vpc/network-pricing
- https://uptimerobot.com/pricing/
