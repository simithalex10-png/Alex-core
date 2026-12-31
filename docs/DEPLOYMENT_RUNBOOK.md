# Runbook de implantação do ALEX CORE

## Fonte da verdade

- Repositório: `simithalex10-png/Alex-core`
- Branch de produção: `main`
- Serviço Render: `alex-core-ve51`
- URL pública: `https://alex-core-ve51.onrender.com`
- Endpoint de saúde: `/health`

## Política de deploy automático

O Blueprint em `render.yaml` declara `autoDeployTrigger: commit` e `healthCheckPath: /health`. O serviço deve publicar cada commit da `main`. Pull requests precisam passar no GitHub Actions antes do merge. A issue #113 permanece aberta: em 23/12/2026 os pushes não geravam registros de deploy. Não considere o webhook saudável até um deploy do SHA exato da `main` chegar a `live`.

O workflow `Validate ALEX CORE` executa compilação de todos os módulos Python, a suíte de testes, validação de JavaScript, smoke HTTP local não destrutivo e smoke de navegador. Um run bem-sucedido de pull request não prova que o commit mesclado da `main` passou; confira o workflow de push do commit exato.

## Verificação de release

Depois de integrar na `main`:

1. Confirme que o workflow de push do commit exato da `main` terminou com sucesso.
2. Confirme que o Render iniciou um deploy desse mesmo commit.
3. Confirme que o deploy chegou a `live`.
4. Execute `python scripts/smoke_http.py --base-url https://alex-core-ve51.onrender.com --expect-commit <SHA> --require-backup-route`.
5. Confira `/health` com HTTP 200. Depois desta alteração de código, o JSON inclui `commit` quando o Render expõe `RENDER_GIT_COMMIT`.
6. Compare o `index.html` e o CSS publicados com os arquivos da `main`.
7. Revise os logs de inicialização, worker e PostgreSQL. Os logs estruturados não devem conter senha, token, prompt ou IP.

O smoke de produção só deve ser repetido depois que o Render publicar a `main`.

## Última versão observada em produção

Auditoria de 31/12/2026, 09:35 UTC:

- `main` naquela verificação: `15ee95ae610677ac9da9da2ea2dbf6b746f039c7` (merge da PR #157). A `main` atual, após a PR #173, é `ef55d4286c4d4dd770d78df37a43190130fb0bfe`.
- CI de push de `15ee95a`: sucesso (`Validate ALEX CORE`, run 52940255066).
- Produção: `GET /health` retornou HTTP 200 com `{"status":"ok","service":"ALEX CORE"}`, sem campo `commit`.
- `index.html` e `alex-core-redesign.css` publicados coincidem com o commit `ae68dc74400fd41338227e541ae9959f7031a747`, não com a `main` atual.
- `GET /api/admin/database/backup` retornou HTTP 404, rota introduzida depois de `ae68dc7`.
- `GET /api/search?q=alex` retornou HTTP 502.

A aplicação publicada não corresponde à `main` atual. A confirmação definitiva do SHA live no painel Render continua sendo ação do administrador.

## Solução de problemas

Se os checks do GitHub passarem e nenhum deploy Render aparecer:

- Abra o serviço Render `alex-core` (`alex-core-ve51`) e confirme **Settings → Build & Deploy**: repositório `simithalex10-png/Alex-core`, branch `main`, **Auto-Deploy = Yes**.
- No GitHub, confirme **Settings → GitHub Apps → Render** com acesso a este repositório e **Settings → Webhooks** com entrega recente do Render em HTTP 2xx.
- Inspecione **Events** no Render em busca de commits ignorados, checks ausentes, builds falhos ou ausência de deploy após o último merge na `main`.
- Se os pushes na `main` não criarem deploy, use **Manual Deploy → Deploy latest commit** e depois verifique o SHA live. Produção parada em commit antigo não repara o webhook; reconecte a integração GitHub depois do deploy manual.

## Autenticação administrativa

O backend exige `ALEX_ACCESS_PASSWORD_HASH` (Argon2id) e `ALEX_SESSION_SIGNING_KEY` independente, com pelo menos 32 caracteres. O valor legado `ALEX_ACCESS_PASSWORD` é ignorado. Mantenha os dois valores obrigatórios apenas no ambiente privado do Render. O Blueprint usa `sync: false` para que uma sincronização não rotacione nem sobrescreva esses segredos. `ALEX_AUTOPILOT_GITHUB_TOKEN`, `GOOGLE_CLOUD_PROJECT` e `GOOGLE_SERVICE_ACCOUNT_JSON` também estão declarados como `sync: false`; precisam ser configurados manualmente para escrita no GitHub e TTS neural.

`GEMINI_API_KEY` é necessária para o chat e não está declarada no Blueprint. Configure-a somente no painel do Render.

## Limitações do worker e do banco

O worker de agentes roda no processo do serviço web. No plano gratuito, hibernação e reinício interrompem o polling; isso não é garantia 24/7. O plano gratuito também recusa `maxShutdownDelaySeconds` personalizado.

A instância PostgreSQL está em plano gratuito com prazo. Exporte ou migre os dados antes da data de expiração do provedor. Não assuma que o banco permanecerá disponível indefinidamente.

## Smoke checks

`scripts/smoke_http.py` faz apenas GET/HEAD. Não autentica, não envia chat, não grava dados e não altera o Render. Use-o no CI local e, depois do deploy, contra a URL de produção.
