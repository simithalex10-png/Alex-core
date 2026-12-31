# ALEX CORE — auditoria, estabilidade e isolamento

Data: 2026-12-31  
Branch desta auditoria: `cursor/auditoria-isolamento-2205`  
Base inspecionada: `main` em `15ee95a` (merge do PR #157)  
Produção: https://alex-core-ve51.onrender.com

Este documento registra somente o que foi inspecionado ou executado. Não declara isolamento multiusuário, redesign corporativo nem deploy de produção como concluídos.

## 1. Escopo desta frente

O coordenador do projeto passou a executar frentes paralelas de segurança, assistente, base de conhecimento, API, banco, frontend, mobile, consistência visual, testes, CI, performance e documentação. Esta frente ficou limitada a:

- auditoria do repositório e da produção;
- correções de estabilidade;
- validação de isolamento do PR #155;
- este documento.

Não foram implementados nesta frente o redesign laranja, a melhoria ampla do assistente nem a correção completa de contas. O PR #155 **não foi mesclado**.

## 2. Mapa da arquitetura atual

| Camada | Evidência | Estado observado |
|---|---|---|
| Processo | `servidor.py`, `ThreadingHTTPServer` | Um processo Python serve HTML, CSS, JS e API |
| Frontend | `index.html` + `alex-core-redesign.css` | SPA em um único HTML; navegação Início, Chat, Projetos, Memória, Arquivos, Ferramentas, Agentes, Agenda, Configurações, Administração |
| Banco | `render.yaml` → `DATABASE_URL` de `alex-core-memory` | PostgreSQL; schema criado em `ensure_db_schema()` |
| Auth atual | Argon2id + `X-Alex-Session` | Senha administrativa única; chat público |
| IA | `gemini_provider.py` e demais provedores | Produção respondeu com `gemini-3.5-flash-lite` |
| Conhecimento | `knowledge_core.py` | Busca lexical por sobreposição de termos; não há embeddings |
| Arquivos | `alex_files` + `asset_storage.py` | Upload autenticado; extração/RAG no chat ainda não está no fluxo principal |
| CI | `.github/workflows/validate.yml` | unittest, compile, JS e smoke Playwright |
| Deploy | `render.yaml` `autoDeployTrigger: commit` | Merge na `main` deveria publicar; a produção ainda não refletiu o SHA novo no momento desta auditoria |

Produção depende do PostgreSQL `alex-core-memory`. O `render.yaml` injeta `DATABASE_URL` a partir desse banco. Sem ele, memória, conversas persistentes, arquivos, projetos, agenda e agentes perdem persistência. O plano Free tem expiração informada para **2027-01-18 18:02:22 UTC**.

Opções, sem executar nenhuma delas nesta frente:

1. Exportar e validar restore com os scripts de `scripts/` e `docs/POSTGRES_BACKUP_RESTORE.md`, guardando o dump fora do Render.
2. Migrar para um plano PostgreSQL durável antes de 18/01/2027.
3. Subir outro PostgreSQL e trocar `DATABASE_URL` só depois de conferir schema, contagens e leitura/escrita.
4. Não apagar o banco atual até a verificação pós-migração.

Nenhum dump, restore ou troca de banco foi executado aqui. A allowlist externa do banco continua sendo um limite já registrado em auditorias anteriores.

## 3. O que funciona

- `GET /health` em produção: HTTP 200, `{"status":"ok","service":"ALEX CORE"}`.
- `POST /api/chat` em produção: HTTP 200, resposta real do Gemini (`gemini-3.5-flash-lite`). Não é resposta simulada.
- Chat sem chave, em teste local anterior: HTTP 502 com erro honesto.
- Rotas privadas sem sessão: HTTP 401. Exemplo em produção: `GET /api/conversations` → `Acesso protegido`.
- Suíte local na `main` atual: `python3 -m unittest discover -s tests -q` → **484 testes, OK**.
- CI do merge `15ee95a` na `main`: workflow Validate ALEX CORE concluído com sucesso.

## 4. O que está quebrado ou incompleto

### 4.1 Pesquisa online em produção

`GET /api/search?q=Render%20PostgreSQL` em produção continua HTTP **502**:

```json
{"error": "A pesquisa online está indisponível no momento.", "status": 502}
```

Causa no código antigo: o endpoint `html.duckduckgo.com/html/` passou a devolver página de desafio, e o parser exigia `result__a`.

Correção já mesclada no PR #157 / `main` `15ee95a`: fallback para `lite.duckduckgo.com`, URLs protocol-relative e parser tolerante à ordem dos atributos. Teste local após a correção: 6 resultados, o primeiro `https://render.com/docs/postgresql`.

A produção **ainda não mostrou** essa correção no momento da rechecagem. O HTML publicado ainda contém `Conversa com a Frieren` e `class="page active"` em `#companion`. Portanto o merge na `main` não equivale a deploy live.

### 4.2 Chat profissional

O chat de produção responde, mas a linha de base medida antes de qualquer melhoria adicional mostrou:

- pergunta sobre procedimento oficial de recebimento: a resposta inventou um procedimento genérico e usou tom informal;
- pergunta sobre índice de avarias de ontem no packing: a resposta disse que não tinha o dado;
- não houve citações (`citations: null`).

O PR #157 alterou o prompt padrão para assistente profissional e o fallback de `character_id` para `alex-core-default`. Isso está na `main`, não confirmado em produção.

### 4.3 Isolamento do PR #155

Validação feita no worktree do SHA `1bbd2c1` (`feat/individual-user-accounts-history`):

| Checagem | Resultado |
|---|---|
| `python3 -m unittest tests.test_user_accounts -v` | 5 testes, OK |
| `_HASher` definido e `_Hasher` ausente | Confirmado |
| `user_accounts.register(...)` com código e banco de teste | `NameError: name '_Hasher' is not defined` |
| Literais `"owner"` em `servidor.py` da branch | 39 |
| `db_list_conversations` | ainda filtra `owner_id` com `"owner"` |
| Frontend da branch | sem `/api/account` e sem `X-Alex-User-Session` |
| Produção `GET /api/account/me` | HTTP 404 |

Os 5 testes existentes cobrem rejeição de entrada inválida. Eles **não** criam duas contas nem tentam leitura cruzada, porque o cadastro real quebra no `NameError` e as consultas de conversa continuam no proprietário fixo `owner`.

Conclusão: o PR #155 **não** isola histórico por usuário. Não deve ser mesclado.

A `main` também não tem contas individuais. O histórico privado atual depende da sessão administrativa única. Sem essa sessão, a API recusa a listagem; com a sessão, o escopo continua sendo o proprietário único `owner`. Isso não é isolamento entre colaboradores.

### 4.4 Outros itens abertos

- Página Ferramentas: `INTEGRAÇÃO PENDENTE`.
- Base de conhecimento: indexação textual existe em rotas administrativas; o chat principal não devolve citações.
- Contas, recuperação de acesso e permissão por setor: não estão na `main`.
- Banco Free com prazo em 18/01/2027.
- Issue #113: auto-deploy do Render já divergiu da `main` em auditoria anterior. Nesta rechecagem, a produção ainda servia o frontend anterior ao PR #157.
- Módulos corporativos pedidos (diagnóstico, treinamentos, ocorrências, indicadores, relatórios) não existem como fluxos completos na navegação atual.
- Áreas legadas de personagem e estúdio privado continuam no HTML, fora da navegação principal.

## 5. O que esta frente alterou

| Item | Evidência |
|---|---|
| PR #157 | https://github.com/simithalex10-png/Alex-core/pull/157 |
| Merge | `15ee95ae610677ac9da9da2ea2dbf6b746f039c7` |
| CI do PR | Validate ALEX CORE, sucesso |
| CI da `main` após o merge | run `52940255066`, sucesso |
| Testes locais da `main` | 484 testes, OK |
| Produção após o merge | `/health` 200; `/api/search` ainda 502; HTML ainda anterior à correção |

Não houve merge do PR #155. Não houve exclusão de dados nem de banco.

## 6. Validação de isolamento — critério de bloqueio

O PR #155 só pode ser considerado para merge quando todos estes pontos tiverem evidência:

1. Cadastro e login reais funcionando, sem `NameError`.
2. Toda leitura e escrita privada usar o UUID da sessão validada no servidor.
3. Duas contas de teste: A não lista, abre, altera nem apaga conversa, memória, arquivo, projeto ou agenda de B, mesmo conhecendo o id.
4. Logout, expiração e token adulterado bloqueiam as rotas privadas.
5. Frontend envia a sessão da conta e não reaproveita histórico local de outro usuário.
6. CI e smoke mobile/desktop verdes.

Nenhum desses critérios de isolamento entre duas contas foi satisfeito nesta validação.

## 7. Plano em fases

1. **Estabilidade em produção.** Confirmar deploy do SHA `15ee95a` e repetir `/health`, `/api/search` e `/api/chat`. Se o auto-deploy não publicar, tratar a integração Render/GitHub da issue #113.
2. **Isolamento.** A frente de segurança deve corrigir o hasher, ligar o UUID autenticado às consultas e provar o cruzamento com duas contas. Só então reavaliar o PR #155.
3. **Assistente e conhecimento.** Prompt corporativo, streaming, memória por conversa, RAG com citações e recusa honesta. Fica com a frente do assistente.
4. **Redesign.** Tokens laranja, tema claro/escuro e mobile. Fica com as frentes de frontend e consistência visual.
5. **Módulos corporativos.** Diagnóstico, treinamentos, ocorrências, indicadores e relatórios só com dados reais.
6. **Banco.** Backup verificado e plano de continuidade antes de 18/01/2027.

## 8. Limites desta auditoria

- Não houve acesso ao painel Render nem às variáveis privadas.
- Não houve SQL em produção.
- A busca local no Lite do DuckDuckGo funcionou neste ambiente; isso não prova que o IP do Render obterá o mesmo resultado depois do deploy.
- A qualidade do assistente foi medida com três perguntas reais em produção, não com uma bateria completa.
