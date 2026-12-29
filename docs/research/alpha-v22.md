# Alpha V2.2 • Catálogo de falhas e auditoria

O piloto reutiliza a árvore, a atomicidade, a validação de citações e o mapeamento da V2.1. A intervenção experimental é a seleção de restrições por etapa. O orquestrador não injeta exemplos anteriores, resultados esperados ou registros de outras chamadas. A auditoria não chama outro modelo e não altera a decisão.

## Execução

Na raiz do repositório, com a API atualizada e a Groq configurada, execute o controle e a variante em diretórios distintos.

~~~powershell
docker compose exec -w /app/apps/api api python -m app.services.alpha_sufficiency benchmarks/alpha/pilot.json --live --version v2.1 --summary --trace-dir /tmp/alpha-control
docker compose exec -w /app/apps/api api python -m app.services.alpha_sufficiency benchmarks/alpha/pilot.json --live --version v2.2 --summary --trace-dir /tmp/alpha-v22
docker compose cp api:/tmp/alpha-v22 ./alpha-v22-results
~~~

Cada caso gera uma pasta por execution_id. Manter os arquivos fora do controle de versão. Eles incluem texto integral da tarefa e das respostas. O serviço de produção não importa o piloto.

## Leitura do registro

1. Conferir modelo, versão da arquitetura, versão do catálogo e catalog_sha256 em execution.json. O digest identifica o conteúdo das regras. Para reproduzir o experimento, registrar também o commit e o arquivo de entrada.
2. Inspecionar applied_ids em cada chamada. O modelo recebe apenas as instruções pertinentes. O registro contém o prompt da etapa, dados de entrada, resposta estruturada e tempo em milissegundos da chamada, incluindo eventuais tentativas internas do adaptador.
3. Comparar o estado de cada folha com os eventos de events.jsonl. A chave da ocorrência é o par execution_id e event_id. O mesmo error_id pode aparecer várias vezes. Contar ocorrências e execuções afetadas separadamente. O arquivo fica vazio quando não há falhas detectadas.
4. Examinar review_queue em separado. Conectivo vazio pode ser implícito. Um mapeamento inconclusivo pode refletir ambiguidade legítima. As duas situações geram pedidos de revisão, sem incrementar error_counts. A resolução indevida na descrição exige leitura humana da etapa structure.
5. Consultar report.md para a sequência detalhada. Uma exceção de provedor interrompe o lote, preserva os casos anteriores e grava o caso parcial como technical_error quando --trace-dir está ativo. Não computar falhas técnicas como abstenções.

## Regras permanentes

Cada código segue ERR-COMPONENTE-NNN. Em app/services/alpha_catalog.py, acrescentar uma regra somente após revisão, manter o significado de IDs publicados, reservar IDs descontinuados e atualizar VERSION a cada revisão. O catálogo é estático. O programa não aprende automaticamente com o lote.

| ID | Escopo | Tratamento |
|---|---|---|
| ERR-EXT-001 | Solução na descrição | Restrição e revisão humana |
| ERR-EXT-002 | Trecho sem correspondência literal | Restrição e rejeição estrutural |
| ERR-LOG-001 | Árvore desconectada | Restrição e registro dos nós sem vínculo |
| ERR-LOG-002 | Possível omissão do conectivo | Restrição e revisão humana |
| ERR-EVD-001 | Citação de focus | Restrição e rebaixamento da evidência |
| ERR-MAP-001 | Possível inversão de suficiência | Restrição e revisão humana |
| ERR-EXT-003 | Descrição vazia ou repetida | Diagnóstico estrutural |
| ERR-LOG-003 / 004 | Conectivo inválido / referência inválida ou repetida | Diagnóstico estrutural |
| ERR-EVD-002 / 003 | Citação inválida / citação obrigatória ausente | Diagnóstico documental |
| ERR-DET-001 / ERR-SYS-001 | IDs divergentes / exceção da chamada | Interrupção técnica |

## Controle de regressão

Reprodução local das quatro respostas históricas únicas da V2.1, sem chamada nova. O gráfico simples não produziu eventos. Java gerou uma ocorrência EVD-001. Java com implementação gerou duas EXT-002 e uma LOG-001. Gráfico com cálculo produziu dois candidatos à revisão, LOG-002 e MAP-001. As decisões anteriores foram preservadas. Esse ensaio verifica instrumentação. Para estimar efeito das instruções, repetir com Groq em tarefas pareadas e inéditas, registrando reincidência, abstenções, cobertura, falsos positivos e negativos e latência.
