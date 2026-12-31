# Migração segura do histórico legado `owner`

Este documento é um plano. Ele não executa a migração, não cria script executável e não autoriza alterar o banco de produção.

O objetivo é fazer o histórico hoje gravado com `owner_id = 'owner'` aparecer na conta pessoal do Alex, sem apagar linha, tabela ou arquivo.

## Estado atual

- A sessão administrativa (`X-Alex-Session`) lê e grava o proprietário legado `owner`.
- Uma conta pessoal (`X-Alex-User-Session`) lê e grava somente o próprio UUID.
- O histórico antigo não aparece para uma conta nova até ser copiado.
- O login administrativo atual continua válido. Este plano não troca essa sessão.
- Nada aqui remove linhas, tabelas ou o banco `alex-core-memory`.

## Pré-condições

1. Backup verificado do PostgreSQL, com restore testado fora de produção, conforme `docs/POSTGRES_BACKUP_RESTORE.md`.
2. Conta do Alex criada pelo cadastro normal, com o UUID anotado fora do Git.
3. `ALEX_USER_SESSION_SIGNING_KEY` e `ALEX_USER_REGISTRATION_CODE` configurados pelo responsável. Esta frente não altera variáveis do Render.
4. Janela em que ninguém grava histórico administrativo nem na conta de destino.
5. Autorização explícita do responsável antes de qualquer escrita. Este documento sozinho não é essa autorização.

## Inventário

Antes de copiar, contar as linhas com `owner_id = 'owner'` e as linhas já existentes no UUID de destino. Incluir todas as tabelas que isolam dados por `owner_id`:

| Grupo | Tabelas | Chave |
| --- | --- | --- |
| Histórico principal | `alex_conversations`, `alex_characters`, `alex_projects`, `alex_files`, `alex_agenda_items`, `alex_training_items`, `alex_incidents`, `alex_private_conversations` | `(owner_id, id)` ou `(owner_id, environment, id)` |
| Memória e conhecimento | `alex_memories`, `alex_knowledge_documents`, `alex_memory_history` | `alex_memories.id` e `alex_knowledge_documents.id` são globais; o histórico de memória usa `BIGSERIAL` |
| Visual e vídeo | `alex_visual_characters`, `alex_visual_character_versions`, `alex_visual_memory`, `alex_visual_memory_history`, `alex_visual_assets`, `alex_visual_generations`, `alex_cinematic_projects`, `alex_cinematic_project_versions`, `alex_video_tasks`, `alex_gpu_jobs` | várias chaves `id` são globais |
| Agentes | `alex_agents`, `alex_agent_tasks`, `alex_agent_steps`, `alex_agent_runs`, `alex_agent_activity`, `alex_agent_approvals`, `alex_agent_results`, `alex_agent_messages`, `alex_agent_memory` | `alex_agents` usa `(owner_id, id)`; as demais tarefas usam `id` global |

Não entram nesta cópia:

- `alex_user_accounts` e `alex_user_sessions`, que já são por conta.
- `alex_sectors` e `alex_sector_members`, que são diretório administrativo, não histórico `owner`.
- `alex_security_audit` e `alex_provider_telemetry`, que não usam `owner_id` de conta.

Consulta de contagem, somente leitura:

```sql
SELECT 'alex_conversations' AS tabela, COUNT(*) AS legado
FROM alex_conversations
WHERE owner_id = 'owner';
```

Repetir para cada tabela do inventário. Guardar o resultado junto do UUID de destino, fora do repositório.

Confirmar o destino:

```sql
SELECT id, username, role, active
FROM alex_user_accounts
WHERE id = '<uuid-da-conta-do-alex>';
```

A conta precisa existir e estar ativa. Se não existir, parar.

## Regras da cópia

1. Copiar. Não fazer `UPDATE` em linha `owner_id = 'owner'`.
2. Não apagar a linha legada.
3. Não copiar o histórico `owner` para todas as contas. O destino é uma conta só, a do Alex, salvo decisão explícita diferente.
4. Preservar textos, JSON, bytes, hashes, status e datas.
5. Se a chave primária inclui `owner_id`, a cópia pode manter o mesmo `id` com o novo `owner_id`.
6. Se a chave primária é só `id`, a cópia não pode reutilizar o `id` legado. Gerar um id novo e registrar o mapa `id legado -> id novo`.
7. Reescrever referências internas da cópia com esse mapa: `memory_id`, `source_conversation_id`, `asset_id`, `task_id`, `project_id`, `agent_id` e equivalentes.
8. Se a conta de destino já tiver uma linha que colide com a cópia, parar e revisar. Não sobrescrever.
9. Registrar cada linha copiada em um livro de migração, criado só na execução autorizada:
   - `migration_id`
   - tabela
   - `owner` de origem
   - UUID de destino
   - id legado
   - id copiado
   - horário
10. Fazer a cópia em uma transação por grupo de tabelas. Se qualquer conferência falhar, desfazer a transação ainda aberta. Se a transação já tiver sido confirmada, usar o rollback abaixo.

O livro de migração não deve ser criado por este PR. Ele só existe quando a migração for autorizada e executada.

## Conferência

1. Recontar as linhas do UUID de destino e comparar com a contagem legada mais a contagem que a conta já tinha.
2. Conferir uma amostra por id: conversa, memória, arquivo, documento, item de agenda e treinamento.
3. Entrar com a conta do Alex e abrir conversas, memórias e histórico pelos ids copiados.
4. Entrar com a sessão administrativa e confirmar que o histórico `owner` continua visível e intacto.
5. Manter as linhas `owner` depois da conferência. A remoção, se um dia for feita, é outra etapa, explícita e separada.

## Rollback

O rollback desfaz somente a cópia. Ele não restaura por cima do legado e não apaga `owner_id = 'owner'`.

1. Interromper gravações novas na conta de destino durante o rollback.
2. Ler o livro da `migration_id` que será desfeita.
3. Apagar somente as linhas cujo id copiado está nesse livro e cujo `owner_id` é o UUID de destino.
4. Não apagar linha que a conta já tinha antes da migração e que não está no livro.
5. Não apagar, não atualizar e não reatribuir nenhuma linha `owner_id = 'owner'`.
6. Recontar o legado e confirmar que a contagem voltou a ser a mesma de antes da cópia.
7. Recontar a conta de destino e confirmar que restaram só as linhas anteriores à migração.
8. Marcar a `migration_id` como revertida no livro. Não apagar o livro nessa etapa.
9. Se a conferência do rollback falhar, restaurar o backup verificado em um banco separado e comparar. Não improvisar `DELETE` amplo.

Se o backup precisar ser usado, seguir `docs/POSTGRES_BACKUP_RESTORE.md` e restaurar em destino separado. Não restaurar por cima de produção sem autorização explícita.

## O que não fazer

- Não executar este plano a partir deste documento.
- Não apagar linhas `owner` durante a cópia ou o rollback.
- Não reatribuir o histórico legado a todas as contas.
- Não migrar em produção sem backup, sem conta de destino e sem autorização.
- Não alterar variáveis, plano ou banco do Render para fazer esta migração.
- Não usar `TRUNCATE`, `DROP` ou `DELETE` sem o filtro do livro de migração.
