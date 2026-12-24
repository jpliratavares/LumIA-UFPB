# Suficiência Alpha · piloto v0

Experimento isolado para demanda da tarefa. O Dev Lab fornece o adaptador de
saída estruturada. O chat e os classificadores existentes permanecem inalterados.

## Rodar em apps/api

Teste offline com provedor simulado e casos de regressão:

    python -m unittest -v test_alpha_sufficiency

Piloto explícito com Groq, usando a chave já configurada no ambiente:

    python -m app.services.alpha_sufficiency benchmarks/alpha/pilot.json --live

O piloto envia somente os critérios e os enunciados sintéticos, nunca os rótulos
esperados ou regras de nível. São quatro casos, de uma a duas etapas por caso.
O adaptador existente pode fazer uma nova tentativa técnica por etapa.
Trate o relatório como dado de pesquisa se substituir as fontes por dados reais.

## Contrato e interpretação

1. Três perguntas gerais configuráveis. Justificativa, representação gráfica e
   integração de fontes são hipóteses de trabalho. O modelo declara sufficient
   (booleano estrito) e justifica em reason. Cada critério mantém os três estados.
2. initial_pass exige declaração positiva e três estados conclusivos com
   citação literal válida da tarefa. Nesse caminho specific fica vazio.
   Ausência, duplicação ou troca de ID interrompe o protocolo.
3. Caso contrário, uma única extração adicional investiga alpha_contextual e
   recupera os critérios inconclusivos. Os juízos gerais verificados são mantidos.
   O histórico expõe os dois pareceres, os estados efetivos e as citações.
4. Se ainda faltar evidência, outcome=insufficient. Uma lacuna confirmada
   (unmapped_requirement) requer revisão da rubrica. Ambos deixam decision nula.
   general e recovered permitem aplicar regras explícitas. Este piloto não tem
   regras de nível e retorna no_rules nesses caminhos. Não há inferência Bloom.
   Falhas técnicas interrompem a execução sem gerar observações pedagógicas.

## Medição

expected_sufficient indica se os três critérios podem cobrir todas as obrigações
explícitas, segundo rótulos sintéticos provisórios. Os pares acrescentam uma
obrigação de cálculo ou implementação. Revisar os rótulos com avaliadores humanos
antes de estimar desempenho. Comparar declared (modelo) com initial_pass (após
validação) nos mesmos casos, antes da investigação específica. Um positivo
significa dispensar a etapa adicional. FPR = FP/(FP+TN), precisão = TP/(TP+FP).
Denominador zero gera null. A validação literal não detecta toda omissão semântica.
Os testes injetam deliberadamente erros. Seus números não medem a Groq.

## Arquitetura v1 — duas perguntas iniciais independentes

    python -m app.services.alpha_sufficiency benchmarks/alpha/pilot.json --live --version v1 --summary

Sem --summary, o relatório inclui fontes citadas, justificativas e verificações.
Sem --version, o comando continua usando v0. A versão do piloto no JSON identifica
a rubrica comum, o campo architecture identifica a variante executada.

A primeira chamada identifica os três critérios. A segunda avalia exclusivamente
se a rubrica cobre as obrigações da tarefa. Ambas começam em paralelo, sem ver
a resposta uma da outra. Usam o mesmo modelo e podem compartilhar vieses.
declared registra o booleano bruto. initial_pass também exige citação válida
da cobertura e três juízos gerais conclusivos validados, como controle da v0.
A etapa contextual de recuperação permanece igual à da v0. São 8 a 12 chamadas
lógicas para os quatro casos, fora tentativas técnicas. Falhas cancelam o par.

Compare declared e initial_pass separadamente. Se a cobertura melhorar e a
passagem continuar bloqueada, examine unresolved e coverage_validation antes
de mudar a rubrica. O piloto também altera a redação dos prompts e exige citação
da cobertura. Uma diferença de desempenho não isola o efeito do paralelismo.

## Arquitetura v2.0 — controle sem filtragem

    python -m app.services.alpha_sufficiency benchmarks/alpha/pilot.json --live --version v2.0 --summary

A rubrica continua alpha-pilot-v0. O argumento --version seleciona a arquitetura.
Retire --summary para ver citações, validações, todas as combinações e justificativas.
O mesmo piloto permite comparar o encaminhamento inicial com v0 e v1. A mudança
inclui novos prompts e novas regras de decisão, sem isolar causalmente cada efeito.

1. Duas chamadas independentes em paralelo extraem obrigações da tarefa sem ver
   critérios e avaliam os três critérios gerais sem ver as obrigações extraídas.
2. Cada obrigação com fonte da tarefa verificada recebe uma chamada isolada de
   correspondência. A entrada contém apenas a descrição, os critérios e as sete
   combinações não vazias, com índices a partir de zero. Nenhum BGE ou Top-K.
   Cada ID deve aparecer exatamente uma vez. Falhas de protocolo interrompem
   o teste. A conferência literal não valida a interpretação ou a completude.
3. minimal contém os conjuntos mínimos por inclusão entre os sustentados pelo
   modelo. Subconjuntos inconclusivos impedem afirmar minimalidade absoluta.
   admissible retém os conjuntos cujos membros têm evidência geral positiva
   validada. Um critério fora da combinação não precisa ser conclusivo.
4. mapping_pass exige pelo menos uma obrigação e alguma combinação sustentada
   para cada uma. initial_pass exige uma combinação admissível por obrigação.
   São dois indicadores calculados, sem autodeclaração global. Compare initial_pass
   entre versões. A acurácia de cobertura não mede a classificação DOK.
5. Se todas as combinações forem rejeitadas para uma obrigação (unmapped), o
   Alpha específico verifica a exigência na tarefa. Uma única chamada agrupa
   todas essas lacunas. Confirmá-las sinaliza revisão da rubrica, sem atribuir
   nível. Incerteza de mapeamento, citação inválida, extração vazia ou falta de
   apoio aos membros causam abstenção. A rubrica do piloto permanece sem regras.
6. Custo por caso em chamadas lógicas: duas iniciais, uma por obrigação válida
   e até uma específica, além de eventuais retentativas técnicas. O piloto
   restringe a três critérios e até 12 obrigações. Não extrapole para 11 critérios.

Para avaliar omissões, confira as descrições extraídas nos pares originais.
O segundo enunciado de cada par acrescenta um cálculo ou implementação.
Se o extrator omitir essa operação, o roteamento pode produzir falso positivo.
A suíte offline simula respostas para testar o contrato, sem inferir desempenho.
