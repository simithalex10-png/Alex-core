> **Auditoria histórica de 22/12/2026.** Este documento registra a base examinada `c9422c5fd4598f48bba7742eaec6d157734f1f19`, não o estado atual do repositório. Correções posteriores foram integradas pela main; consulte [EXECUTION_STATUS.md](EXECUTION_STATUS.md) e o histórico de PRs antes de tomar decisões operacionais.

# ALEX CORE — Equipe 02: Auditoria de Backend e Contratos HTTP

**Data:** 22/12/2026  
**Repositório:** simithalex10-png/Alex-core  
**Branch:** backend/team-02-api-hardening-2026-12-22  
**Base:** branch de auditoria da Equipe 01 (`audit/team-01-architecture-2026-12-22-r2`)  
**Produção:** nenhuma alteração, migração ou publicação foi executada.

## 1. Resumo

A auditoria encontrou 64 caminhos de API distintos declarados no backend e 45 caminhos literais usados pela interface principal. A comparação estática não encontrou caminhos literais do frontend sem correspondência no backend. Isso não comprova por si só método, autenticação, payload ou disponibilidade externa, mas elimina uma classe de chamadas apontando para endpoints inexistentes.

O problema de maior risco para o erro `Unexpected token '<'` estava na inconsistência do cliente HTTP: `readApiJson` detectava HTML, mas `adminRequest`, o bootstrap administrativo e vários fluxos específicos ainda chamavam `response.json()` diretamente. O frontend principal tinha 12 chamadas diretas a `.json()`; agora não há chamadas diretas desse tipo no arquivo principal.

O servidor também deixava métodos HTTP não implementados caírem no `send_error` padrão de `BaseHTTPRequestHandler`, que produz HTML. Uma chamada `PATCH` ou `OPTIONS` para uma rota `/api/` podia, portanto, devolver HTML em vez de erro JSON.

## 2. Diagnóstico do erro Unexpected token '<'

O erro ocorre quando a aplicação faz parsing JSON de uma resposta cujo corpo começa com HTML. Causas comuns:

1. A chamada foi encaminhada a um host/proxy que serviu a página da aplicação.
2. Um redirect terminou numa página HTML de login ou erro.
3. O método HTTP não está implementado e o servidor devolveu o erro HTML padrão.
4. O deploy ou a rota servida não corresponde à versão esperada.
5. Uma rota binária/HTML foi tratada incorretamente como JSON pelo cliente.

### Correções realizadas

- Centralizado o parsing de respostas JSON em `readApiJson`.
- A função agora verifica HTML, redirects, Content-Type, corpo vazio, JSON malformado e status HTTP.
- `adminRequest` e `requestStatus` usam o mesmo parser.
- Teste de provedor e polling de status podem inspecionar respostas HTTP de erro sem perder o JSON diagnóstico.
- Chat, pesquisa, criação de conceito visual, sessão Live e síntese de voz usam o parser central quando a resposta esperada é JSON.
- Downloads binários continuam sendo lidos como Blob; somente erros são interpretados como JSON.
- Removidas as chamadas diretas a `response.json()` do frontend principal.

A interface agora informa a rota/contexto e o status HTTP em vez de esconder a falha com um objeto genérico.

## 3. Auditoria de rotas

### Rotas consumidas pelo frontend principal

**Chat e identidade**
- `POST /api/chat`
- `POST /api/frieren/action`
- `GET /api/search`
- `POST /api/live/session`
- `POST /api/voice/synthesize`
- `GET /api/status`
- `GET /health`

**Administração e provedores**
- `POST /api/admin/chat`
- `POST /api/admin/adult/chat`
- `GET /api/admin/private/conversation`
- `GET /api/provider-routing`
- `GET /api/provider-telemetry`
- `POST /api/provider-test`

**Memória e personagens**
- `GET/POST/PUT/DELETE /api/memory`
- `GET /api/memory/history`
- `GET/POST/DELETE /api/characters`
- `GET/POST/DELETE /api/conversations`

**Agentes**
- `GET /api/agents`
- `GET /api/agents/tasks`
- `GET /api/agents/tools`
- `GET /api/agents/worker`
- `GET /api/agents/messages`
- `GET /api/agents/reviews`
- `GET /api/agents/plans`
- `POST /api/agents/tasks`
- `POST /api/agents/action`
- `POST /api/agents/control`

**Criação visual**
- `GET/POST/DELETE /api/creative/assets`
- `POST /api/creative/assets/primary`
- `POST /api/creative/assets/review`
- `GET /api/creative/characters`
- `GET /api/creative/characters/versions`
- `GET /api/creative/generations`
- `POST /api/creative/generations/review`
- `GET /api/creative/storage`
- `GET /api/creative/visual-memory/history`
- `POST /api/creative/pipeline/plan`
- `POST /api/creative/scenes/generate`
- `POST /api/images/generate`

**Vídeo e GPU**
- `GET /api/creative/video/providers`
- `GET/POST /api/creative/video-projects`
- `GET /api/creative/video-projects/versions`
- `POST /api/creative/video/generate`
- `GET /api/creative/video/tasks`
- `GET /api/creative/video/download`
- `GET /api/creative/gpu/pool`
- `GET/POST /api/creative/gpu/jobs`
- `GET /api/creative/gpu/jobs/download`

### Rotas internas adicionais do backend

O backend também declara endpoints internos para workers GPU (`heartbeat`, `claim`, `finish`), MCP, vozes Live, tags locais, evolução, pesquisa e conhecimento, perfil/memória/ferramentas de agentes e editor privado. Eles não são todos acionados diretamente pelo frontend principal.

### Contratos que não são JSON

Nem todo caminho com prefixo `/api/` deve retornar JSON. Estes contratos são intencionais e devem continuar explícitos:

| Endpoint | Resposta esperada |
|---|---|
| `GET /api/creative/assets?id=...` | Imagem/binário |
| `GET /api/creative/video/download?id=...` | MP4 |
| `GET /api/creative/gpu/jobs/download?id=...` | MP4 |
| `POST /api/voice/synthesize` | Áudio |
| `GET/POST /api/private-character-editor` | HTML privado autenticado |
| `POST /mcp` | JSON-RPC MCP ou HTTP 202 sem corpo |

O parser JSON do frontend não deve ser usado para respostas binárias ou HTML intencional.

## 4. Correções no backend

### B-01 — Erros de método HTTP podiam gerar HTML em rotas API

**Severidade:** alta  
**Correção:** substituído o caminho padrão de erro do `BaseHTTPRequestHandler` para requisições `/api/`. Métodos não implementados agora retornam status HTTP original e corpo JSON estruturado. As rotas não API preservam o comportamento padrão.

### B-02 — Logs de acesso sem estrutura consistente

**Severidade:** média  
**Correção:** logs de acesso agora são JSON com timestamp UTC, nível, evento, request ID, método, caminho sem query string, status e IP cliente. Query strings foram omitidas para reduzir risco de registrar parâmetros sensíveis.

### B-03 — Respostas JSON sem identificador de correlação

**Severidade:** média  
**Correção:** cada requisição recebe request ID e respostas JSON expõem `X-Request-ID`, permitindo relacionar a resposta com o log de acesso.

### B-04 — Content-Type de entrada não validado em operações JSON

**Severidade:** média  
**Correção:** POST e PUT rejeitam explicitamente um Content-Type não JSON quando fornecido, com HTTP 415 e corpo JSON. A rota privada do editor, que usa formulário, mantém seu contrato específico.

### B-05 — Clientes frontend divergiam no parsing de erros

**Severidade:** alta  
**Correção:** parser único para respostas JSON e adoção nos fluxos identificados. Não transforma erro HTTP em sucesso e não substitui erro por resposta vazia.

## 5. Testes adicionados

- `tests/test_api_http_contract.py`: 404 JSON para rota desconhecida; 501 JSON para PATCH/OPTIONS não implementados; 415 JSON para Content-Type incorreto; 400 JSON para corpo malformado; autenticação protegida continua retornando 401 JSON.
- `tests/test_frontend_api_response_contract.py`: garante que o parser identifica HTML/redirect/Content-Type/JSON inválido, que os fluxos administrativos usam o parser central e que não voltam a surgir chamadas diretas a `.json()` no frontend principal.

Os testes foram adicionados à suíte `unittest discover`, já executada pelo workflow de validação do repositório. O resultado final do CI desta branch precisa ser consultado antes de declarar o trabalho aprovado.

## 6. Persistência e integrações externas

A revisão de código confirma que o servidor depende de PostgreSQL para memória, conversas, agentes, assets e filas; provedores de IA são chamados por adaptadores HTTP; voz Live depende de serviço Google; vídeo pode depender de Veo/GCS e worker GPU externo.

Não foi possível provar a disponibilidade real dessas integrações nesta auditoria porque isso exigiria credenciais e ambiente Render conectado. Nenhuma chave foi exibida ou testada artificialmente. A presença de uma variável de ambiente não é prova de que o serviço remoto esteja operacional.

**Persistência:** as rotas de memória/conversas/agentes tratam indisponibilidade com status 503 em vários caminhos. A validação de dados em todas as funções de domínio e a política de migrações continuam como trabalho de estabilização, não são consideradas concluídas por esta equipe.

## 7. Limitações e próximos passos

1. Executar CI completo no SHA final desta branch e revisar os testes de navegador.
2. Executar teste integrado de todas as rotas protegidas com sessão real.
3. Validar PostgreSQL, credenciais de provedores, TTS, Live, Veo/GCS e GPU no ambiente de staging.
4. Conferir respostas de proxy/Render em ambiente implantado, incluindo redirects e 404/502.
5. Adicionar rate limit compartilhado se houver múltiplas instâncias.
6. Considerar dividir `servidor.py` em roteadores por domínio, preservando contratos atuais.

## 8. Estado de entrega

**Implementado nesta branch:** parser JSON estrito no frontend, respostas JSON para erros HTTP de APIs, request IDs, logs de acesso estruturados, validação de Content-Type em POST/PUT e testes de contrato.

**Ainda não comprovado:** CI do SHA final, disponibilidade de integrações externas, conectividade de produção, execução de cada rota com dados reais e estabilidade sob carga.

**Produção:** preservada. Nenhum deploy, migração de banco, rotação de credenciais ou alteração no `main` foi executado.
