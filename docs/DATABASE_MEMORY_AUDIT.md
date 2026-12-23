# ALEX CORE — Equipe 06: Auditoria de banco de dados e memória

Data da auditoria: 2026-12-22  
Escopo: PostgreSQL, persistência de conversas, memória por personagem, integridade, migrações e recuperação.

## Resumo executivo

O projeto já usa PostgreSQL via `DATABASE_URL` e Psycopg 3. O backend contém persistência para conversas, memórias, perfis de personagens, conversas privadas, documentos de conhecimento e telemetria. O armazenamento dos agentes também usa PostgreSQL.

**A auditoria do código não equivale a uma auditoria dos dados em produção.** A consulta SQL de inspeção foi bloqueada pelo Render porque a allowlist de conexões externas do banco está vazia. Nenhuma regra de rede foi alterada para contornar isso.

## Estado confirmado

- Repositório: `simithalex10-png/Alex-core`, branch-base `main`.
- Banco Render: `alex-core-memory`, PostgreSQL 18, região Virginia, plano Free.
- O recurso informa expiração em **2027-01-18 18:02:22 UTC**. É um prazo crítico: confirmar plano, continuidade e retenção antes dessa data.
- O banco informa `status=available`, sem alta disponibilidade e sem réplicas de leitura.
- O banco tem `diskAutoscalingEnabled=false`.
- A allowlist externa está vazia. O conector de inspeção SQL não conseguiu conectar; a rede interna do serviço Render não foi verificada nesta auditoria.
- `render.yaml` conecta o serviço por `DATABASE_URL` usando `fromDatabase.connectionString`.
- Dependência instalada no projeto: `psycopg[binary]`.

## Estruturas identificadas no código

### Dados de personagem e conversa

- `alex_characters`: chave primária composta `(owner_id, id)`.
- `alex_conversations`: chave primária composta `(owner_id, id)`; mensagens em JSONB; índice de conversas recentes por proprietário, personagem e atualização.
- `alex_memories`: inclui `owner_id`, `character_id`, categoria, conteúdo, importância, permanência, expiração, confiança, origem e conversa de origem; índice único de deduplicação por proprietário, personagem e conteúdo normalizado.
- `alex_memory_history`: histórico de ações e alterações de memória, indexado por proprietário, personagem e data.
- `alex_private_conversations`: namespace separado por proprietário e ambiente, com CHECK limitado aos ambientes privados administrativos permitidos.
- `alex_knowledge_documents`: documentos indexados por proprietário e digest.

### Agentes

O módulo `agent_store.py` mantém tarefas, etapas, execuções, aprovações, atividade, resultados, revisões e versões de planos em tabelas PostgreSQL. Usa `owner_id` nas consultas e locks de linha/advisory locks em operações de concorrência.

## Riscos e lacunas encontrados no código

1. **Escopo atual de proprietário único:** várias funções usam literalmente `owner_id='owner'` e `agent_store.OWNER='owner'`. Isso é compatível com a arquitetura atual de administrador único, mas não representa isolamento multiusuário real. Não se deve anunciar suporte multi-conta até existir identidade autenticada individual no servidor e propagação do identificador em todas as consultas.
2. **Relacionamentos incompletos:** as tabelas armazenam `character_id`, `source_conversation_id`, `task_id` e `agent_id`, mas o código auditado não demonstra FKs para todos esses relacionamentos. Índices e filtros ajudam, mas não substituem integridade referencial.
3. **Migrações implícitas:** `ensure_db_schema()` e `agent_store.ensure_schema()` executam `CREATE TABLE IF NOT EXISTS` e `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` durante inicialização. Isso é parcialmente idempotente, mas não há um histórico central de versões de schema claramente aplicado a todas as tabelas.
4. **Concorrência de inicialização:** flags de prontidão e locks em memória protegem apenas um processo. O uso de locks advisory no armazenamento de agentes é um bom padrão; o schema principal precisa de versionamento e coordenação equivalentes entre processos.
5. **Histórico JSONB:** armazenar a lista inteira de mensagens em um único JSONB simplifica a recuperação de uma conversa, mas cada atualização regrava o documento inteiro. É necessário testar limites, tamanho, concorrência de atualizações e risco de uma gravação antiga sobrescrever mensagens novas.
6. **Persistência de memória:** o filtro por `owner_id` e `character_id` está presente nas operações examinadas. Deve ser preservado como regra obrigatória em leitura, escrita, atualização, exclusão, busca e montagem de contexto.
7. **Backups e restauração:** esta auditoria não confirmou política de backup, retenção, PITR nem realizou teste de restauração. Não declarar recuperação validada até executar um restore em ambiente separado.
8. **Prazo do banco Free:** a expiração informada para 18/01/2027 pode causar indisponibilidade ou perda de continuidade se não houver ação. Planejar migração/upgrade e exportação verificada antes do prazo.

## Plano de correção proposto

### P0 — Continuidade e segurança dos dados
- Confirmar imediatamente o destino do banco após 18/01/2027.
- Confirmar política de snapshots/PITR e retenção no painel Render.
- Gerar exportação lógica e validar restore em banco separado.
- Não alterar allowlist nem credenciais de produção sem necessidade e revisão.

### P1 — Migrações
- Introduzir tabela `schema_migrations` com versão, checksum, data e identificador da aplicação.
- Executar migrações em transação, com advisory lock global e validação de checksum.
- Fazer preflight de órfãos/duplicatas antes de adicionar FKs ou constraints.
- Separar migrações de schema da inicialização normal do servidor.
- Nunca apagar, renomear ou transformar dados em migração sem estratégia de compatibilidade e rollback.

### P1 — Integridade e isolamento
- Formalizar FKs compostas por `owner_id` para personagens/conversas e entidades de agentes, depois de verificar órfãos.
- Definir políticas explícitas de exclusão (RESTRICT/CASCADE) por relacionamento.
- Preservar o namespace privado por ambiente; nunca compartilhar contexto entre Frieren e chats administrativos privados.
- Manter proprietário único enquanto não houver autenticação multiusuário real. Quando ela existir, substituir o literal `owner` por principal autenticado, validado no backend.

### P2 — Conversas e memória
- Adicionar testes de round-trip para histórico longo, caracteres Unicode, mensagens inválidas e limites.
- Testar duas gravações concorrentes na mesma conversa; considerar tabela normalizada de mensagens com sequência monotônica e chave idempotente.
- Adicionar testes negativos que provem que personagem A não lê memória de personagem B e que um proprietário não lê dados de outro.
- Garantir que a montagem de contexto use sempre o par proprietário/personagem e limite de tokens.

### P2 — Desempenho e operação
- Medir consultas reais com `EXPLAIN (ANALYZE, BUFFERS)` antes de criar índices adicionais.
- Revisar índices compostos usados nos filtros e ordenações mais frequentes.
- Monitorar conexões ativas, latência, tamanho do banco e crescimento de tabelas.
- Ajustar pool de conexões ao limite do plano; não aumentar workers sem dimensionar conexões.
- Considerar PgBouncer apenas após confirmar elegibilidade do plano e testar compatibilidade.

## Validação pendente

- [ ] Inspecionar catálogo real do PostgreSQL (`pg_tables`, constraints, índices, FKs, tamanhos e versões).
- [ ] Confirmar conexão interna do serviço Render ao banco.
- [ ] Confirmar backups, retenção e PITR no plano atual.
- [ ] Executar exportação e restauração de teste.
- [ ] Executar testes de concorrência contra PostgreSQL real em ambiente isolado.
- [ ] Verificar se os testes de CI atuais cobrem todos os namespaces de memória e o histórico de conversas.

## Limite desta entrega

Este documento registra fatos verificados no repositório e no inventário do Render, separando-os de hipóteses e validações pendentes. Não altera dados, schema, credenciais, allowlist, plano do banco ou produção. As correções de schema devem entrar como migrações versionadas após a inspeção do catálogo real e um backup restaurável.
