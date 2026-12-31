# Backup e restauração do PostgreSQL do ALEX CORE

## Objetivo e limites

A instância de produção `alex-core-memory` está no PostgreSQL 18, plano Free, e o Render informa expiração em **18/01/2027 18:02:22 UTC**. Trate essa data como prazo de preservação.

As ferramentas conectadas nesta sessão permitem consultar metadados e executar SQL somente de leitura, mas não oferecem exportação de snapshots, `pg_dump` ou restauração. A conexão SQL externa também não foi autorizada pela rede. Portanto, nenhum backup ou restore foi executado nesta sessão.

O Render pode disponibilizar snapshots automáticos conforme plano e configuração. Verifique no painel a existência, retenção e possibilidade de restauração. Não presuma que um snapshot substitui um dump independente testado.

## Requisitos

- PostgreSQL client tools compatíveis com PostgreSQL 18 (`pg_dump`, `pg_restore`, `psql`) e `python3`.
- Ambiente confiável com acesso de rede à origem e ao destino. Prefira ambiente temporário na rede privada do Render.
- A URL fica só na variável de ambiente. Os scripts chamam `scripts/run_with_pg_env.py` para não colocar senha na linha de comando.
- Destino PostgreSQL separado, compatível e vazio. Criar destino pago pode gerar cobrança e exige aprovação explícita.
- Armazenamento privado e criptografado. Os scripts restringem permissões locais, mas não criptografam o volume.

Nunca coloque URLs de conexão, senhas ou dumps no GitHub, em issues ou no chat.

## 1. Gerar e validar o dump

Defina `DATABASE_URL` apenas no ambiente seguro e execute:

```bash
bash scripts/backup_postgres.sh
```

O script usa formato custom, não imprime a URL, não coloca a senha em argv, aplica `umask 077`, recusa cliente mais antigo que o servidor, valida o arquivo com `pg_restore --list` e gera SHA-256 portátil.

Copie o dump e o checksum para armazenamento privado criptografado. Mantenha uma cópia independente.

## 2. Restaurar em banco separado

Defina `BACKUP_FILE`, `SOURCE_DATABASE_URL` e `TARGET_DATABASE_URL` no ambiente seguro. O destino deve ser um banco vazio e separado. Execute:

```bash
RESTORE_CONFIRM=RESTORE_TO_SEPARATE_EMPTY_DATABASE bash scripts/restore_postgres.sh
```

O script verifica o checksum, compara a identidade do endpoint, recusa destino com objetos existentes e usa uma única transação. Não usa `--clean` nem `--create`; se houver erro, a transação é revertida.

## 3. Validar a restauração

Antes de considerar a cópia válida:

1. Compare schema, tabelas, índices, constraints e extensões.
2. Compare contagens exatas de linhas nas tabelas de aplicação.
3. Compare histórico, tarefas, memórias e personagens.
4. Execute testes de leitura e escrita em staging apontando para o destino.
5. Reinicie o staging e confirme persistência de histórico e memória.
6. Guarde logs de validação e checksum.

Não aponte produção para o destino antes de todas as verificações passarem.

## 4. Corte e reversão

- Preserve a origem até o destino estar validado e o staging aprovado.
- Planeje janela de manutenção e captura das escritas recentes antes do corte.
- Só então altere `DATABASE_URL` no Render, com plano de rollback.
- Confirme saúde, consultas, autenticação, memória e histórico após a troca.
- Não exclua a origem antes de um período de observação e aprovação do proprietário.

## Estado conhecido

- Banco: `alex-core-memory`, PostgreSQL 18, plano Free, região Virginia.
- Expiração informada: 18/01/2027 18:02:22 UTC. Essa data foi registrada em 23/12/2026; reconfirme no painel Render antes de qualquer corte.
- Nenhum dump ou restore validado ainda.
- Em 31/12/2026 a produção pública ainda não expunha `/api/admin/database/backup`. O download autenticado só vale depois do deploy da `main` e da presença de `pg_dump`/`pg_restore` 18+ no runtime.
- Avaliação de dependência e opções de continuidade: [POSTGRES_DEPENDENCY_ASSESSMENT.md](POSTGRES_DEPENDENCY_ASSESSMENT.md).
- A issue #112 acompanha a preservação. Registre checksum, contagens, schema, destino e testes quando executado.
