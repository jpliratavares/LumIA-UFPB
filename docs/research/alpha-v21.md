# Alpha V2.1 — Arquitetura e rastreabilidade
LumIA • 29 de dezembro de 2026 • Piloto experimental
## Por que interpretar o conectivo
Em “Compare A e B”, o estudante precisa produzir uma comparação. Descrever A e descrever B separadamente pode deixar a relação sem resposta. Já em “Calcule a média e justifique o procedimento”, é possível entregar a média sem justificativa. O mesmo “e” liga objetos no primeiro exemplo e obrigações no segundo.
O inverso também ocorre. “Construa um gráfico. Calcule também a média.” exige dois produtos mesmo sem a palavra “e”. O escopo depende do significado da tarefa. Uma regra que divida o texto por conectivos falha nesses dois sentidos.
Por isso o piloto usa um modelo probabilístico para propor o escopo, os trechos de origem e a estrutura. É uma escolha de arquitetura que permite interpretar linguagem livre. Os exemplos refutam a divisão puramente lexical, mas não provam que apenas um modelo probabilístico possa resolver o problema. A comparação empírica ainda está aberta.
## Percurso de uma execução
01 · Entrada. O orquestrador cria um identificador por caso e preserva a fonte original. A V2.1 aceita uma tarefa, três critérios e nenhuma regra de pontuação. A intenção presumida do professor e o desempenho do estudante ficam fora da entrada.
02 · Estrutura. Uma chamada sem acesso à rubrica propõe folhas, trechos literais e grupos em pós-ordem. As folhas recebem IDs de 1 a n. Os grupos seguintes referenciam somente nós anteriores. Cada grupo registra o conectivo literal, ou uma cadeia vazia para relação implícita, o operador e uma justificativa curta.
03 · Validação. O programa verifica trechos e suas posições, descrições duplicadas, presença do conectivo, referências, ausência de ciclos e uso de cada nó uma vez, exceto a raiz. Os intervalos começam em zero e excluem o limite final. A presença literal não comprova escopo nem exaustividade.
04 · Atomicidade. Cada chamada recebe somente a fonte e a folha. Procura um contraexemplo de cumprimento parcial. Uma exigência composta ou incerta permanece inconclusiva. O piloto não tenta dividi-la recursivamente. Essa decisão evita que um mapeamento parcial aprove uma folha já contestada.
05 · Critérios. Para cada folha admitida, o modelo avalia justificar, representar graficamente e integrar fontes no contexto daquela alternativa. A verificação textual reduz citações inválidas a evidência insuficiente. Esta avaliação por folha difere da avaliação global da V2.0 e deve ser controlada na comparação.
06 · Mapeamento M. Outra chamada recebe a descrição, o trecho, os critérios e seus sete subconjuntos não vazios, sem o julgamento anterior. O programa exige uma resposta por combinação. Elimina conjuntos aceitos que contenham outro aceito menor e verifica se cada membro possui suporte. Minimalidade por inclusão não determina um nível DOK.
07 · Resolução. AND exige cobertura de todos os filhos. OR inclusivo admite um caminho coberto. No AND uma lacuna confirmada basta para impedir cobertura integral. No OR todas as alternativas precisam falhar para confirmar a lacuna. Nos demais casos sem decisão, preserva-se a incerteza.
08 · Confirmação. Quando a raiz aponta lacuna, o piloto consulta individualmente as folhas sem mapeamento e reavalia a árvore. general indica cobertura por um caminho, unmapped_requirement indica lacuna confirmada e insufficient preserva a abstenção. A saída descreve a cobertura dos critérios gerais.
## Exemplo de auditoria
Para “Calcule a média e apresente o resultado em gráfico ou tabela”, uma leitura possível é AND(1, OR(2, 3)). Se a média ficar sem cobertura, um gráfico aceito não basta. Se a média e o gráfico estiverem cobertos, a tabela pode permanecer incerta. Esse resultado responde se existe um caminho suficiente. Ele não afirma que todos os caminhos foram descritos.
## Registro e limites
Com --trace-dir, cada execução concluída grava execution.json e report.md antes do resumo. O registro reúne fonte, modelo, prompts de etapa, entradas, saídas, validações, combinações, decisões e justificativas fornecidas. Os relatórios podem conter o enunciado integral. Usar dados sintéticos e diretório privado fora do Git.
A execução é sequencial, com chamadas sem histórico compartilhado. Não há garantia de independência estatística. Erros técnicos interrompem o lote antes da exportação. Retentativas internas, custo e latência não integram o registro atual. XOR, condições e negações sem representação segura devem gerar abstenção na interpretação. A detecção desses casos depende do modelo.

---

# Alpha V2.1 — Roadmap de validação
LumIA • 29 de dezembro de 2026 • Protocolo de pesquisa
## Linha de base
V0 e V1 exploraram a declaração de suficiência e a separação de chamadas. Na execução V1 informada pela equipe, a declaração aceitou os quatro casos e a regra inicial rejeitou os quatro. Ambas acertaram dois casos por motivos opostos.
Na execução V2.0 informada com openai/gpt-oss-20b, a decisão inicial acertou três dos quatro rótulos provisórios. Houve dois verdadeiros positivos, um falso positivo, um verdadeiro negativo e nenhum falso negativo. O caso Java com implementação ficou inconclusivo. O acerto binário nesse caso não equivale a uma lacuna confirmada.
No falso positivo, gráfico e média foram fundidos. O mapeamento aceitou representar como suficiente. A V2.1 separa a investigação da estrutura, da atomicidade e do mapeamento para localizar em qual etapa isso ocorre.
## Marco 1 · Verificação local concluída
61 testes locais passaram, incluindo 9 novos para a V2.1. Foram executados test_alpha_v21, test_alpha_sufficiency, test_lab_structured_output e test_dok_evidence_experiment. As respostas do provedor foram simuladas. Não há taxa de acerto ao vivo da V2.1.
Os testes verificam conjunção com lacuna, o caso com “também”, bloqueio de folha composta, disjunção com alternativa suficiente, comparação indivisa com abstenção e exportação, conectivo ausente, árvore aninhada e referências inválidas, letra dentro de palavra e estrutura ambígua. Os testes fornecem a interpretação como entrada. O desempenho linguístico permanece em aberto.
## Marco 2 · Construir os casos antes da coleta
Preparar pares mínimos com duas obrigações, dois objetos da mesma relação, conjunção implícita, alternativa inclusiva, escopo ambíguo e restrição negativa. Variar programação e matemática. Reservar exemplos inéditos, distintos dos exemplos presentes nas instruções do modelo.
Registrar separadamente as folhas esperadas, os trechos, o operador, o escopo, os caminhos válidos e a suficiência. Dois avaliadores anotam independentemente. Registrar discordâncias e adjudicar antes de consultar as previsões. Manter casos ambíguos como tal.
## Marco 3 · Executar a comparação
Repetir V2.0 e V2.1 com as mesmas entradas, modelo e parâmetros disponíveis. Manter os quatro casos históricos como regressão. Executar também uma divisão lexical simples e uma variante com estrutura humana fixa para separar erro de interpretação de erro de cobertura.
A V2.1 altera também o escopo da análise de critérios. Para atribuir ganhos à atomicidade, comparar variantes com a mesma avaliação por folha, alternando somente a verificação de atomicidade. Registrar versão do código, parâmetros, repetições e falhas por execução.
Comando no diretório do projeto após selecionar a branch experimental e atualizar a API local
docker compose exec -w /app/apps/api api python -m app.services.alpha_sufficiency benchmarks/alpha/pilot.json --live --version v2.1 --summary --trace-dir /tmp/alpha-v21
Os arquivos ficam no contêiner. Copiar os resultados para armazenamento privado antes de recriá-lo. Não publicar fontes reais sem revisão.
## Marco 4 · Analisar e decidir
Medir fusões e divisões indevidas, acerto de operador e escopo, cobertura por caminho, falsos positivos e negativos, abstenções e erros técnicos. Reportar denominadores, variação entre repetições e custo por caso. Separar a decisão binária initial_pass dos três desfechos finais.
Se a estrutura estiver correta e a cobertura falhar, revisar M. Se a folha composta for detectada com frequência, testar uma única decomposição limitada. Se houver confusão entre alternativas e cumulatividade, revisar o escopo antes de ampliar os operadores. Definir critérios de aceitação antes da coleta ampliada.
## Próximas hipóteses
Investigar persistência parcial em falhas, marcação inequívoca de conectivos repetidos e suporte a operadores adicionais. Avaliar pré-seleção por BGE somente após estabelecer um controle exaustivo. O piloto ainda não valida Bloom, DOK ou aprendizagem discente.
