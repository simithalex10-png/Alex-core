# ALEX CORE — registro vivo de auditoria

Última atualização: 31/12/2026 (UTC)  
Repositório: `simithalex10-png/Alex-core`  
Baseline desta versão: `main` em `fa86531b961d463860c28ae70b9c6fdfdc37df66`  
(`Merge pull request #168 from simithalex10-png/cursor/fix-search-502-deploy-audit-2205`)  
Produção observada: `https://alex-core-ve51.onrender.com`

Este arquivo é o log único da auditoria atual. A versão anterior na `main`, integrada pela PR #158, permanece como fonte dos fatos de produção e da validação da PR #155. A PR #168 acrescentou a seção 9 de rechecagem; essa seção é preservada abaixo. Esta revisão mantém o baseline, as regras de evidência, as tabelas por severidade e as seções abertas. Código integrado, CI aprovado e serviço publicado são estados distintos.

## 1. Regras de evidência

- Registrar somente fatos verificados: leitura de código, documentos já versionados, estado de PRs/issues no GitHub, resultado de CI do SHA citado e checagens de produção com HTTP/status observados.
- Não inventar resultado de teste, deploy, backup, credencial ou comportamento de produção.
- Ausência de evidência fica em **Desconhecido / não verificado**.
- PR aberto, inclusive rascunho, não conta como correção na `main`.
- A PR [#155](https://github.com/simithalex10-png/Alex-core/pull/155) trata da fundação de contas e isolamento de autenticação. Ela permanece aberta, em rascunho, e **não** está concluída. Não deve ser mesclada como solução de privacidade.
- Documentos datados de 19/12/2026 a 23/12/2026 descrevem bases anteriores. Quando o código atual diverge, vale a `main` deste baseline.
- Achado registrado pela auditoria da PR #158 só entra aqui com a origem citada. Rechecagem posterior, quando feita, atualiza o estado sem apagar o registro anterior.

## 2. O que foi verificado

| Fonte | O que foi conferido |
|---|---|
| `docs/AUDITORIA.md` na `main` `727180f` | Versão da PR #158: arquitetura, produção, bloqueio da PR #155, prazo do PostgreSQL. |
| `main` `fa86531` | Merge da PR [#168](https://github.com/simithalex10-png/Alex-core/pull/168): correção de `/api/search` na `main` e seção 9 deste arquivo. Esta revisão não reexecutou a suíte da PR #168 e não rechecou produção depois desse merge. |
| `main` `3fbf8d8` | Merge da PR [#160](https://github.com/simithalex10-png/Alex-core/pull/160). Arquivos alterados: `docs/POSTGRES_DEPENDENCY_ASSESSMENT.md`, `docs/POSTGRES_BACKUP_RESTORE.md`, scripts de backup/restore, `database_backup.py`, testes de backup, `README.md` e `validate.yml`. Esta revisão não reexecutou a suíte da PR #160. |
| `docs/EXECUTION_STATUS.md` | Última atualização 23/12/2026; SHA citado `16a7addf84851cf862ad612e8fab424b24bcc900`. Defasado em relação à `main` atual. |
| `docs/SECURITY_AUDIT.md` | Controles administrativos descritos; conferidos no código de `servidor.py`. |
| `docs/BACKEND_API_AUDIT_TEAM_02.md` | Auditoria histórica de 22/12/2026 sobre `c9422c5`. |
| `docs/DATABASE_MEMORY_AUDIT.md` | Auditoria de 22/12/2026. O literal `owner` continua no código atual. Catálogo real do PostgreSQL não foi reconsultado. |
| `docs/FRONTEND_INTERFACE_AUDIT.md` | Auditoria de 22/12/2026. A navegação principal mudou. |
| Código da `main` | Autenticação administrativa, rotas públicas e protegidas, persistência com `owner_id`, ausência de `/api/account`, scripts de backup, navegação de `index.html`. A PR #158 só alterou este documento. |
| Branch da PR #155 (`1bbd2c1`) | `_HASher` definido e `_Hasher` usado em `user_accounts.py`. Cadastro/login referenciam o nome inexistente `_Hasher`. |
| GitHub | PRs abertas #136, #139, #141, #155, #156, #159, #161, #162, #163, #164, #165, #166 e #167; issues abertas #11, #112, #113 e #115. As PRs #160 e #168 estão mescladas. |
| Produção, 31/12/2026 | Rechecagens HTTP anteriores: `/health`, `/api/search`, HTML inicial, `GET /api/conversations` sem sessão, `GET /api/account/me`. Smoke imediatamente após o merge da PR #160: `/health`, `/api/admin/database/backup`, `/api/search`. |

CI observado para `15ee95ae610677ac9da9da2ea2dbf6b746f039c7` (merge da PR #157):

- Job `validate`: conclusão `success`. Log: `Ran 484 tests in 10.859s` e `OK`. Smoke de navegador aprovado.
- O job sobe o servidor de teste com `DATABASE_URL` e `GEMINI_API_KEY` vazios. Esse CI não comprova PostgreSQL de produção nem provedores reais.

A auditoria da PR #158 registrou `python3 -m unittest discover -s tests -q` na `main` então atual: **484 testes, OK**. Esta revisão não reexecutou essa suíte local.

O job `validate` do SHA `3fbf8d8` ainda estava `in_progress` na última consulta desta revisão. Esta revisão não registra resultado de CI desse SHA.

## 3. Mapa da arquitetura atual

Fatos preservados da versão da `main` integrada pela PR #158, conferidos de novo no código quando indicado.

| Camada | Evidência | Estado observado |
|---|---|---|
| Processo | `servidor.py`, `ThreadingHTTPServer` | Um processo Python serve HTML, CSS, JS e API |
| Frontend | `index.html` + `alex-core-redesign.css` | SPA em um único HTML; navegação Início, Chat, Projetos, Memória, Arquivos, Ferramentas, Agentes, Agenda, Configurações, Administração |
| Banco | `render.yaml` → `DATABASE_URL` de `alex-core-memory` | PostgreSQL; schema criado em `ensure_db_schema()` |
| Auth atual | Argon2id + `X-Alex-Session` | Senha administrativa única; chat público |
| IA | `gemini_provider.py` e demais provedores | A auditoria da PR #158 registrou produção respondendo com `gemini-3.5-flash-lite` |
| Conhecimento | `knowledge_core.py` | Busca lexical por sobreposição de termos; não há embeddings |
| Arquivos | `alex_files` + `asset_storage.py` | Upload autenticado; extração/RAG no chat ainda não está no fluxo principal |
| CI | `.github/workflows/validate.yml` | unittest, compile, JS e smoke Playwright |
| Deploy | `render.yaml` `autoDeployTrigger: commit` | Merge na `main` deveria publicar; a produção ainda não refletiu o SHA novo nas rechecagens de 31/12/2026 |

Produção depende do PostgreSQL `alex-core-memory`. Sem ele, memória, conversas persistentes, arquivos, projetos, agenda e agentes perdem persistência. O plano Free tem expiração informada para **2027-01-18 18:02:22 UTC**. Nenhum dump, restore ou troca de banco foi executado nesta revisão. A allowlist externa do banco continua sendo um limite já registrado em auditorias anteriores.

## 4. Achados por severidade

### P0 — continuidade e preservação

| ID | Achado | Evidência | Estado em 31/12/2026 |
|---|---|---|---|
| A-P0-01 | Prazo do PostgreSQL Free `alex-core-memory` informado para **18/01/2027 18:02:22 UTC**. | `docs/DATABASE_MEMORY_AUDIT.md`, `docs/POSTGRES_BACKUP_RESTORE.md`, `docs/EXECUTION_STATUS.md`, versão da PR #158, issue [#112](https://github.com/simithalex10-png/Alex-core/issues/112) ainda aberta. | Painel Render **não** reconsultado. Issue continua aberta. |
| A-P0-02 | Backup restaurável independente ainda não comprovado. | Scripts `scripts/backup_postgres.sh` e `scripts/restore_postgres.sh`. `GET /api/admin/database/backup` autenticado na `main`. A PR #160 endureceu os scripts e acrescentou `docs/POSTGRES_DEPENDENCY_ASSESSMENT.md`. Smoke de produção após o merge da PR #160: `GET /api/admin/database/backup` HTTP **404**, `{"error": "Rota não encontrada.", "status": 404}`. | Código de backup na `main`. A rota administrativa ainda não aparece em produção. Restore de produção não comprovado. |

### Alta

| ID | Achado | Evidência | Estado em 31/12/2026 |
|---|---|---|---|
| A-A-01 | Persistência continua no proprietário literal `owner`. Não há isolamento multiusuário. | `agent_store.py` (`OWNER = "owner"`), `servidor.py` e módulos criativos. `GET /api/account/me` em produção: HTTP 404, `Rota não encontrada`. | Aberto na `main`. A PR #155 **não** fecha este item. |
| A-A-02 | A PR #155 não isola histórico por usuário. Cadastro real quebra: `_HASher` está definido e o código chama `_Hasher`, o que produz `NameError: name '_Hasher' is not defined`. Conversas continuam no escopo fixo `owner`. | Versão da `main` da PR #158: validação no SHA `1bbd2c1`; `python3 -m unittest tests.test_user_accounts -v` → 5 testes, OK; `user_accounts.register(...)` → `NameError`; 39 literais `"owner"` em `servidor.py` da branch; `db_list_conversations` ainda filtra `owner_id` com `"owner"`; frontend da branch sem `/api/account` e sem `X-Alex-User-Session`. Esta revisão conferiu no fonte da branch: `_HASher = PasswordHasher()` e usos de `_Hasher.hash` / `_Hasher.verify`. Os 5 testes cobrem rejeição de entrada inválida; não criam duas contas nem tentam leitura cruzada. | PR #155 aberta, rascunho, **não concluída**. Não mesclar. |
| A-A-03 | Superfície pública sem sessão administrativa: `POST /api/chat`, `POST /api/live/session`, `POST /api/voice/synthesize`, `POST /api/frieren/action`, `GET /api/search`, `GET /api/live/voices`, `GET /health`. | `servidor.py`. A auditoria da PR #158 registrou `POST /api/chat` em produção com HTTP 200 e resposta real do Gemini (`gemini-3.5-flash-lite`). Esta revisão não repetiu o POST de chat. | Chat público permanece no código. Qualidade da resposta de produção: ver A-M-08. |
| A-A-04 | Produção ainda não refletiu a `main` após a PR #157 nem após a PR #160. | Rechecagens anteriores: `GET /health` HTTP 200; `GET /api/search?q=Render%20PostgreSQL` HTTP 502; HTML com `Conversa com a Frieren` e `#companion` ativo. Smoke imediatamente após o merge da PR #160 em `https://alex-core-ve51.onrender.com`: `GET /health` HTTP **200**, `{"status":"ok","service":"ALEX CORE"}`; `GET /api/admin/database/backup` HTTP **404**, `{"error": "Rota não encontrada.", "status": 404}`; `GET /api/search?q=Render%20PostgreSQL` HTTP **502**, `{"error": "A pesquisa online está indisponível no momento.", "status": 502}`. Issue [#113](https://github.com/simithalex10-png/Alex-core/issues/113) continua aberta. | SHA `live` exato continua **desconhecido**. Merge na `main` não equivale a deploy. |

### Média

| ID | Achado | Evidência | Estado em 31/12/2026 |
|---|---|---|---|
| A-M-01 | Lockout administrativo e rate limit são locais ao processo. | `AUTH_LOCKOUT_*`, `CHAT_RATE_BUCKETS` em `servidor.py`; `docs/SECURITY_AUDIT.md`. | Aberto. Sem armazenamento compartilhado. |
| A-M-02 | Schema sobe com `CREATE TABLE IF NOT EXISTS` / `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`. Não há `schema_migrations` nem `FOREIGN KEY` no código Python pesquisado. | `docs/DATABASE_MEMORY_AUDIT.md`; busca em `*.py` da `main`. | Aberto no código. Catálogo real do banco não inspecionado. |
| A-M-03 | Histórico de conversa em JSONB regrava o documento inteiro. | `docs/DATABASE_MEMORY_AUDIT.md`; conversas em `servidor.py`. | Sem teste de concorrência neste log. |
| A-M-04 | Retenção automática de `alex_security_audit` ainda não definida. IP é dado operacional sensível. | `docs/SECURITY_AUDIT.md`; allowlist de eventos em `servidor.py`, incluindo `database_backup_download`. | Aberto. |
| A-M-05 | Fallback residual `frieren-default` na sincronização do histórico ao vivo. | `index.html`: o fluxo Live ainda usa `activeCharacter()?.id\|\|'frieren-default'`. O chat principal da `main` já usa `alex-core-default` após a PR #157. | Observação de código. Produção ainda serve HTML anterior. |
| A-M-06 | Documentos operacionais defasados em relação à `main`. | `EXECUTION_STATUS.md` para em 23/12/2026 / `16a7add`. `FRONTEND_INTERFACE_AUDIT.md` descreve a navegação antiga. | Este log é a referência do estado atual. |
| A-M-07 | Integrações externas (TTS neural Vertex, Live, Veo/GCS, GPU, token GitHub do Autopilot) não comprovadas de ponta a ponta. | `EXECUTION_STATUS.md`, issue [#115](https://github.com/simithalex10-png/Alex-core/issues/115), README. | Presença de código/docs não prova credencial nem áudio real. O chat de produção com Gemini foi registrado pela PR #158; esta revisão não repetiu esse POST. |
| A-M-08 | Chat profissional em produção, na medição da PR #158, inventou procedimento, não tinha o índice de avarias pedido e devolveu `citations: null`. | Versão da `main` integrada pela PR #158, seção 4.2. Três perguntas reais; não é bateria completa. | A PR #157 alterou o prompt padrão na `main`. Isso não foi confirmado em produção. Esta revisão não repetiu as três perguntas. |
| A-M-09 | Página Ferramentas permanece `INTEGRAÇÃO PENDENTE`. Base de conhecimento administrativa não devolve citações no chat principal. Módulos corporativos (diagnóstico, treinamentos, ocorrências, indicadores, relatórios) não existem como fluxos completos. | `index.html` da `main`; versão da PR #158, seção 4.4. | Aberto. |
| A-M-10 | Rotas privadas sem sessão recusam acesso, mas o escopo autenticado continua sendo o proprietário único `owner`. | Rechecagem desta revisão: `GET /api/conversations` sem sessão → HTTP 401, `Acesso protegido`. Versão da PR #158 já registrava o mesmo 401. | Não é isolamento entre colaboradores. |

### Baixa

| ID | Achado | Evidência | Estado em 31/12/2026 |
|---|---|---|---|
| A-B-01 | Árvore da `main` sem arquivos `.vrm`, `.glb` ou `.gltf`. | `git ls-tree`; issue [#11](https://github.com/simithalex10-png/Alex-core/issues/11) aberta. Runtime 3D da página principal é pulado (`3d0650e`). Áreas legadas de personagem e estúdio privado continuam no HTML, fora da navegação principal da `main`. | Avatar final continua não validado. Produção ainda exibe `#companion` ativo. |
| A-B-02 | CI de backend/smoke não cobre aceite manual em produção, iPhone real nem carga. | Workflow `validate.yml`; log do job `validate` em `15ee95a`. | Limite conhecido da suíte. |
| A-B-03 | Actions `checkout@v4`, `setup-node@v4` e `setup-python@v5` geram aviso de Node.js 20 no runner. | Log do job `validate` em `15ee95a`. | Aviso; aquele job concluiu com sucesso. |

## 5. Já corrigido ou presente na `main`

Estes itens estão no código da `main`. Não equivalem a publicação confirmada. A produção rechecada em 31/12/2026 ainda não mostrou o frontend da PR #157.

### Segurança administrativa (código conferido)

- Senha administrativa somente por hash Argon2id (`ALEX_ACCESS_PASSWORD_HASH`); texto puro legado não autentica.
- `ALEX_SESSION_SIGNING_KEY` com mínimo de 32 caracteres; falta de hash ou chave falha fechado.
- Sessão com nonce, HMAC-SHA256 e TTL de 8 horas (`28800` s).
- Bootstrap de senha só em `/api/status`; demais operações usam `X-Alex-Session`.
- Lockout progressivo e trilha `alex_security_audit`.
- Rotas de memória, conversas, personagens, projetos, arquivos, agenda, agentes, backup administrativo e editor privado chamam `require_access()`.
- `GET /api/conversations` sem sessão em produção: HTTP 401.

### Contratos HTTP e suíte

- Testes `tests/test_api_http_contract.py` e `tests/test_frontend_api_response_contract.py` estão na árvore.
- CI da `main` em `15ee95a`: 484 testes `unittest` OK; smoke mobile/desktop OK.
- PR [#157](https://github.com/simithalex10-png/Alex-core/pull/157) integrada: parser de pesquisa web com fallback Lite/HTML e identidade padrão `alex-core-default` no chat principal. A auditoria da PR #158 registrou teste local após a correção: 6 resultados, o primeiro `https://render.com/docs/postgresql`. Essa busca local não prova o IP do Render.
- PR [#158](https://github.com/simithalex10-png/Alex-core/pull/158) integrada: primeira versão deste arquivo, com produção e bloqueio da PR #155.
- PR [#160](https://github.com/simithalex10-png/Alex-core/pull/160) integrada em `3fbf8d88b47003c5c64109cfc2fb7ca2b34cd36f`: avaliação da dependência PostgreSQL e endurecimento dos scripts de backup/restore. Merge na `main` não equivale a deploy; o smoke posterior ainda mostrou backup 404 e pesquisa 502.
- PR [#168](https://github.com/simithalex10-png/Alex-core/pull/168) integrada em `fa86531b961d463860c28ae70b9c6fdfdc37df66`: parser de pesquisa com cabeçalhos de navegador, tratamento de desafio DuckDuckGo e fallback Bing; seção 9 acrescentada a este arquivo. Merge na `main` não equivale a deploy. Esta revisão não rechecou `/api/search` em produção depois desse merge.

### Workspace posterior a 23/12/2026

Commits na `main` depois de `16a7add`, ainda não refletidos em `EXECUTION_STATUS.md`: redesign do workspace; módulos persistentes de memória, agentes, projetos, arquivos e agenda; dashboard e pesquisa global; download administrativo de backup; ajustes de TTS; PR #157; PR #158 (somente documentação); PR #160 (avaliação PostgreSQL e endurecimento de backup).

## 6. O que funciona em produção (checagens registradas)

Preservado da versão da `main` e rechecado nesta revisão quando indicado.

- `GET /health`: HTTP 200, `{"status":"ok","service":"ALEX CORE"}`. Rechecado nesta revisão.
- `POST /api/chat`: a PR #158 registrou HTTP 200 e resposta real do Gemini (`gemini-3.5-flash-lite`). Esta revisão não repetiu o POST.
- Chat sem chave, em teste local anterior registrado pela PR #157/#158: HTTP 502 com erro honesto.
- Rotas privadas sem sessão: HTTP 401. Rechecado nesta revisão em `GET /api/conversations`.
- `GET /api/account/me`: HTTP 404. Rechecado nesta revisão.
- `GET /api/search?q=Render%20PostgreSQL`: HTTP 502. Rechecado nesta revisão. A pesquisa em produção continua indisponível.

Smoke imediatamente após o merge da PR #160, rechecado nesta revisão:

- `GET /health`: HTTP 200, `{"status":"ok","service":"ALEX CORE"}`.
- `GET /api/admin/database/backup`: HTTP 404, `{"error": "Rota não encontrada.", "status": 404}`.
- `GET /api/search?q=Render%20PostgreSQL`: HTTP 502, `{"error": "A pesquisa online está indisponível no momento.", "status": 502}`.

## 7. PRs abertas

Nenhuma destas PRs está na `main`. Não descrever como concluídas.

| PR | Estado | Título | Nota para este log |
|---|---|---|---|
| [#155](https://github.com/simithalex10-png/Alex-core/pull/155) | Aberta, rascunho, WIP | Add secure multi-user account foundation for private history | Fundação de contas. Cadastro quebra com `NameError` de `_Hasher`. Conversas seguem em `owner`. **Não concluída. Não mesclar.** |
| [#156](https://github.com/simithalex10-png/Alex-core/pull/156) | Aberta, rascunho | Shopee-inspired professional orange design system | Camada visual. Fora da `main`. |
| [#141](https://github.com/simithalex10-png/Alex-core/pull/141) | Aberta | Fidelidade visual navy e laranja | Continua aberta; não reavaliada neste rebase. |
| [#139](https://github.com/simithalex10-png/Alex-core/pull/139) | Aberta | Professional AI workspace and retire Frieren UI | Continua aberta; não reavaliada neste rebase. |
| [#136](https://github.com/simithalex10-png/Alex-core/pull/136) | Aberta, rascunho | Expand Autopilot with guarded source patch tools | Fora da `main`. |
| [#161](https://github.com/simithalex10-png/Alex-core/pull/161) | Aberta | harden headers, connector limits and private editor origin | Fora da `main`. Não reavaliada neste rebase. |
| [#162](https://github.com/simithalex10-png/Alex-core/pull/162) | Aberta | Extrair texto real da biblioteca e indexar a busca | Fora da `main`. Não reavaliada neste rebase. |
| [#163](https://github.com/simithalex10-png/Alex-core/pull/163) | Aberta | contrato de evidência, RAG com citações e streaming real | Fora da `main`. Não reavaliada neste rebase. |
| [#164](https://github.com/simithalex10-png/Alex-core/pull/164) | Aberta | reforçar suíte com lacunas de OmniBrain, PWA, HTTP e viewports | Fora da `main`. Não reavaliada neste rebase. |
| [#165](https://github.com/simithalex10-png/Alex-core/pull/165) | Aberta | corrigir contratos HTTP, status e corpos de erro JSON | Fora da `main`. Não reavaliada neste rebase. |
| [#166](https://github.com/simithalex10-png/Alex-core/pull/166) | Aberta | Auditoria de CI/CD: smoke HTTP, logs estruturados e runbook | Fora da `main`. Não reavaliada neste rebase. |
| [#167](https://github.com/simithalex10-png/Alex-core/pull/167) | Aberta | consistência visual laranja corporativa com temas claro e escuro | Fora da `main`. Não reavaliada neste rebase. |
| [#159](https://github.com/simithalex10-png/Alex-core/pull/159) | Aberta | docs: registro vivo de auditoria (baseline da main) | Esta revisão. Sem merge. |

### Critério de bloqueio da PR #155

Preservado da versão da `main`. A PR #155 só pode ser considerada para merge quando todos estes pontos tiverem evidência:

1. Cadastro e login reais funcionando, sem `NameError`.
2. Toda leitura e escrita privada usar o UUID da sessão validada no servidor.
3. Duas contas de teste: A não lista, abre, altera nem apaga conversa, memória, arquivo, projeto ou agenda de B, mesmo conhecendo o id.
4. Logout, expiração e token adulterado bloqueiam as rotas privadas.
5. Frontend envia a sessão da conta e não reaproveita histórico local de outro usuário.
6. CI e smoke mobile/desktop verdes.

Nenhum desses critérios de isolamento entre duas contas foi satisfeito na validação registrada. A PR #155 permanece **não concluída**.

## 8. Desconhecido / não verificado

- SHA atualmente `live` no Render `alex-core-ve51`.
- Painel Render, variáveis privadas, snapshots, PITR e allowlist atuais do PostgreSQL.
- Catálogo real (`pg_tables`, constraints, índices, FKs, tamanhos).
- Restore independente bem-sucedido.
- Credenciais e cotas de Vertex TTS, Live, Veo/GCS e GPU.
- Presença atual de `GOOGLE_CLOUD_PROJECT`, `GOOGLE_SERVICE_ACCOUNT_JSON` e `ALEX_AUTOPILOT_GITHUB_TOKEN` no Render.
- Teste autenticado ponta a ponta de cada rota protegida em produção.
- Isolamento entre personagens no banco real.
- Conteúdo e CI atualizados das PRs #136, #139, #141, #156, #161, #162, #163, #164, #165, #166 e #167.
- Resultado final do job `validate` no SHA `3fbf8d8` (ainda `in_progress` na última consulta desta revisão).
- SHA `live` do processo Python em produção.
- Nova medição da qualidade do chat em produção após a PR #157.

## 9. Seções à espera de outras auditorias

| Seção | Estado neste log | Aguarda |
|---|---|---|
| 9.1 Segurança, autenticação e isolamento | Baseline administrativo, superfície pública e bloqueio da PR #155 (`_Hasher` / `owner`). Isolamento **não** concluído. | Correção da PR #155 por outro trabalho; prova com duas contas. |
| 9.2 Backend e contratos HTTP | Contratos históricos, CI de `15ee95a` e 401/404 de produção. Sem reteste rota a rota autenticado. | Auditoria de backend/API na `main` atual. |
| 9.3 Banco, memória e backup | Literal `owner`, schema implícito e prazo Free. PR #160 mesclada na `main`. Restore não comprovado. Smoke pós-merge: backup 404. | Restore independente; confirmação do prazo 18/01/2027 no painel; deploy da rota de backup. |
| 9.4 Frontend e interface | Navegação da `main` e HTML de produção ainda com `#companion` ativo. | Auditoria de interface no workspace atual e confirmação do deploy. |
| 9.5 Produção, deploy e integrações | Smoke após o merge da PR #160: `/health` 200; backup 404; `/api/search` 502. Issues #112, #113, #115 e #11 abertas. | Confirmação do SHA live, TTS, Autopilot e asset 3D. |
| 9.6 Testes e regressão | CI `15ee95a` e 484 testes registrados. Sem nova suíte local nesta revisão. | Resultados novos só com log, SHA e comando. |
| 9.7 Assistente e conhecimento | Chat de produção responde; citações ausentes na medição da PR #158. | Frente do assistente; RAG com citações. |

## 10. Fontes históricas (não substituem este log)

- [EXECUTION_STATUS.md](EXECUTION_STATUS.md)
- [SECURITY_AUDIT.md](SECURITY_AUDIT.md)
- [ADMIN_AUTH_SECURITY.md](ADMIN_AUTH_SECURITY.md)
- [BACKEND_API_AUDIT_TEAM_02.md](BACKEND_API_AUDIT_TEAM_02.md)
- [DATABASE_MEMORY_AUDIT.md](DATABASE_MEMORY_AUDIT.md)
- [FRONTEND_INTERFACE_AUDIT.md](FRONTEND_INTERFACE_AUDIT.md)
- [ARCHITECTURE_AUDIT_TEAM_01.md](ARCHITECTURE_AUDIT_TEAM_01.md)
- [MISSION_16_AUDIT.md](MISSION_16_AUDIT.md)
- [POSTGRES_BACKUP_RESTORE.md](POSTGRES_BACKUP_RESTORE.md)
- [DEPLOYMENT_RUNBOOK.md](DEPLOYMENT_RUNBOOK.md)
- [POSTGRES_DEPENDENCY_ASSESSMENT.md](POSTGRES_DEPENDENCY_ASSESSMENT.md) — avaliação integrada pela PR #160
- Versão de `docs/AUDITORIA.md` integrada pela PR #158 na `main` `727180f`

## 11. Como atualizar

1. Partir da `main` mais recente e citar o SHA.
2. Acrescentar achado só com evidência (arquivo/linha, PR, issue, log de CI ou observação de produção identificada).
3. Mover item para a seção 5 somente depois de estar na `main`.
4. Manter a PR #155 na seção 7 enquanto estiver aberta. Não marcá-la como concluída.
5. Não apagar fatos já verificados; marcar o novo estado e a data.
6. Não substituir este arquivo por um relatório paralelo.

## 12. Histórico deste documento

| Data (UTC) | SHA da `main` | Alteração |
|---|---|---|
| 31/12/2026 | `15ee95ae610677ac9da9da2ea2dbf6b746f039c7` | Versão da PR #158: produção, estabilidade e validação da PR #155. |
| 31/12/2026 | `15ee95ae610677ac9da9da2ea2dbf6b746f039c7` | Estrutura do log vivo e baseline de código/CI, na PR #159, antes do merge da PR #158. |
| 31/12/2026 | `727180ff5078c068d88f2746cf99649e8ad596f4` | Rebase da PR #159. Um único `docs/AUDITORIA.md`: fatos da `main` preservados, com regras de evidência, severidade e seções abertas. Sem alteração de código da aplicação. |
| 31/12/2026 | `3fbf8d88b47003c5c64109cfc2fb7ca2b34cd36f` | Rebase da PR #159 após o merge da PR #160. Smoke de produção: `/health` 200, backup 404, `/api/search` 502. Sem alteração de código da aplicação. |
| 31/12/2026 | `fa86531b961d463860c28ae70b9c6fdfdc37df66` | Rebase da PR #159 após o merge da PR #168. Baseline do log vivo preservado; seção 9 da `main` preservada. PR #155 continua não concluída. Sem alteração de código da aplicação. |

## 9. Rechecagem em 2026-12-31 09:38 UTC

### 9.1 Por que a produção não serve o SHA da `main`

Na rechecagem das 09:38 UTC, `main` estava em `727180ff5078c068d88f2746cf99649e8ad596f4` (merge do PR #158). O workflow `Validate ALEX CORE` do merge anterior `15ee95a` concluiu com sucesso. Depois disso a `main` avançou para `3fbf8d8` com o PR #160. A produção precisa publicar o SHA atual da `main`, não um commit intermediário.

A produção `https://alex-core-ve51.onrender.com` continuou no código anterior:

- HTML ainda contém `Conversa com a Frieren` e `<section class="page active" id="companion">`.
- `GET /api/search?q=Render%20PostgreSQL` respondeu HTTP 502.
- `GET /api/account/me` respondeu HTTP 404, o que é esperado porque o PR #155 não está na `main`.
- `GET /health` respondeu HTTP 200.

O que o repositório mostra:

- `render.yaml` aponta o serviço `alex-core`, branch implícita do Blueprint, `autoDeployTrigger: commit`, `healthCheckPath: /health`.
- Os deployments do GitHub para esse SHA são só `github-pages`. Não há deployment Render registrado.
- O status combinado do commit `727180f` não trouxe status do Render.
- A listagem de webhooks do repositório foi recusada com HTTP 403 para esta integração. Não foi possível confirmar se o hook do Render existe ou se a última entrega falhou.
- Não há `RENDER_API_KEY` nem deploy hook neste ambiente. O painel Render não foi aberto.

Conclusão: o build da `main` no GitHub Actions não é o bloqueio observado. A produção não recebeu os merges `#157` e `#158`. Isso é compatível com a issue #113: o gatilho GitHub → Render não está publicando, mesmo com `autoDeployTrigger: commit` no Blueprint. Não dá para distinguir daqui entre auto-deploy desligado no painel, webhook desconectado, branch errada no serviço ou build falho sem registro no GitHub. O `render.yaml` sozinho não prova o estado do serviço live.

Ação necessária no painel, por quem tem acesso à conta Render:

1. Abrir o serviço web `alex-core` (URL `alex-core-ve51`) em https://dashboard.render.com.
2. Em **Events**, conferir se existe deploy para `727180f` ou para `15ee95a`. Se não existir nenhum evento depois de 31/12/2026 09:32 UTC, o push da `main` não chegou ao Render.
3. Em **Settings → Build & Deploy**, confirmar:
   - repositório `simithalex10-png/Alex-core`;
   - branch `main`;
   - **Auto-Deploy = Yes**;
   - se o Auto-Deploy estiver **Off**, ligar.
4. Em GitHub, no repositório `simithalex10-png/Alex-core`: **Settings → Webhooks** e **Settings → GitHub Apps → Render**. O app precisa ter acesso a este repositório, e a última entrega do webhook precisa ser HTTP 2xx.
5. Como o auto-deploy não publicou os merges recentes, usar **Manual Deploy → Deploy latest commit** no mesmo serviço e esperar o estado `live` no SHA atual da `main`.
6. Depois do deploy, conferir `/health`, o HTML (`Conversa com o ALEX CORE`, sem `#companion` ativo) e `/api/search`.

Nenhuma variável nova é necessária para publicar o código atual. `ALEX_ACCESS_PASSWORD_HASH` e `ALEX_SESSION_SIGNING_KEY` já são exigidas pelo serviço em execução, porque `/health` responde e o login administrativo já existia.

### 9.2 Pesquisa 502

A correção do PR #157 está na `main`, mas a produção ainda executa o parser antigo, então o 502 público continua até o deploy.

Nesta rechecagem, o DuckDuckGo passou a devolver HTTP 202 e `anomaly.js` também no endpoint Lite, e o HTML clássico só respondeu com resultados quando o `User-Agent` parecia um navegador. Pouco depois, os dois endpoints DuckDuckGo passaram a recusar também esse agente. `search_web` agora:

- envia cabeçalhos de navegador;
- tenta o HTML clássico, depois o Lite;
- trata HTTP 202 e página de desafio como falha e segue para o próximo endpoint;
- usa o HTML do Bing como fallback e decodifica o parâmetro `u=a1...` para a URL real.

Teste local depois dessa mudança: `GET /api/search?q=Render%20PostgreSQL` no servidor local devolveu resultados reais. Isso ainda precisa ser repetido em produção depois do deploy. O IP do Render pode receber bloqueio diferente.

### 9.3 Isolamento do PR #155

O PR #155 continua aberto, em draft, no commit `1bbd2c1d64131e5c6e2e5625cf162203b685e3ee`. A revalidação encontrou o mesmo bloqueio:

- `user_accounts.py` define `_HASher` e chama `_Hasher.hash` / `_Hasher.verify`. Cadastro e login quebram com `NameError`.
- As rotas `/api/account/*` existem só nessa branch. A `main` não as expõe.
- A persistência da `main` continua com `owner_id = 'owner'` em 39 pontos de `servidor.py`.
- O frontend da `main` não envia `X-Alex-User-Session`.

O PR #155 **não deve ser mesclado**. Isolamento entre duas contas ainda não foi demonstrado.
