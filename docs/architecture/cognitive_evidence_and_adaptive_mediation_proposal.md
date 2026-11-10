# LumIA — Evidência Cognitiva e Mediação Pedagógica Adaptativa

**Status:** proposta metodológica e arquitetural para avaliação; **não implementada**.  
**Data da discussão:** 2026-11-10.  
**Escopo:** chat estudantil, análise de interações, perfis de aprendizagem, analytics docentes e futuro benchmark pedagógico.

## 1. Motivação

A LumIA não deve funcionar apenas como mecanismo de respostas prontas: sua finalidade central é apoiar a aprendizagem. Nas interações reais, pedidos como "resolva", "responda" ou "quanto é 1 + 1?" podem expressar a intenção de obter uma solução sem demonstrar o raciocínio do estudante. Tratá-los automaticamente como evidência de compreensão ou incompreensão pode distorcer perfis e indicadores.

Ao mesmo tempo, essas interações **não são inúteis**: podem informar tema, disciplina, atividade, intenção de uso e contexto para interações futuras. O projeto precisa separar a **utilidade contextual** da **suficiência de evidência cognitiva**.

## 2. Princípios acordados na discussão

1. **Aprendizagem acima da entrega imediata de soluções.** Diante de exercícios, priorizar orientação, explicação do procedimento, exemplos análogos e construção de autonomia.
2. **Não descartar a interação integralmente.** Pedidos de resolução podem ser armazenados e recuperados como contexto, mesmo quando não sustentam uma inferência sobre o domínio do estudante.
3. **Não inferir desconhecimento a partir de "resolva".** A ausência de demonstração de raciocínio é **evidência insuficiente**, não evidência de baixa capacidade.
4. **Separar DOK de domínio demonstrado.** DOK se refere à demanda cognitiva da tarefa/interação; não equivale a nota, inteligência, conhecimento dominado ou diagnóstico.
5. **Abstenção analítica explícita.** Quando não houver dados suficientes, os mecanismos de inferência de compreensão/progressão devem registrar essa limitação, em vez de preencher lacunas com estimativas sem sustentação.
6. **Mediação adaptativa, não proibição absoluta de respostas.** Explicações diretas, verificações de respostas e exemplos resolvidos podem ser pedagogicamente adequados conforme necessidade e contexto. A política de geração deve ser validada, não presumida eficaz.
7. **Impersonalização como recurso opcional.** Reformular um problema com outros valores ou exemplos equivalentes pode evitar entregar a resposta original, mas não deve introduzir complexidade desnecessária; a linguagem deve continuar clara e proporcional ao nível do estudante.
8. **Privacidade e auditabilidade.** Insights docentes devem respeitar as políticas de agregação e minimização de identificação; decisões de seleção de evidências precisam ser rastreáveis e reversíveis para pesquisa.

## 3. Distinções semânticas essenciais

| Conceito | Pergunta que responde | Observação |
| --- | --- | --- |
| `intent` | O que o estudante está pedindo? | Ex.: resolução, explicação, revisão, validação de tentativa. |
| `dok_level` / `dok_confidence` | Qual a demanda cognitiva classificada e quão confiável é essa classificação? | **Não** medir domínio individual com DOK isoladamente. |
| `evidence_sufficiency` | O conteúdo demonstra raciocínio, entendimento, erro ou estratégia em grau interpretável? | Independente de DOK e da utilidade contextual. |
| `context_utility` | A interação ajuda a contextualizar conversas futuras e identificar temas? | Pode ser positiva mesmo com evidência cognitiva insuficiente. |
| `pedagogical_strategy` | Como a LumIA deve orientar esta interação? | Ex.: explicação, analogia, pista, exemplo equivalente, feedback, demonstração guiada. |

**Atenção à arquitetura atual:** `interaction_type = academic` e `learning_eligible = 1` já são utilizados para diferenciar interações acadêmicas elegíveis das operacionais (ver `docs/architecture/dok_learning_pipeline.md` e `docs/architecture/pedagogical_analytics_v1.md`). Isso **não é automaticamente equivalente** à nova avaliação de suficiência de evidência sobre aprendizagem. A proposta não pressupõe reaproveitar `learning_eligible` com significado distinto sem migração e revisão dos consumidores.

## 4. Exemplos operacionais

| Entrada | Intenção provável | Evidência cognitiva | Tratamento proposto |
| --- | --- | --- | --- |
| "Resolva 2x + 4 = 10." | Solicitar solução | Insuficiente para inferir domínio; tema reconhecível | Preservar contexto; orientar o método sem necessariamente dar o resultado. |
| "Não entendi por que subtrair 4 dos dois lados." | Explicação conceitual | Evidência de dúvida específica, não prova geral de desconhecimento | Explicar equivalência e verificar a compreensão. |
| "Subtraí 4 e encontrei x = 6; onde errei?" | Verificar tentativa | Há um passo observável que permite feedback específico | Identificar a etapa incorreta e orientar a correção. |
| "Quanto é 1 + 1?" | Resposta direta | Insuficiente para caracterizar domínio | Explicação simples ou exemplo análogo, sem abstração excessiva. |
| "Resolva este exercício — tentei antes e travei na segunda etapa." | Resolução e ajuda | Depende do histórico e das etapas efetivamente disponíveis | Recuperar tentativa e contexto antes de decidir. |

As classificações acima são **ilustrativas**, não rótulos validados nem saídas de um classificador implementado.

## 5. Fluxo funcional proposto

1. **Receber e contextualizar:** mensagem, disciplina, material recuperado e histórico semanticamente relevante.
2. **Analisar intenção:** identificar se o estudante pede solução, explicação, validação, revisão etc.; não confiar apenas em palavras-chave.
3. **Avaliar suficiência de evidência:** separar informações observáveis do estudante de inferências não justificadas; permitir `insufficient_evidence`.
4. **Classificar demanda cognitiva quando apropriado:** preservar o pipeline DOK e suas regras de confiança; reportar limites do contexto em perguntas isoladas ou ambíguas.
5. **Selecionar mediação:** escolher explicação conceitual, analogia, problema equivalente, pista, passos guiados, feedback sobre tentativa ou resposta direta contextualizada.
6. **Gerar resposta com RAG:** apoiar-se nos materiais da disciplina e evitar que exemplos análogos simplesmente revelem a resposta do exercício original.
7. **Registrar separadamente:** dados brutos e contexto, rótulos de intenção, evidências, confiança, estratégia escolhida, justificativa e versão metodológica.
8. **Atualizar analytics de modo conservador:** utilizar apenas evidências adequadas para **cada métrica específica**. Uma solicitação de solução pode contar como interação/tema frequente, mas não como prova de domínio ou de progressão.
9. **Reavaliar ao longo da conversa:** novas tentativas ou explicações podem conferir significado a perguntas inicialmente ambíguas, com rastreabilidade da reavaliação.

### Esboço lógico

```text
Mensagem + disciplina + histórico relevante
                  |
        Intenção e contexto
                  |
        Suficiência de evidência
             /           \
  insuficiente          suficiente
       |                    |
 contexto/tema       evidências específicas
       |                    |
       +--------+-----------+
                |
          DOK (se aplicável)
                |
       Estratégia pedagógica
                |
          RAG e resposta
                |
          Registro auditável
                |
     Métricas com critérios próprios
```

## 6. Proposta de contrato de dados — não implementado

Campos conceituais para análise de viabilidade, sem impor prematuramente alterações ao esquema:

```json
{
  "intent": "solve_request",
  "evidence_sufficiency": "insufficient",
  "evidence_rationale": "O estudante solicita a solução, mas não apresenta tentativa ou explicação.",
  "context_utility": ["subject", "topic", "conversation_context"],
  "pedagogical_strategy": "analogous_example",
  "strategy_rationale": "Ensinar o procedimento sem reproduzir o resultado solicitado.",
  "methodology_version": "proposal_2026_11_10"
}
```

O tipo, vocabulário controlado, cardinalidade, confiança e forma de persistência desses campos dependem de desenho e benchmark posteriores. Recomenda-se conservar a informação original e distinguir **não classificado**, **insuficiente** e **falha do pipeline**, evitando que valores ausentes sejam interpretados como desempenho baixo.

## 7. Critérios de seleção de evidências para analytics

- Uma interação pode servir à **contagem de temas e recorrências** mesmo sem evidência de domínio.
- Inferências sobre **raciocínio ou erro procedimental** exigem uma manifestação observável (tentativa, passo, justificativa ou contexto recuperado).
- Uma pergunta sobre conceito indica **interesse ou dificuldade declarada**, não comprova por si só que o conceito não é dominado.
- Distribuições DOK devem descrever a **demanda cognitiva das interações incluídas**, não ser reinterpretadas como escala de competência.
- Indicadores de evolução e de compreensão precisam declarar a **cobertura de evidências**, regras de inclusão e grau de incerteza; ausência de evidência não deve virar DOK baixo ou nota zero.
- Mudanças nas regras de elegibilidade precisam versionar métricas, reconstruir caches derivados quando necessário e permitir comparação com séries históricas.

## 8. Plano experimental recomendado

Comparar, sob tarefas e critérios equivalentes:

- **A — Resposta direta:** entrega da solução solicitada.
- **B — Reformulação impessoal/análoga:** explica com estrutura ou exemplo distinto, sem resolver o item original.
- **C — Mediação adaptativa:** escolhe pistas, exemplos, explicações e intensidade de ajuda de acordo com contexto e tentativas.

Medidas candidatas: resolução independente de novos itens, transferência para problemas análogos, qualidade dos passos, necessidade de ajuda, clareza percebida, taxa de revelação indevida da resposta e segurança factual da explicação.

Avaliar separadamente a camada de evidência: concordância entre anotadores, falsos positivos de suposto domínio/incompreensão, casos ambíguos, impacto em métricas agregadas e cobertura de evidência. Não afirmar benefício educacional antes de avaliação empírica.

## 9. Critérios de aceitação para futura implementação

- Pedidos de solução isolados não são automaticamente classificados como falta de domínio.
- Tais pedidos continuam disponíveis como contexto/tema quando pertinentes.
- O pipeline mantém rastreabilidade da justificativa de seleção ou abstenção de evidência.
- A seleção da estratégia pedagógica é distinta da classificação DOK.
- Exemplos e orientação não revelam inadvertidamente a solução quando a estratégia escolhida é não resolutiva.
- Respostas conceituais diretas permanecem possíveis quando adequadas.
- A reconstrução de perfis e analytics é reprodutível e respeita os filtros por métrica.
- São preservadas compatibilidade de API, privacidade, proveniência e tratamento de históricos legados.
- Novas regras são cobertas por testes de regressão, avaliação humana e benchmark pedagógico separado do benchmark DOK.

## 10. Integração com a documentação existente

- `docs/architecture/dok_learning_pipeline.md`: persistência, semântica acadêmica, DOK, perfil cognitivo e métricas.
- `docs/architecture/pedagogical_analytics_v1.md`: elegibilidade atual e consumo de evidências para reports.
- `docs/interventions/pedagogical_interventions.md`: categorias de intervenção **docente** já descritas; a mediação no chat estudantil é uma responsabilidade relacionada, mas diferente.

**Delimitação:** este arquivo registra uma decisão de direção pedagógica e hipóteses de desenho discutidas em 10/11/2026. Não atesta código pronto, resultados científicos, validação do classificador de suficiência ou eficácia comparada das estratégias. Alterações em backend, banco, prompt, frontend e analytics exigem especificação e execução próprias.
