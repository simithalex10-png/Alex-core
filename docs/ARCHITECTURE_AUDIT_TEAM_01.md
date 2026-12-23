> **Auditoria histórica de 22/12/2026.** Este documento registra a base examinada `c9422c5fd4598f48bba7742eaec6d157734f1f19`, não o estado atual do repositório. Correções posteriores foram integradas pela main; consulte [EXECUTION_STATUS.md](EXECUTION_STATUS.md) e o histórico de PRs antes de tomar decisões operacionais.

# ALEX CORE — Equipe 01: Auditoria de Arquitetura e Estabilização

**Data:** 22/12/2026  
**Repositório:** simithalex10-png/Alex-core  
**Branch de auditoria:** audit/team-01-architecture-2026-12-22-r2  
**Base examinada:** main em c9422c5fd4598f48bba7742eaec6d157734f1f19  
**Escopo de produção:** somente leitura; nenhuma alteração, sincronização ou publicação no Render foi executada.

## 1. Resumo executivo

O ALEX CORE já possui uma base ampla: servidor Python, interface web/PWA, autenticação administrativa, persistência PostgreSQL, múltiplos provedores de IA, agente de tarefas, voz da Frieren, editor 3D, pipeline visual, fila GPU, MCP e uma suíte automatizada relevante.

O principal risco não é ausência de código. É a diferença entre **módulo existente**, **módulo integrado**, **módulo testado** e **serviço validado em produção**. Essas quatro situações não são equivalentes.

A estrutura foi inventariada no nível do repositório e as rotas e módulos centrais foram inspecionados em profundidade. A revisão concentrou-se em autenticação, roteamento HTTP, provedores, persistência, agentes, mídia, configuração de deploy e testes. Os módulos especializados restantes precisam continuar passando por revisão funcional individual antes de qualquer declaração de conclusão global.

### Estado geral por evidência

| Área | Evidência encontrada | Estado da auditoria |
|---|---|---|
| Frontend/PWA | index.html, CSS, JS, service worker, manifest e testes de contrato | Implementado; cobertura real de interação ainda parcial |
| API/backend | servidor HTTP, 2.261 linhas, rotas GET/POST/PUT/DELETE e health check | Implementado; concentração excessiva no servidor central |
| Autenticação | Argon2id, sessões assinadas, expiração e proteção de rotas privadas | Correção aplicada nesta branch; integração pendente de CI |
| PostgreSQL | Memória, conversas, agentes, assets, vídeo e tarefas GPU | Código implementado; conexão e estado do banco de produção não verificados |
| Provedores de IA | Catálogo de oito provedores, fallback local e telemetria | Integração implementada; credenciais, cotas e modelos reais não verificados |
| Agentes/AUTOPILOT | Planejamento, DAG, aprovação, worker, auditoria e ferramentas permitidas | Implementado; depende de PostgreSQL, Gemini e tokens opcionais |
| Frieren/voz | Persona, TTS, Live Voice, histórico e ações seguras | Implementado; disponibilidade externa não verificada |
| ALEX VISION | Geração de imagem, referências, memória visual, projetos e vídeo | Parcial por dependências externas e limitações declaradas |
| Editor 3D | Aplicação privada, importação e edição de modelos | Código presente; compatibilidade depende do conteúdo/estrutura do modelo |
| GPU | Fila persistente e protocolo de heartbeat/claim/finish | Infraestrutura de integração presente; não provisiona GPU nem comprova worker online |
| RPG/histórias | rpg_runtime.py integrado ao contexto; story_core.py isolado | Integração narrativa incompleta |
| MCP | Endpoint /mcp, autenticação e allowlist de origem | Implementado; cliente e credenciais não verificados ao vivo |

## 2. Inventário estrutural

O repositório contém 58 entradas na raiz: 54 arquivos e quatro diretórios principais (.github, assets, docs e tests). A pasta tests contém 45 arquivos, incluindo testes Python, testes JavaScript e smoke test de navegador.

### Mapa de componentes

**Aplicação e interface**
- servidor.py: servidor HTTP, roteamento, autenticação, persistência central, integração com provedores e inicialização do worker.
- index.html: interface principal e grande parte dos fluxos de interação.
- alex-core-redesign.css e demais folhas: apresentação e responsividade.
- sw.js, manifest e assets: instalação/PWA e recursos estáticos.
- private-character-editor.html e private-character-editor-app.html: entrada e aplicação do editor privado.

**IA e roteamento**
- model_hub.py: catálogo e seleção declarada de provedores/capacidades.
- provider_gateway.py: ordenação por preferência, latência e falhas recentes.
- gemini_provider.py: cliente Gemini nativo, classificação de erros, timeout e fallback de modelo.
- Adaptadores adicionais em servidor.py para OpenAI-compatible e Anthropic.
- creative_orchestrator.py e image_engine.py: geração paralela e avaliação de imagens.

**Agentes e automação**
- agent_core.py, agent_engine.py, agent_orchestrator.py, agent_collaboration.py, agent_autonomy.py.
- agent_store.py: fila, tarefas, etapas, aprovações, mensagens e histórico.
- agent_worker.py: consumidor persistente em thread do processo web.
- agent_tools.py e agent_coding.py: ferramentas permitidas e validação de propostas.
- Integração GitHub do AUTOPILOT com branch, SHA esperado, allowlist e PR sem merge/deploy automático.

**Frieren e experiência conversacional**
- frieren_persona.py, frieren_actions.py, agent_identity.py.
- live_voice.py, frieren_tts.py e runtime de voz.
- Memórias e conversas com namespaces separados para chat administrativo/adulto e chat de criação.
- rpg_runtime.py: contexto de mundo simulado.

**Criação visual**
- character_core.py: perfil e identidade visual persistente.
- creative_assets.py e asset_storage.py: assets privados, PostgreSQL BYTEA ou S3 compatível.
- visual_memory.py: busca lexical e hash perceptual DCT; não usa embeddings semânticos.
- cinematic_core.py, creative_agents.py, video_engine.py.
- gpu_jobs.py, gpu_pool.py, gpu_worker.py: fila e workers externos.
- story_core.py: motor narrativo isolado, sem rota HTTP nem integração encontrada no servidor/interface atual.

**Operação e qualidade**
- .github/workflows/validate.yml: pipeline automatizado.
- render.yaml: configuração declarativa do serviço.
- docs/DEPLOYMENT_RUNBOOK.md e demais runbooks.
- 45 arquivos de testes cobrindo API, agentes, voz, mídia, banco, editor, UI e runtime 3D.

## 3. Achados técnicos

### A-01 — Sessão administrativa incompatível com segredo de assinatura separado

**Severidade:** crítica  
**Evidência:** servidor.py, funções admin_session_signing_secret, create_admin_session_token, validate_admin_session_token e Handler.authorized.

O bootstrap de /api/status assinava o token com o segredo derivado de ALEX_SESSION_SIGNING_KEY e da credencial Argon2id. A validação das rotas protegidas usava diretamente a credencial armazenada, não o mesmo segredo derivado. Quando o segredo separado estava configurado, o token emitido não passava pela validação das rotas administrativas.

**Correção nesta branch:** a validação usa agora admin_session_signing_secret(). Foi adicionado teste HTTP de integração que autentica por Argon2id, recebe o token e acessa uma rota protegida com segredo de assinatura independente.

### A-02 — Chave Gemini transmitida na URL em geração e avaliação visual

**Severidade:** alta  
**Evidência:** image_engine.py e creative_orchestrator.py.

A chave era incluída como parâmetro key= da URL nos pedidos de geração e avaliação visual. Credenciais em URLs podem acabar em logs de proxy, telemetria ou rastreamento de requisições.

**Correção nesta branch:** a chave é enviada pelo cabeçalho x-goog-api-key; a URL não contém mais a credencial. Foram adicionados testes para geração e avaliação visual.

### A-03 — Ação pública da Frieren e allowlist HTTP

**Severidade:** alta  
**Evidência:** servidor.py, allowlist de do_POST e tratamento de /api/frieren/action.

Na base inicial da auditoria, o tratamento e o rate limit da ação existiam, mas o endpoint não estava na allowlist de rotas POST, tornando o código de execução inalcançável. A branch main mais recente já recebeu a correção durante o trabalho paralelo. Esta branch acrescenta teste HTTP de regressão para impedir que a rota volte a ficar inacessível.

### A-04 — Deploy declarativo não aguardava o CI

**Severidade:** alta  
**Evidência:** render.yaml e .github/workflows/validate.yml.

O Blueprint usava autoDeployTrigger: commit, enquanto a documentação operacional pressupunha aprovação do CI antes do deploy. Isso criava uma janela em que a publicação poderia começar antes da conclusão dos testes.

**Correção nesta branch:** autoDeployTrigger: checksPass; runbook e teste do Blueprint foram atualizados. A eficácia real do gate ainda depende de confirmar os checks reconhecidos pela integração GitHub/Render.

### A-05 — Referência de banco no Blueprint sem recurso declarado

**Severidade:** alta / bloqueador de sincronização do Blueprint  
**Evidência:** render.yaml.

O serviço referencia alex-core-memory por fromDatabase, mas o arquivo não declara recurso correspondente em databases:. A especificação de Blueprints exige que o recurso referenciado exista na definição. Isso precisa ser resolvido antes de confiar na sincronização declarativa.

**Decisão segura:** não adicionei um banco novo automaticamente. Sem acesso confirmado ao workspace Render e sem saber se existe uma instância já usada em produção, criar outro banco poderia gerar custo, duplicação ou perda de continuidade. A próxima etapa deve identificar a instância existente e escolher entre declará-la corretamente no Blueprint ou manter DATABASE_URL como variável configurada fora dele.

### A-06 — Backend e frontend concentrados em arquivos grandes

**Severidade:** média-alta  
**Evidência:** servidor.py com 2.261 linhas e index.html como núcleo da interface.

O backend já possui módulos especializados, mas o servidor central ainda concentra roteamento, autenticação, persistência, seleção de provedores e orquestração. A interface também concentra muitos fluxos em um HTML/JavaScript grande.

**Risco:** mudanças pequenas podem afetar áreas distantes; testes por busca de IDs não comprovam comportamento de ponta a ponta; conflitos entre equipes são mais prováveis.

**Recomendação:** extrair por domínio em etapas, mantendo os contratos HTTP atuais. Não fazer reescrita integral.

### A-07 — Inicialização de schema distribuída, sem migrações versionadas centrais

**Severidade:** alta  
**Evidência:** servidor.py, agent_store.py, character_core.py, creative_assets.py, visual_memory.py, gpu_jobs.py, gpu_pool.py e video_engine.py.

Vários módulos criam/alteram tabelas por meio de ensure_schema(). Isso facilita o primeiro boot, mas espalha a evolução do banco e dificulta saber qual versão de schema está aplicada, ordenar migrações e reverter alterações.

**Recomendação:** introduzir migrações versionadas e um único comando de release. Preservar tabelas e dados existentes; nunca executar migração destrutiva automaticamente.

### A-08 — Catálogo de provedores duplicado

**Severidade:** média  
**Evidência:** model_hub.py e o dicionário PROVIDERS em servidor.py.

Existem dois registros de provedores/modelos/capacidades. A duplicação pode produzir diferenças entre a lista exibida no painel, a seleção real do chat e as capacidades anunciadas.

**Recomendação:** eleger um catálogo canônico e adaptar o legado por compatibilidade, com teste de paridade antes da remoção de qualquer configuração duplicada.

### A-09 — Motor de histórias ainda não integrado

**Severidade:** média  
**Evidência:** story_core.py possui lógica e testes próprios, mas não há referência no servidor ou na interface e não há rota correspondente na allowlist HTTP. rpg_runtime.py, por outro lado, é usado pelo servidor para contexto de mundo.

**Conclusão:** o motor narrativo existe como módulo isolado, mas não deve ser apresentado como funcionalidade completa integrada ao produto.

### A-10 — GPU e vídeo dependem de infraestrutura externa ainda não comprovada

**Severidade:** alta para disponibilidade; média para arquitetura  
**Evidência:** gpu_pool.py, gpu_jobs.py, gpu_worker.py, video_engine.py.

O pool registra workers por heartbeat e distribui tarefas; não provisiona hardware. O worker depende de token próprio, PostgreSQL e máquina externa. Veo depende de projeto Google Cloud, service account e bucket GCS. A fila GPU armazena o MP4 no PostgreSQL e limita cada arquivo a 32 MB, mas não há política global de retenção/expurgo identificada nesta revisão.

**Recomendação:** configurar retenção, limite de fila, monitoramento de workers e armazenamento de vídeo separado antes de uso frequente. Não declarar GPU ou Veo disponíveis sem heartbeat e teste real de geração.

### A-11 — Limite de isolamento multiusuário

**Severidade:** alta se o produto for aberto a terceiros  
**Evidência:** agent_store.py, creative_assets.py, visual_memory.py, gpu_jobs.py e tabelas do servidor usam o proprietário fixo owner.

A arquitetura atual é coerente com uma instância privada de proprietário único, mas não constitui isolamento multiusuário. Abrir cadastro ou permitir vários usuários exigiria identidade por usuário, autorização por recurso e migração de dados.


### A-12 — Documentação de modelo de imagem divergente do código

**Severidade:** baixa-média  
**Evidência:** README.md e image_engine.py.

O README indicava gemini-2.5-flash-image como modelo padrão, enquanto o adaptador usa gemini-3.1-flash-image. Isso pode levar a diagnóstico incorreto e configuração inconsistente.

**Correção nesta branch:** o README foi alinhado ao padrão real do adaptador.

### Verificação adicional de contratos HTTP

Foi feita uma comparação estática dos caminhos /api usados pelo frontend principal e pelo editor privado com os caminhos declarados no servidor. Todos os endpoints literais encontrados no frontend têm correspondência no backend. Isso não substitui testes de autorização, método HTTP, payload ou comportamento em execução, mas reduz o risco de chamadas apontando para rotas inexistentes.


### A-13 — Auditor com papel separado, mas sem independência de modelo/provedor

**Severidade:** média  
**Evidência:** agent_worker.py, agent_autonomy.py e README.md.

A revisão é executada sob um papel de auditor distinto, mas agent_worker._model_review chama o mesmo remote_chat("gemini") usado pelo restante do fluxo. Portanto, há separação de instruções/papel, não independência de modelo, fornecedor ou sessão. O README já declara que agentes independentes com sessões/modelos separados ainda não existem.

**Recomendação:** manter a descrição honesta no produto e, numa etapa futura, permitir um provedor/modelo independente para revisão, com orçamento e fallback explícitos.

### A-14 — Crescimento sem retenção global na fila GPU

**Severidade:** média-alta  
**Evidência:** gpu_jobs.py.

Cada tarefa concluída pode armazenar até 32 MB de MP4 diretamente em BYTEA no PostgreSQL. Há limites por arquivo, mas não foi identificada política de retenção, quota total, limpeza automática ou limite de profundidade da fila.

**Risco:** crescimento do banco e degradação de desempenho se a geração for usada com frequência.

**Recomendação:** antes de ativar uso recorrente, definir quota de fila, retenção por idade/status, expurgo auditável e armazenamento externo de mídia. Não apagar dados existentes automaticamente.

### A-15 — Rate limit mantido apenas em memória do processo

**Severidade:** média  
**Evidência:** servidor.py, CHAT_RATE_BUCKETS e allow_chat_request.

O limite por IP é guardado em dicionário local do processo. Isso funciona como proteção básica numa instância única, mas não é compartilhado entre instâncias e reinicia quando o processo reinicia.

**Recomendação:** se houver escala horizontal, mover o contador para armazenamento compartilhado com expiração atômica (por exemplo, Redis/Key Value) e manter limite local como proteção adicional.

### A-16 — Shutdown do worker pode exceder a janela de encerramento

**Severidade:** média  
**Evidência:** agent_worker.py, run_worker; servidor.py, main.

O worker aguarda tarefas em andamento por até 25 segundos, mas o ThreadPoolExecutor é usado como context manager e o encerramento do executor aguarda suas tarefas. Chamadas remotas podem ter timeouts maiores que essa janela. Assim, o join de 25 segundos não é necessariamente um limite rígido para o encerramento do processo.

**Recomendação:** testar SIGTERM com tarefa em andamento e definir uma estratégia explícita de drenagem/cancelamento. Se a carga justificar, separar o worker do web service e configurar a janela de shutdown de acordo com a plataforma.


### A-17 — Blueprint ainda dependia da senha legada em texto claro

**Severidade:** alta  
**Evidência:** render.yaml, README.md e servidor.py.

A configuração declarativa gerava ALEX_ACCESS_PASSWORD, enquanto o servidor já suporta ALEX_ACCESS_PASSWORD_HASH com Argon2id e dá precedência ao hash. O Blueprint também não provisionava um segredo de assinatura de sessão separado.

**Correção nesta branch:** o Blueprint declara ALEX_ACCESS_PASSWORD_HASH como variável manual (sync: false) e gera ALEX_SESSION_SIGNING_KEY. A variável legada permanece como fallback para não quebrar a configuração existente. A migração efetiva exige inserir um hash Argon2id no Render, validar o login e só então retirar a variável legada; isso não foi feito nesta auditoria porque produção não deve ser alterada.



### A-18 — Capacidades declaradas no catálogo não correspondem integralmente aos adaptadores

**Severidade:** média-alta  
**Evidência:** model_hub.py, gemini_provider.py e servidor.py.

O catálogo declara capacidades como vision e tools para provedores, mas o adaptador de chat Gemini converte conteúdo multimodal em texto e descarta partes que não sejam texto; os adaptadores de chat inspecionados também não enviam schemas de ferramentas nem executam tool calls do provedor. Além disso, a seleção real do chat usa o dicionário PROVIDERS de servidor.py e provider_gateway.py, enquanto model_hub.select_provider não é o caminho de roteamento principal.

**Recomendação:** separar capacidades por modalidade e por endpoint (chat, visão, geração de imagem, chamada de ferramentas); manter um catálogo canônico e testar cada capacidade com fixtures do adaptador correspondente. Até lá, não usar a lista de capabilities como prova de que visão ou tool calling funcionam no chat.


## 4. Dependências e grafo de integração

```text
Interface / PWA
    |
    v
servidor.py (HTTP + autenticação + roteamento)
    |-------- PostgreSQL
    |           |-- memória / conversas
    |           |-- agentes / aprovações / tarefas
    |           |-- personagens / assets / projetos
    |           |-- filas GPU / tarefas de vídeo
    |
    |-------- Provedores IA
    |           |-- Gemini / OpenAI / Anthropic / Groq
    |           |-- OpenRouter / DeepSeek / Mistral / Together
    |           |-- Ollama local (fallback)
    |
    |-------- Frieren
    |           |-- TTS / Live Voice
    |           |-- persona / ações / identidade
    |
    |-------- ALEX VISION
    |           |-- geração e avaliação de imagens
    |           |-- assets / memória visual
    |           |-- Veo + GCS
    |           |-- worker GPU externo + token
    |
    |-------- AUTOPILOT / MCP
                |-- worker PostgreSQL
                |-- GitHub token para escrita
                |-- MCP token + allowlist de origem
                |-- CI GitHub
```

**Dependências críticas:**
1. PostgreSQL é a dependência transversal de memória, agentes, personagens, assets e filas.
2. A autenticação administrativa protege os módulos privados e deve ser validada antes de qualquer teste de interface autenticada.
3. Gemini é usado por mais de um subsistema; falha de chave/cota pode afetar chat, planejamento, geração visual e avaliação.
4. GitHub Actions precisa terminar com sucesso antes de um deploy que dependa de checksPass.
5. GPU, Veo, TTS neural e S3 exigem credenciais/serviços externos independentes.

## 5. Correções implementadas nesta branch

| Alteração | Arquivos | Verificação adicionada |
|---|---|---|
| Validação da sessão com segredo derivado | servidor.py | tests/test_admin_session_bootstrap.py |
| Chave Gemini fora da URL | image_engine.py, creative_orchestrator.py | tests/test_image_engine.py |
| Regressão da rota de ação Frieren | tests/test_frieren_action_route.py | Teste HTTP do endpoint |
| Deploy espera checks | render.yaml, docs/DEPLOYMENT_RUNBOOK.md | tests/test_render_blueprint.py |

Nenhuma tabela foi apagada, nenhum dado de produção foi migrado, nenhuma credencial foi lida ou gravada e nenhum deploy foi iniciado.

## 6. Plano de estabilização priorizado

### P0 — Segurança e publicação segura
- [x] Corrigir validação do token administrativo com segredo derivado.
- [x] Remover chave Gemini das URLs de geração e avaliação visual.
- [x] Adicionar regressão HTTP da ação Frieren.
- [x] Fazer o Blueprint aguardar os checks do CI.
- [ ] Executar CI completo desta branch e corrigir todas as falhas.
- [ ] Confirmar que Render reconhece os checks esperados antes de qualquer sync.\n- [ ] Migrar a senha legada para Argon2id no Render e validar sessão antes de remover a variável antiga.

### P1 — Banco e infraestrutura
- [ ] Confirmar workspace, serviço e PostgreSQL existentes no Render.
- [ ] Resolver referência alex-core-memory sem criar banco duplicado.
- [ ] Verificar DATABASE_URL configurada e conectividade sem revelar o valor.
- [ ] Introduzir migrações versionadas e plano de rollback.
- [ ] Definir backup, retenção de assets e expurgo da fila GPU/vídeo.
- [ ] Confirmar disponibilidade e permissões de S3/GCS/GPU somente se esses recursos forem ativados.

### P1 — Integração funcional
- [ ] Testar login administrativo e todas as rotas privadas por sessão real.
- [ ] Executar smoke tests de chat, voz, Frieren, editor 3D, assets e projetos.
- [ ] Verificar as oito integrações de IA individualmente, com chaves/cotas válidas.
- [ ] Testar recuperação após indisponibilidade do provedor primário.
- [ ] Confirmar worker de agentes, aprovações, retomada e shutdown.
- [ ] Integrar story_core.py à API/interface ou marcá-lo explicitamente como módulo experimental isolado.

### P2 — Arquitetura e manutenção
- [ ] Consolidar catálogo de provedores.
- [ ] Separar roteadores HTTP por domínio sem alterar contratos.
- [ ] Separar scripts da interface por módulo e carregar sob demanda.
- [ ] Aumentar testes de interação real do navegador; os contratos atuais não comprovam todos os fluxos.
- [ ] Criar mapa de variáveis de ambiente com obrigatórias, opcionais, finalidade e dependências.
- [ ] Documentar limites de proprietário único e critérios para eventual multiusuário.

## 7. Critérios para considerar o projeto pronto para publicação

A publicação só deve ser considerada pronta quando todos estes pontos tiverem evidência:

1. CI verde na mesma revisão que será publicada.
2. Blueprint validado e referência do PostgreSQL resolvida.
3. Deploy em ambiente de staging ou janela de validação controlada.
4. Login administrativo, sessão e rotas privadas aprovados.
5. Chat, voz, memória, editor e principais fluxos visuais testados.
6. Logs sem erros novos, métricas estáveis e health check aprovado.
7. Backup e plano de rollback compatível com o schema.
8. Aprovação explícita antes de sincronizar ou publicar em produção.

## 8. Limitações desta auditoria

- O workspace Render não estava selecionado nesta sessão. Por isso, não consultei serviços, banco, variáveis, logs, métricas ou deploys reais. Não afirmo que o banco ou o serviço estejam online.
- O valor de nenhuma variável secreta foi solicitado ou exibido.
- A presença de uma chave configurada não comprova que ela seja válida, tenha cota ou consiga executar uma chamada real.
- A branch foi criada a partir do main atualizado em c9422c5fd4598f48bba7742eaec6d157734f1f19. Nenhuma alteração foi aplicada ao main.
- As correções desta branch precisam ser executadas pelo GitHub Actions antes de serem classificadas como testadas. Os testes adicionados são regressões automatizadas, não evidência de execução bem-sucedida até o CI terminar.

## 9. Conclusão

O ALEX CORE tem uma base técnica ampla e modularização parcial, mas ainda não deve ser tratado como produto integralmente estabilizado. Os bloqueadores mais importantes são a configuração declarativa do banco, a validação real do ambiente Render, a ausência de migrações centralizadas e a necessidade de testes integrados com credenciais/serviços reais.

Esta branch reduz riscos concretos de autenticação, exposição de credenciais em URL e publicação antes do CI. O próximo marco é obter CI verde, resolver a referência do banco com base no recurso Render existente e executar os testes de integração sem alterar produção.

**Estado final desta equipe:** auditoria estrutural e correções seguras preparadas em branch isolada; produção preservada; publicação ainda não autorizada nem executada.
