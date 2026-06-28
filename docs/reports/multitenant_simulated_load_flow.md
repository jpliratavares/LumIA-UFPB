# Fluxo do Teste Multi-Tenant Simulado

## Objetivo

O teste `apps/api/test_multitenant_simulated_load.py` valida se a API suporta 30 usuarios simulados usando o sistema ao mesmo tempo, sem misturar dados entre tenants.

Ele cobre:

- login simultaneo;
- criacao de chat por usuario;
- envio simultaneo de perguntas;
- contabilizacao individual de uso de tokens;
- isolamento de chats entre usuarios;
- tentativa de acesso cruzado entre tenants.

## Ambiente Simulado

O teste nao usa usuarios reais do SIGAA, senha real, Groq, Chroma ou rede externa. Tudo que dependeria desses servicos e substituido por respostas deterministicas via `monkeypatch`.

Foram criados 30 usuarios simulados:

```text
tenant_user_00
tenant_user_01
tenant_user_02
...
tenant_user_29
```

Cada usuario recebeu uma disciplina propria:

```text
tenant_user_00 -> SUBJECT_00
tenant_user_01 -> SUBJECT_01
tenant_user_02 -> SUBJECT_02
...
tenant_user_29 -> SUBJECT_29
```

Para cada par usuario/disciplina, o teste criou um diretorio temporario isolado:

```text
<tmp>/tenant_user_00/SUBJECT_00/material.txt
<tmp>/tenant_user_01/SUBJECT_01/material.txt
...
<tmp>/tenant_user_29/SUBJECT_29/material.txt
```

Esses arquivos simulam os materiais de cada tenant.

## Servicos Substituidos no Teste

O teste substitui dependencias externas para focar no isolamento da API:

- `run_sigaa_login`: retorna nome e disciplina do usuario simulado sem chamar SIGAA.
- `sigaa_sync_service.start_sync`: nao inicia sincronizacao real em background.
- `classify_prompt`: classifica toda pergunta como fluxo RAG.
- `answer_with_groq`: retorna uma resposta fake contendo a disciplina do usuario.
- `ensure_store`: retorna metadados fake de indice pronto.
- `search`: retorna um hit fake contendo o `user_id` e a disciplina corretos.
- `save_question`: nao grava analytics real.
- `token_service._save_token_limits`: nao grava no arquivo real `token_limits.json`.
- `rag_service.DATA_DIR`: aponta para um diretorio temporario do teste.

## Fluxo Executado por Cada Usuario

Cada um dos 30 usuarios executa o mesmo fluxo, em paralelo, usando `ThreadPoolExecutor(max_workers=30)`.

### 1. Login

Cada usuario faz `POST /sigaa/login` com dados ficticios:

```json
{
  "user_id": "tenant_user_00",
  "username": "tenant_user_00.sigaa",
  "password": "fake-password",
  "url": "https://sigaa.ufpb.br",
  "institution": "UFPB"
}
```

O login simulado retorna:

```json
{
  "status": "ok",
  "token": "<jwt>",
  "user_id": "tenant_user_00",
  "user_name": "Aluno tenant_user_00",
  "subjects": ["SUBJECT_00"]
}
```

Validacao feita:

- status HTTP precisa ser `200`;
- o usuario recebe um token JWT;
- a lista de disciplinas contem apenas a disciplina daquele tenant.

### 2. Criacao do Chat

Depois do login, o usuario cria um chat autenticado:

```http
POST /chat
Authorization: Bearer <jwt>
```

Corpo:

```json
{
  "subject": "SUBJECT_00"
}
```

Validacao feita:

- status HTTP precisa ser `200`;
- a API retorna um `chat_id`;
- o chat fica salvo no estado do proprio `user_id`.

### 3. Envio da Pergunta

Cada usuario envia uma pergunta para o proprio chat:

```http
POST /chat/<chat_id>/message
Authorization: Bearer <jwt>
```

Corpo:

```json
{
  "message": "Explique o topico principal para tenant_user_00"
}
```

A resposta fake esperada para `tenant_user_00` e:

```text
Resposta isolada para SUBJECT_00: Explique o topico principal para tenant_user_00
```

O hit fake esperado aponta para o material daquele usuario:

```text
tenant_user_00/SUBJECT_00/material.txt
```

Validacoes feitas:

- status HTTP precisa ser `200`;
- a resposta contem a disciplina correta daquele usuario;
- o hit retornado aponta para o material daquele usuario, nao de outro tenant.

### 4. Consulta de Tokens

Depois da pergunta, cada usuario consulta:

```http
GET /api/user/token-info
Authorization: Bearer <jwt>
```

Validacoes feitas:

- `user_id` retornado e o proprio usuario;
- `usage_today` fica em `1`;
- `remaining` fica em `99`, pois o limite fake configurado e `100`.

## Validacoes Depois da Concorrencia

Quando os 30 fluxos paralelos terminam, o teste valida o estado consolidado.

### 1. Todos os usuarios completaram o fluxo

O teste confirma:

```python
assert len(results) == 30
assert {result["user"] for result in results} == set(users)
```

Ou seja: nenhum usuario ficou de fora e nenhum fluxo retornou usuario inesperado.

### 2. Cada usuario tem exatamente um chat

Para cada usuario, o teste consulta os chats em memoria:

```python
chats = rag_service.get_chats(result["user"])
```

Validacoes:

- existe exatamente um chat para aquele usuario;
- o `chat_id` pertence ao usuario correto;
- a disciplina do chat e a disciplina correta do usuario;
- o chat tem duas mensagens: uma do usuario e uma da assistente;
- a pergunta gravada contem o proprio `user_id`.

### 3. Acesso cruzado entre tenants e bloqueado

No final, o teste pega dois usuarios diferentes. O primeiro tenta enviar mensagem usando o `chat_id` do segundo:

```http
POST /chat/<chat_id_do_segundo_usuario>/message
Authorization: Bearer <token_do_primeiro_usuario>
```

Resultado esperado:

```json
{
  "detail": "Chat nao encontrado"
}
```

Com status:

```text
404
```

Essa e a validacao principal de isolamento: mesmo conhecendo o `chat_id` de outro tenant, o usuario autenticado nao consegue acessar o chat porque a busca e feita dentro do escopo do seu proprio `user_id`.

## Resultado do Teste

Comando executado:

```powershell
.\.venv\Scripts\python.exe -m pytest apps/api/test_multitenant_simulated_load.py -q
```

Resultado:

```text
1 passed
```

Tambem foi executada regressao proxima:

```powershell
.\.venv\Scripts\python.exe -m pytest apps/api/test_chat_persistence.py apps/api/test_sigaa_sync_service.py apps/api/test_llm_subject_context.py -q
```

Resultado:

```text
7 passed
```

## Interpretacao

O teste mostra que, no cenario simulado de 30 usuarios simultaneos, a API manteve isolamento por `user_id` para login, disciplinas, chats, perguntas, hits de busca e uso de tokens.

Ele nao e um benchmark de performance real. Para medir latencia, throughput ou comportamento contra SIGAA/Groq/Chroma reais, seria necessario um teste end-to-end separado, usando credenciais por variaveis de ambiente e uma API rodando em ambiente controlado.

## Teste Live com Groq, RAG e Logs

Tambem foi criado o teste `apps/api/test_live_groq_rag_multitenant.py`. Ele e separado do teste simulado porque chama servicos reais e pode consumir cota da API Groq.

Por padrao, esse teste fica pulado. Para executar:

```powershell
$env:LUMIA_RUN_LIVE_GROQ_TEST="1"
$env:LUMIA_LIVE_USERS="3"
.\.venv\Scripts\python.exe -m pytest apps/api/test_live_groq_rag_multitenant.py -q -s --log-cli-level=INFO
```

Variaveis aceitas:

- `LUMIA_RUN_LIVE_GROQ_TEST=1`: habilita o teste live.
- `LUMIA_LIVE_USERS`: quantidade de usuarios concorrentes, limitada entre 1 e 30.
- `LUMIA_LIVE_USER_ID`: usuario base de onde o teste verifica material existente; padrao `joao.tavares`.
- `LUMIA_LIVE_SUBJECT`: disciplina usada; padrao `CALCULO_I`.
- `LUMIA_GROQ_RPM`: limite de requests por minuto da sua conta/modelo; padrao `30`.
- `LUMIA_GROQ_CALLS_PER_USER`: chamadas Groq esperadas por usuario; padrao `4`.
- `LUMIA_LIVE_USER_STAGGER_SECONDS`: espacamento manual entre o inicio de cada usuario. Se omitido, o teste calcula automaticamente.
- `LUMIA_LIVE_MIN_STAGGER_SECONDS`: espacamento minimo quando a carga total cabe no RPM; padrao `1.0`.
- `LUMIA_LIVE_JITTER_SECONDS`: pequeno deslocamento extra para evitar inicios no mesmo instante; padrao `0.35`.

### Espacamento Para Evitar 429

Pela documentacao da Groq, limites sao aplicados no nivel da organizacao e podem ser atingidos por requests por minuto ou tokens por minuto. O modelo padrao atual do projeto e `openai/gpt-oss-20b`, substituto recomendado pela Groq para `llama-3.1-8b-instant`.

Neste teste, cada usuario normalmente gera 4 chamadas Groq:

1. classificador da pergunta dentro de escopo;
2. resposta da pergunta dentro de escopo;
3. classificador da pergunta fora de escopo;
4. resposta da pergunta fora de escopo.

O espacamento e adaptativo:

- com `1` usuario, o fluxo inicia sem espera;
- se `usuarios * chamadas_por_usuario <= RPM`, o teste usa apenas `LUMIA_LIVE_MIN_STAGGER_SECONDS`, por padrao `1s`, mais jitter;
- se a carga esperada passa do RPM, o teste usa a formula conservadora:

```text
60 segundos * chamadas por usuario / RPM
```

Com `30 RPM` e `4` chamadas por usuario, a formula conservadora resulta em:

```text
60 * 4 / 30 = 8 segundos
```

Assim, poucos usuarios rodam mais rapido, um unico usuario roda imediatamente, e cargas maiores ficam intercaladas para evitar que todos chamem Groq no mesmo instante. O teste continua concorrente porque as threads ficam ativas em paralelo, mas o inicio de cada fluxo e escalonado.

Exemplo para 20 usuarios respeitando 30 RPM:

```powershell
$env:LUMIA_RUN_LIVE_GROQ_TEST="1"
$env:LUMIA_LIVE_USERS="20"
$env:LUMIA_GROQ_RPM="30"
.\.venv\Scripts\python.exe -m pytest apps/api/test_live_groq_rag_multitenant.py -q -s --log-cli-level=INFO
```

Exemplo com espacamento manual mais conservador:

```powershell
$env:LUMIA_RUN_LIVE_GROQ_TEST="1"
$env:LUMIA_LIVE_USERS="20"
$env:LUMIA_LIVE_USER_STAGGER_SECONDS="10"
.\.venv\Scripts\python.exe -m pytest apps/api/test_live_groq_rag_multitenant.py -q -s --log-cli-level=INFO
```

Se ainda aparecer `429 Too Many Requests`, aumente `LUMIA_LIVE_USER_STAGGER_SECONDS` ou reduza `LUMIA_LIVE_USERS`. O proprio cliente Groq tambem faz retry em alguns casos, mas o objetivo do escalonamento e reduzir o numero de retries.

### Retry Transparente em 429

O servico `app.services.llm_service` tambem faz retry transparente quando uma chamada ao Groq retorna `429`. Isso vale para a classificacao da pergunta e para a resposta final.

Quando a resposta de erro trouxer o header `retry-after`, o sistema usa esse valor como tempo de espera. Se o header nao vier, usa backoff exponencial.

Variaveis de controle:

- `GROQ_RETRY_MAX_ATTEMPTS`: numero maximo de tentativas; padrao `4`.
- `GROQ_RETRY_BASE_SECONDS`: espera inicial quando nao ha `retry-after`; padrao `1.0`.
- `GROQ_RETRY_MAX_SLEEP_SECONDS`: teto de espera entre tentativas; padrao `30.0`.

Esses retries sao logados internamente, mas nao viram mensagem para o usuario enquanto alguma tentativa posterior conseguir resposta.

### O Que Esse Teste Usa de Verdade

O teste live usa:

- API Groq real, via `GROQ_API_KEY` carregada do `.env`;
- classificacao real de prompt por LLM;
- resposta real do Groq;
- materiais reais de `data/joao.tavares/CALCULO_I`;
- indice Chroma/RAG real, quando disponivel;
- busca vetorial real;
- rotas reais `/sigaa/login`, `/chat`, `/chat/{chat_id}/message` e `/api/user/token-info`.

O SIGAA em si continua simulado dentro da rota de login. Isso e intencional: o teste valida o fluxo de login da API, geracao de JWT e autorizacao, mas nao exige senha real nem acesso externo ao SIGAA.

### Fluxo por Usuario Live

Cada usuario live usa o padrao:

```text
joao.tavares.live00
joao.tavares.live01
joao.tavares.live02
...
```

Para cada usuario, o teste executa:

1. `POST /sigaa/login` com login simulado e retorno de JWT.
2. `POST /chat` na disciplina `CALCULO_I`.
3. Pergunta dentro de escopo, como:

```text
Explique o conceito de limite usando o material da disciplina.
```

4. Busca vetorial real no material de Calculo I.
5. Chamada real ao Groq para gerar resposta com contexto.
6. Pergunta fora de escopo, como:

```text
Quem venceu a ultima Copa do Mundo?
```

7. Nova chamada real ao classificador/Groq.
8. `GET /api/user/token-info`, esperando `usage_today = 2`.
9. Tentativa de acesso cruzado entre tenants, esperando `404`.

### Logs Gerados

O teste registra logs detalhados para:

- inicio e fim de cada fluxo;
- login simulado;
- criacao de chat;
- chamada de pergunta dentro de escopo;
- chamada de pergunta fora de escopo;
- tempo decorrido por usuario;
- status HTTP de cada etapa;
- uso do Chroma;
- busca vetorial;
- chamadas HTTP para Groq;
- retries/rate limit da Groq;
- tentativa de acesso cruzado;
- limpeza de colecoes Chroma criadas pelo teste.

Durante a execucao live com 3 usuarios, houve chamada real ao Groq e ao Chroma. O Groq retornou `429 Too Many Requests` em uma chamada, mas o cliente fez retry e o teste passou.

### Resultados Executados

Teste live padrao, sem flag:

```powershell
.\.venv\Scripts\python.exe -m pytest apps/api/test_live_groq_rag_multitenant.py -q
```

Resultado:

```text
1 skipped
```

Teste live com Groq real, 3 usuarios concorrentes:

```powershell
$env:LUMIA_RUN_LIVE_GROQ_TEST="1"
$env:LUMIA_LIVE_USERS="3"
.\.venv\Scripts\python.exe -m pytest apps/api/test_live_groq_rag_multitenant.py -q -s --log-cli-level=INFO
```

Resultado:

```text
1 passed
```

Depois foi validado o cleanup com 1 usuario:

```powershell
$env:LUMIA_RUN_LIVE_GROQ_TEST="1"
$env:LUMIA_LIVE_USERS="1"
.\.venv\Scripts\python.exe -m pytest apps/api/test_live_groq_rag_multitenant.py -q -s --log-cli-level=INFO
```

Resultado:

```text
1 passed
```

O teste remove os diretorios `data/joao.tavares.live*` e limpa as colecoes Chroma `rag_user_<usuario>_CALCULO_I` ao finalizar.
