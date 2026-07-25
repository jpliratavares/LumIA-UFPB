# 📑 Índice - Documentação de Intervenções Pedagógicas

## Acesso Rápido

Bem-vindo ao sistema de intervenções pedagógicas do LumIA. Use este índice para navegar pela documentação.

---

## 📚 Documentos

### 1. [README.md](README.md) - Sumário Executivo ⭐ **COMECE AQUI**
   - Visão geral da implementação
   - Números e métricas
   - Comparativo antes/depois
   - Próximas fases recomendadas
   - **Tempo de leitura**: 5-10 minutos

### 2. [pedagogical_interventions.md](pedagogical_interventions.md) - Documentação Completa
   - Definição detalhada das 9 intervenções
   - Exemplos de aplicação prática
   - Sinais de detecção nos analytics
   - Justificativa acadêmica para cada uma
   - Referências bibliográficas consolidadas
   - Estrutura de dados JSON recomendada
   - **Tempo de leitura**: 20-30 minutos
   - **Para**: Docentes, designers educacionais, pesquisadores

### 3. [implementation_guide.md](implementation_guide.md) - Guia de Implementação
   - Status de cada intervenção
   - Heurísticas de detecção automática
   - Como adicionar novas intervenções
   - Fluxo de integração com analytics
   - Roadmap detalhado (3 fases)
   - Exemplos práticos de uso
   - **Tempo de leitura**: 15-20 minutos
   - **Para**: Desenvolvedores, arquitetos de sistema

### 4. [CHANGELOG.md](CHANGELOG.md) - Changelog Técnico
   - Resumo executivo
   - Arquivos criados/modificados
   - Estrutura de dados técnica
   - Status de testes
   - Métricas de sucesso
   - **Tempo de leitura**: 10-15 minutos
   - **Para**: Desenvolvedores, product owners

### 5. [INDEX.md](INDEX.md) - Este Arquivo
   - Navegação e orientação
   - Perguntas frequentes
   - Mapa de conteúdos
   - Links de referência

---

## 🗺️ Mapa de Conteúdos

```
docs/interventions/
├── README.md ← COMECE AQUI (visão geral)
├── INDEX.md ← Você está aqui (navegação)
├── pedagogical_interventions.md ← Teoria completa
├── implementation_guide.md ← Guia prático
└── CHANGELOG.md ← Histórico técnico
```

---

## 🎯 Por Perfil

### 👨‍🏫 Você é Docente?
**Leia nesta ordem:**
1. [README.md](README.md) - 5 min - Entender o que é intervenção
2. [pedagogical_interventions.md](pedagogical_interventions.md) - Seções 1-9 - 20 min - Conhecer cada tipo
3. [implementation_guide.md](implementation_guide.md) - Seção "Exemplo de Uso" - 3 min - Ver exemplos

**Resultado:** Você saberá reconhecer tipos de dúvida e qual intervenção sugerir.

---

### 👨‍💻 Você é Desenvolvedor?
**Leia nesta ordem:**
1. [README.md](README.md) - 5 min - Visão geral
2. [CHANGELOG.md](CHANGELOG.md) - 10 min - Ver o que mudou
3. [implementation_guide.md](implementation_guide.md) - 20 min - Entender heurísticas e fluxo
4. [pedagogical_interventions.md](pedagogical_interventions.md) - Seção "Estrutura de Dados" - 5 min - Modelo JSON

**Depois acesse:** `apps/api/app/services/innovation_service.py` - código-fonte

**Resultado:** Você poderá adicionar novas intervenções ou detectores.

---

### 🔬 Você é Pesquisador/Pedagogo?
**Leia nesta ordem:**
1. [pedagogical_interventions.md](pedagogical_interventions.md) - COMPLETO - 30 min - Literatura e definições
2. [implementation_guide.md](implementation_guide.md) - Seção "Intervenções Futuras" - 5 min - Roadmap
3. [README.md](README.md) - 5 min - Contexto de implementação

**Depois consulte:** Seção "Referências Consolidadas" em pedagogical_interventions.md

**Resultado:** Você compreenderá toda a fundamentação e poderá sugerir melhorias.

---

### 📊 Você é Product Owner/Gestor?
**Leia nesta ordem:**
1. [README.md](README.md) - 10 min - Números e impacto
2. [CHANGELOG.md](CHANGELOG.md) - Seção "Resumo Executivo" + "Roadmap" - 10 min - Status e próximos passos
3. [implementation_guide.md](implementation_guide.md) - Seção "Integração com Pipeline" - 5 min - Visão de sistema

**Resultado:** Você saberá status, impacto e próximas fases.

---

## ❓ Perguntas Frequentes

### P: O que são as 9 intervenções?
**R:** São 9 categorias de ações pedagógicas que o professor pode tomar baseado em análise automática de dúvidas dos alunos.

👉 **Leia**: [pedagogical_interventions.md](pedagogical_interventions.md) - Seções 1-9

---

### P: Qual é a diferença entre as intervenções e metodologias ativas?
**R:** Intervenções são categorias mais amplas. Metodologias ativas são um tipo específico de estratégia dentro de algumas intervenções.

👉 **Leia**: [pedagogical_interventions.md](pedagogical_interventions.md) - Seção "Observações Importantes"

---

### P: Como o sistema detecta automaticamente qual intervenção sugerir?
**R:** Usa heurísticas determinísticas (busca de palavras-chave, análise de recorrência, etc.)

👉 **Leia**: [implementation_guide.md](implementation_guide.md) - Seção "Heurísticas de Detecção Atual"

---

### P: E as 3 intervenções novas (Metacognitiva, Formativa, Diferenciada)?
**R:** Já estão modeladas mas sem detecção automática ainda. Será feito na Fase 2.

👉 **Leia**: [implementation_guide.md](implementation_guide.md) - Seção "Intervenções Futuras (Próximas Fases)"

---

### P: Os testes passaram?
**R:** Sim! 7 testes passando, sem regressões.

👉 **Leia**: [CHANGELOG.md](CHANGELOG.md) - Seção "Testes"

---

### P: O código é backward compatible?
**R:** Sim! Todas as 8 intervenções existentes mantêm compatibilidade. As 3 novas não quebram nada.

👉 **Leia**: [CHANGELOG.md](CHANGELOG.md) - Seção "Configuração Necessária"

---

### P: Como adiciono uma nova intervenção?
**R:** Três passos:
1. Adicionar entrada em `DOCUMENT_INTERVENTION_LIBRARY` (14 campos)
2. Adicionar lógica de detecção em `_choose_intervention_profile()`
3. Executar testes

👉 **Leia**: [implementation_guide.md](implementation_guide.md) - Seção "Para um Desenvolvedor"

---

### P: Qual é a próxima fase?
**R:** Fase 1 (Validação): Feedback de professores. Fase 2 (Automação): Detectar 3 novas intervenções. Fase 3 (ML): Otimização com machine learning.

👉 **Leia**: [implementation_guide.md](implementation_guide.md) - Seção "Próximos Passos Recomendados"

---

### P: Quem são as referências bibliográficas?
**R:** 8 autores principais: Freeman, Rosenshine, Black & Wiliam, Ribeiro, Hmelo-Silver, Hattie & Timperley, Nicol, Tomlinson.

👉 **Leia**: [pedagogical_interventions.md](pedagogical_interventions.md) - Seção "Referências Consolidadas"

---

## 📋 Checklist de Leitura

Marque conforme lê:

### Mínimo (Visão Geral)
- [ ] README.md - 5 min

### Básico (Para Usar)
- [ ] README.md - 5 min
- [ ] pedagogical_interventions.md (Seções 1-9) - 20 min

### Intermediário (Para Contribuir)
- [ ] README.md - 5 min
- [ ] pedagogical_interventions.md - 30 min
- [ ] implementation_guide.md - 20 min
- [ ] CHANGELOG.md - 10 min

### Completo (Domínio Total)
- [ ] Todos os documentos acima
- [ ] `apps/api/app/services/innovation_service.py` (código-fonte)
- [ ] `apps/api/test_innovation_interventions.py` (testes)
- [ ] Referências bibliográficas citadas

---

## 🔗 Links Úteis

### Código
- [Innovation Service](../../../apps/api/app/services/innovation_service.py)
- [Tests](../../../apps/api/test_innovation_interventions.py)
- [Admin Routes](../../../apps/api/app/routes/admin.py)

### Documentação Relacionada
- [Project Timeline](../project_timeline.md)
- [Architecture Overview](../architecture/)

### Externo
- [Peer Instruction - Ribeiro et al.](https://www.researchgate.net/publication/261570270_An_empirical_investigation_of_the_pedagogical_practice_using_Problem-Based_Learning)
- [Active Learning - Freeman et al.](https://www.pnas.org/content/pnas/111/23/8410.full.pdf)

---

## 📞 Suporte

### Dúvidas sobre Teoria Pedagógica?
→ Consulte [pedagogical_interventions.md](pedagogical_interventions.md)

### Dúvidas sobre Implementação?
→ Consulte [implementation_guide.md](implementation_guide.md)

### Dúvidas sobre Status/Mudanças?
→ Consulte [CHANGELOG.md](CHANGELOG.md)

### Dúvidas sobre Arquitetura?
→ Consulte code-source em `apps/api/app/services/innovation_service.py`

---

## 📊 Estatísticas

| Métrica | Valor |
|---------|-------|
| Documentos | 5 |
| Linhas de Documentação | 1300+ |
| Intervenções | 9 |
| Referências | 8 autores |
| Tempo Total de Leitura | 60-90 min |

---

## ✅ Status

- [x] Documentação criada
- [x] Código implementado
- [x] Testes passando
- [x] Pronto para produção
- [ ] Fase 1 (Validação) - Próximo

---

## 📅 Histórico

- **Setembro 18, 2026**: Implementação completa v1.0
- **Próximo**: Feedback de professores (Fase 1)

---

## 🎓 Conclusão

Você agora tem acesso a documentação completa sobre as 9 intervenções pedagógicas do LumIA.

**Próximo passo recomendado:**
→ Comece lendo [README.md](README.md) (5 minutos)

---

**Última atualização**: Setembro 18, 2026  
**Versão**: 1.0  
**Status**: ✅ Pronto
