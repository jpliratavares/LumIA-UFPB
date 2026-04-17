# Verificação SIGAA: Professor e Disciplinas Ministradas

## Estado atual do código

- **Arquivo:** [sigaa_sync.js](../sigaa_sync.js) linhas 192-193
- O script filtra explicitamente `bond.type === 'student'`
- Se não encontrar vínculo de aluno, lança: `"Nenhum vinculo de aluno encontrado"`
- Professores teriam outro tipo de vínculo (ex: `teacher`, `employee`) e **não são tratados**

## O que precisa ser verificado

1. Ao logar com credenciais de professor, `account.getActiveBonds()` retorna vínculos?
2. Existe `bond.type === 'teacher'` (ou similar) na sigaa-api?
3. O método `bond.getCourses()` para vínculo de professor retorna as disciplinas que ele ministra?

## Fallback se não houver suporte

- **Cadastro externo:** arquivo `data/professor_subjects.json` ou variável `PROFESSOR_SUBJECTS` no `.env` mapeando `professor_id` → lista de matérias
- Exemplo: `PROFESSOR_SUBJECTS=joao.tavares:CALCULO_I,ALGEBRA`
