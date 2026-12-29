# Alpha • Bateria sintética controlada 01

Hipótese de trabalho — acrescentar uma operação fora da rubrica deve alterar o desfecho de general para unmapped_requirement, mantendo a interpretação da obrigação inicial. Cada um dos 12 pares compartilha o material e a primeira obrigação. Os 24 casos têm ordem fixa embaralhada e IDs opacos.

Cada caso é uma única fonte textual q. Os dois cadastros ou fichas em tarefas de integração são origens conceituais distintas dentro dessa fonte. Não há ingestão de arquivo, vetorização, busca ou validação da identidade documental. data_type descreve a representação textual, sem conversão nativa de tipos. Os quatro exemplos históricos ficam fora desta bateria.

## Protocolo

1. Revisar reference.json antes da coleta. Os rótulos são propostas, sem adjudicação docente. Considerar explicitamente se unir fichas é integração e se ordenar ou identificar um máximo deve ficar fora da rubrica. Dois avaliadores podem anotar os enunciados sem ver o gabarito. Registrar as divergências e congelar a referência antes de medir.
2. Manter modelo e versão fixos. A CLI legada requer expected_sufficient em pilot.json para métricas locais. Apenas task entra na fonte enviada ao modelo. A anotação de pares, tipos, operações e lacunas fica em reference.json.
3. Na raiz do repositório, executar com a API atualizada. Usar um diretório novo por coleta. Na V2.2, a execução segue em sequência e consome cota de inferência.

~~~powershell
docker compose exec -w /app/apps/api api python -m app.services.alpha_sufficiency benchmarks/alpha/controlled/pilot.json --live --version v2.2 --summary --trace-dir /tmp/controlled-01
docker compose exec -w /app/apps/api api python benchmarks/alpha/controlled/score.py /tmp/controlled-01
docker compose cp api:/tmp/controlled-01 ./controlled-01
~~~

4. Para avaliar a V2.1, trocar versão e diretório. Para avaliar um arquivo exportado, executar score.py com o caminho do ZIP em Python 3.10 ou posterior. Uma coleta completa por ZIP. Não misturar execuções. As verificações de metadados não garantem que os casos vieram da mesma rodada. Arquivar comando, commit, modelo e pasta por rodada.
5. Examinar expected_by_observed com linhas esperadas e colunas observadas. exact requer o desfecho esperado. complete_pairs exige os dois acertos do par. insufficient sempre conta como abstenção. Falhas técnicas e lotes incompletos impedem o cálculo. A pontuação de saída não certifica a justificativa. Auditar nos traces escopo da citação, vínculo entre folhas, operação ausente e coerência das combinações com as justificativas.
6. Para medir estabilidade, repetir cada lote em diretório distinto. Repetições do mesmo item não são tarefas independentes. Disciplinas, tipos e operações variam juntos entre pares. Não atribuir causalidade a diferenças entre disciplinas. Reservar casos inéditos antes de adaptar o catálogo. Alternativas OR, negação, ambiguidade deliberada e documentos externos exigem baterias próprias.
