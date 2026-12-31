# ALEX CORE — dependência de PostgreSQL e prazo do banco Free

Data da verificação: 2026-12-31 (UTC)  
Escopo: uso de schema, segurança das migrações implícitas, scripts de backup/restauração e dependência do aplicativo em relação ao PostgreSQL versus o fallback local.  
Limite: nenhum dado foi apagado, nenhum banco foi criado ou removido, nenhuma migração destrutiva foi executada e nenhum plano Render foi alterado.

## Conclusão

O ALEX CORE de produção **precisa de PostgreSQL** para memória persistente, personagens, conversas, arquivos, agenda, projetos, agentes, auditoria e assets visuais. Sem `DATABASE_URL`, o servidor continua no ar, mas esses dados **não** são gravados no disco do Render: o fallback real é o `localStorage` do navegador, por aparelho, e as APIs protegidas respondem 503.

O prazo **18/01/2027 18:02:22 UTC** aparece em documentos e na issue #112 como fato observado no painel Render em 23/12/2026. Nesta sessão **não foi possível reabrir o painel Render**. `render.yaml`, o código e os scripts **não** armazenam essa data. Trate 18/01/2027 como prazo operacional até o proprietário confirmar de novo no dashboard.

Há cerca de 18 dias até essa data. A documentação pública atual do Render diz que um PostgreSQL Free expira 30 dias após a criação, fica inacessível na expiração, tem 14 dias de graça para upgrade e depois é apagado com os dados. O plano Free **não** oferece backup gerenciado nem PITR. Isso torna a exportação independente obrigatória, qualquer que seja a opção de continuidade.

## O que foi verificado nesta sessão

| Fonte | O que confirma | O que não confirma |
|---|---|---|
| `docs/EXECUTION_STATUS.md`, `docs/DATABASE_MEMORY_AUDIT.md`, `docs/POSTGRES_BACKUP_RESTORE.md`, issue #112 | Registro de 23/12/2026: `alex-core-memory`, PostgreSQL 18, plano Free, `available`, expiração `2027-01-18 18:02:22 UTC` | Estado atual do painel em 31/12/2026 |
| `render.yaml` | Serviço `alex-core`, plano Free, `DATABASE_URL` via `fromDatabase.name=alex-core-memory` | Plano, status ou expiração do banco. O arquivo **não** declara o recurso em `databases:` |
| Código (`servidor.py` e módulos) | Persistência só com PostgreSQL/`psycopg`; schema criado no boot | Catálogo real, tamanho, conexões ou dados de produção |
| Scripts e `database_backup.py` | Procedimento de dump custom, checksum e restore em destino vazio | Dump ou restore já executados |
| `https://alex-core-ve51.onrender.com/health` em 31/12/2026 | HTTP 200, `{"status":"ok","service":"ALEX CORE"}` | Conectividade com o banco. `/health` não consulta PostgreSQL |
| HTML público da produção | O `index.html` publicado coincide com o commit `ae68dc74400fd41338227e541ae9959f7031a747` | SHA do processo Python. A UI publicada **não** contém o botão de backup |
| `GET /api/admin/database/backup` sem sessão | HTTP 404, rota inexistente na produção atual | Se `pg_dump` existe no runtime publicado |
| `GET /api/memory` sem sessão | HTTP 401 | Se o banco responde. A rota só exige autenticação |

Não houve login administrativo, não houve consulta SQL e a allowlist do banco não foi alterada. A auditoria de 23/12/2026 já havia registrado allowlist externa vazia.

A `main` em 31/12/2026 está em `15ee95ae610677ac9da9da2ea2dbf6b746f039c7`. A produção pública ainda serve o frontend de `ae68dc7`, anterior ao commit `1c8412c` que adicionou o download autenticado de backup. Confirmar o SHA live do serviço continua sendo ação de painel.

## Do que o aplicativo realmente precisa

### Persistência no servidor

Com `DATABASE_URL` definida, o backend abre conexões `psycopg` e cria/atualiza tabelas na inicialização ou no primeiro uso. Os dados abaixo **não** sobrevivem a redeploy só com o disco efêmero do serviço web:

- Memória e histórico: `alex_memories`, `alex_memory_history`
- Personagens e conversas: `alex_characters`, `alex_conversations`, `alex_private_conversations`
- Conhecimento, projetos, arquivos e agenda: `alex_knowledge_documents`, `alex_projects`, `alex_files`, `alex_agenda_items`
- Auditoria e telemetria: `alex_security_audit`, `alex_provider_telemetry`
- Agentes: `alex_agents`, `alex_agent_tasks`, `alex_agent_steps`, `alex_agent_runs`, `alex_agent_activity`, `alex_agent_approvals`, `alex_agent_results`, `alex_agent_messages`, `alex_agent_memory`, `alex_agent_reviews`, `alex_agent_plan_versions`, `alex_agent_worker_heartbeats`
- Estúdio visual: `alex_visual_characters`, `alex_visual_character_versions`, `alex_visual_assets`, `alex_visual_generations`, `alex_visual_memory`, `alex_visual_memory_history`, `alex_cinematic_projects`, `alex_cinematic_project_versions`, `alex_video_tasks`
- GPU híbrida, se usada: `alex_gpu_jobs`, `alex_gpu_workers`

Arquivos e assets visuais usam BYTEA no PostgreSQL por padrão, com limite de segurança de 128 MB para arquivos. S3 compatível é opcional e **não** substitui o banco: metadados continuam no PostgreSQL.

O worker de agentes também depende do PostgreSQL. Sem banco, a fila persistente não opera.

### Fallback local

- Sem `DATABASE_URL`, `initialize_creative_storage()` não cria schema e registra que o armazenamento visual aguarda configuração.
- `/api/memory` e demais rotas persistentes respondem 503 pedindo `DATABASE_URL`.
- O chat público ainda pode responder com o provedor de IA, mas memória e histórico administrativos não são persistidos no servidor.
- O navegador guarda preferências e algum estado em `localStorage` (`alex_*`). Isso é local ao aparelho, some se o usuário limpar o navegador e **não** é backup do banco.
- SQLite ou outro banco em arquivo **não** é usado. No Render, arquivo local seria perdido em restart, spin-down ou deploy.

Portanto o fallback local **não** preserva o produto autenticado. Se o PostgreSQL expirar, o site pode continuar abrindo e o chat público pode falhar só nas partes que leem memória, mas o workspace persistente deixa de funcionar.

### Blueprint

`render.yaml` injeta `DATABASE_URL` a partir de `alex-core-memory`, porém não declara esse banco. Uma sincronização de Blueprint não deve ser usada para “recriar” o banco: isso pode falhar ou criar recurso novo. Até o proprietário decidir a continuidade, mantenha `DATABASE_URL` como ligação já existente no painel.

## Migrações

Não há pasta de migrações, Alembic, Flyway nem tabela `schema_migrations`. A evolução do schema é implícita:

- `CREATE TABLE IF NOT EXISTS`
- `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`
- `CREATE INDEX IF NOT EXISTS`
- um `ALTER COLUMN content DROP NOT NULL` em `alex_visual_assets`, para permitir backend S3

Isso é aditivo e em geral seguro para reexecução, mas **não** há versão aplicada, checksum nem rollback. `ensure_db_schema()` usa lock só em memória do processo. `agent_store.ensure_schema()` usa `pg_advisory_xact_lock`, o que é melhor, porém no boot também **reabre** tarefas/etapas `running` abandonadas há mais de 5 minutos. Isso não apaga dados, mas altera estado operacional.

Não foram encontrados `DROP TABLE`, `DROP DATABASE` ou `TRUNCATE` no código de aplicação. Há `DELETE` pontuais de memória, conversa, arquivo e agenda, sempre filtrados por `owner_id`.

Riscos que permanecem, já apontados na auditoria de 22/12/2026:

- FKs incompletas entre personagem, conversa, tarefa e agente
- `owner_id='owner'` fixo
- conversas inteiras em JSONB, regravadas a cada atualização
- vários `ensure_schema()` espalhados

Nenhuma dessas correções deve entrar agora como migração destrutiva. Qualquer mudança de schema depois do backup precisa ser aditiva e reversível.

## Backup e restauração

### O que já existe na `main`

- `scripts/backup_postgres.sh`: dump custom, `umask 077`, `pg_restore --list`, SHA-256
- `scripts/restore_postgres.sh`: confirmação explícita, origem ≠ destino, destino vazio, transação única, sem `--clean`/`--create`
- `database_backup.py` e `GET /api/admin/database/backup`: download autenticado de ZIP com dump, manifesto e checksum
- `.gitignore` ignora `/backups/` e `*.dump`

### O que esta entrega corrige

Os scripts antigos passavam a URL completa, com senha, em `--dbname`/`psql` na linha de comando. Agora `scripts/run_with_pg_env.py` lê a URL do ambiente e exporta só variáveis libpq (`PGHOST`, `PGPASSWORD`, etc.). O dump também recusa cliente `pg_dump`/`pg_restore` mais antigo que o servidor. O `RESTORE.txt` do ZIP administrativo passa a apontar para o script protegido, em vez de um `pg_restore` direto com a URL no argumento.

### O que ainda não está pronto

- Nenhum dump de produção foi gerado nesta sessão: não há `DATABASE_URL`, o cliente PostgreSQL 18 não está instalado neste ambiente, e a produção publicada ainda não expõe a rota de backup.
- Nenhum restore independente foi validado.
- O plano Free, segundo a documentação pública do Render, não gera backup lógico nem PITR.
- Mesmo depois do deploy da `main`, o download administrativo só funciona se o runtime tiver `pg_dump` e `pg_restore` compatíveis com PostgreSQL 18. O serviço usa runtime Python nativo; isso precisa ser conferido nos logs de startup (`[ALEX BACKUP] pg_dump=...`) depois do deploy.
- Dump sem restore testado **não** conta como recuperação.

## Opções antes de 18/01/2027

Nenhuma opção abaixo foi executada. Compra, upgrade, criação de banco e mudança de `DATABASE_URL` exigem ação do proprietário.

### 1. Exportar agora (obrigatório em qualquer caminho)

1. Confirmar no painel se `alex-core-memory` ainda está `available` e se a expiração continua 18/01/2027 18:02:22 UTC.
2. Gerar dump **enquanto o banco ainda aceita conexão**, por um destes canais:
   - depois do deploy da `main`, Administração → **Baixar backup verificado**, se os logs mostrarem `pg_dump`/`pg_restore` 18+;
   - ou `scripts/backup_postgres.sh` em máquina confiável. A URL externa só funciona se o proprietário autorizar temporariamente o IP de origem na allowlist; prefira a URL interna a partir de um serviço na mesma região. Não grave a URL no Git, issue ou chat.
3. Guardar dump + SHA-256 fora do Render, em armazenamento criptografado, com segunda cópia.
4. Restaurar com `scripts/restore_postgres.sh` em banco **separado e vazio**. Criar esse destino pode gerar cobrança e precisa de aprovação.
5. Comparar schema e contagens; só então considerar a cópia válida.

A exportação sozinha **não** impede a expiração. Ela só evita perda total se o Free for apagado.

### 2. Upgrade do próprio `alex-core-memory` para plano pago

Caminho de menor mudança: o hostname e `DATABASE_URL` podem permanecer. A documentação pública do Render informa que o upgrade remove a expiração de 30 dias e o teto de 1 GB, e que planos pagos passam a ter backup/PITR conforme o workspace. Há indisponibilidade curta durante a troca de compute. Preço público de referência em dez/2026: compute a partir de US$ 6/mês, mais armazenamento; **confirmar o valor atual no dashboard antes de qualquer compra**.

Esta opção **não** substitui o dump independente.

### 3. PostgreSQL externo ou outro banco Render

Criar destino novo, restaurar o dump, validar, e só então apontar `DATABASE_URL`. Serve se o proprietário não quiser manter o Free/pago no Render. Exige janela de corte, cópia das escritas finais e rollback para a URL antiga. Não apagar a origem no mesmo dia.

Não criar um segundo banco Free no mesmo workspace: o Render limita a um Free ativo, e um Free novo também expiraria.

### 4. Permanecer no Free até a expiração

Não recomendado. Depois da data o banco fica inacessível; o upgrade ainda seria possível só na graça de 14 dias; em seguida o Render apaga os dados. Sem dump testado, o workspace persistente pode ser perdido.

## O que só o Alex pode fazer no dashboard Render

1. Abrir `alex-core-memory` e anotar status, plano, região, versão, uso de disco, data de criação, data de expiração e se ainda há graça.
2. Ler a página Recovery e confirmar a ausência de backups/PITR no Free.
3. Decidir entre upgrade pago do banco atual ou destino externo. Esta sessão não compra nem altera plano.
4. Se for usar `pg_dump` externo, autorizar temporariamente só o IP necessário e remover depois. Não abrir `0.0.0.0/0` sem necessidade.
5. Conferir se o serviço `alex-core-ve51` fez deploy da `main` atual; a UI pública em 31/12/2026 ainda era a de `ae68dc7`.
6. Depois do deploy, ler o log `[ALEX BACKUP] pg_dump=...` e, autenticado, testar o download. Guardar o ZIP fora do Render.
7. Só alterar `DATABASE_URL` depois de restore validado. Não apagar `alex-core-memory` antes da observação pós-corte.
8. Não sincronizar o Blueprint de forma a criar outro banco `alex-core-memory`.

## Critério para encerrar o risco P0

- Expiração e plano reconfirmados no painel.
- Dump com checksum guardado fora do Render.
- Restore em destino separado com schema e contagens conferidos.
- Continuidade escolhida (upgrade ou novo Postgres) **antes** de 18/01/2027 18:02:22 UTC.
- Produção apontando para um banco que não expire no plano Free.

Até esses itens existirem, o backup continua **não validado**.
