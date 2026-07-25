# Task #996 — Campos da tela de cotação (fornecedor)

Objetivo: documentar os campos exibidos/necessários na tela de criação de cotação pelo fornecedor, conforme implementação informada por Enzo.

Observação: Enzo relatou que já criou esses campos e que o código está em `master`, mas não fez documentação. Use este arquivo como referência e ponto de partida.

## Campos sugeridos (template)

- `quote_id` — Identificador único da cotação
- `supplier_name` — Nome do fornecedor
- `supplier_contact` — Contato (email/telefone)
- `reference_number` — Número/Referência da proposta do fornecedor
- `issue_date` — Data de emissão da cotação
- `valid_until` — Validade da cotação
- `items` — Lista de itens ofertados (array de objetos):
  - `description` — Descrição do item/serviço
  - `quantity` — Quantidade
  - `unit` — Unidade (un, m, h, etc.)
  - `unit_price` — Preço unitário
  - `line_total` — Total da linha (quantity * unit_price)
  - `notes` — Observação específica do item
- `subtotal` — Soma das linhas
- `discount` — Desconto aplicado (valor ou %)
- `taxes` — Taxas aplicáveis (detalhamento por tipo)
- `total` — Valor total final
- `currency` — Moeda
- `delivery_time` — Prazo de entrega
- `warranty` — Garantia/condições
- `payment_terms` — Condições de pagamento
- `attachments` — Arquivos anexados (nome, url, tipo)
- `comments` — Observações gerais
- `created_by` — Usuário/fornecedor que criou a cotação
- `status` — Estado (rascunho, enviado, aceito, recusado)

## Checklist para validação (o que confirmar com Enzo/Karen)

- [ ] Confirmar nomes exatos dos campos no banco/dto/front-end
- [ ] Confirmar formatos (datas, moeda, tipos numéricos)
- [ ] Confirmar validações (obrigatoriedade de campos)
- [ ] Confirmar nomenclatura das chaves JSON/DB
- [ ] Obter commit/PR referência em `master` onde os campos foram adicionados

## Como localizar o código (comandos sugeridos)

No repositório local, para procurar onde os campos foram adicionados/consumidos:

```powershell
# Procurar ocorrências por termos em arquivos
git grep -n "quote" || true
git grep -n "cotacao" || true
git grep -n "fornecedor" || true

# Procurar commits que referenciam task #996
git log --all --grep="#996" --oneline

# Procurar em arquivos de front-end (JS/TS/Vue/React)
grep -RIn "quote\|cotacao\|fornecedor" apps/web || true
```

Se Enzo indicar um commit ou PR, cole aqui o hash/URL e atualizo a documentação com as chaves reais.

## Modelo de resposta pronta para enviar ao Enzo (use abaixo)

> Opa Enzo, bom dia — sobre a task #996: você comentou que os campos já foram criados e estão na `master`, mas não encontrei documentação. Você pode confirmar por favor:
>
> 1) Em qual commit/PR esses campos foram adicionados? Pode colar o hash/URL?
> 2) Pode confirmar os nomes exatos das chaves (ex.: `total`, `delivery_time`, `payment_terms`)?
> 3) Há alguma validação especial (ex.: `valid_until` obrigatório, `currency` fixo)?
>
> Para agilizar, já deixei um template de documentação em `docs/task_996_supplier_quote_fields.md` no repositório; se preferir eu mesmo atualizo com os nomes/valores quando você enviar o commit/PR. Obrigado!

---

## Próximos passos (se o usuário pedir que eu faça)

1. Rodar os comandos de `git grep` e `git log` localmente ou no servidor para recuperar o commit/PR e copiar os nomes exatos dos campos.
2. Atualizar este documento com os nomes/formatos reais.
3. Adicionar testes unitários ou de integração para validar os campos esperados na API.


*Gerado automaticamente para apoiar a validação da Task #996.*
