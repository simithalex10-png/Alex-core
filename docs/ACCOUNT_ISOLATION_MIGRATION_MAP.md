# ALEX CORE — mapa de migração para isolamento de contas

Data da inspeção: 2026-12-31  
Branch: `feat/individual-user-accounts-history` (PR #155)  
Escopo: operações PostgreSQL de `servidor.py` que ainda fixam `owner_id='owner'`.

## Resultado

A autenticação individual cria uma identidade UUID e sessões revogáveis, mas o armazenamento principal ainda usa o proprietário legado literal. A mudança correta não é substituir a string por um UUID global: cada requisição autenticada deve fornecer um contexto de conta obtido exclusivamente da sessão validada no servidor.

Nenhum `user_id`, `owner_id` ou papel recebido no JSON do cliente pode ser considerado confiável.

## Inventário de funções que exigem escopo de conta

| Linha aproximada | Função | Operação | Escopo necessário |
|---:|---|---|---|
| 392 | `save_knowledge_document` | inserir/atualizar documento | UUID do usuário ou escopo setorial compartilhado explícito |
| 408 | `search_knowledge_documents` | buscar documentos | UUID + permissões de setor |
| 439 | `save_private_conversation` | salvar conversa privada | UUID + ambiente permitido |
| 461 | `get_private_conversation` | recuperar conversa | UUID + ambiente permitido |
| 472 | `db_list_memories` | listar memórias | UUID + namespace |
| 487 | `db_save_memory` | criar/atualizar memória | UUID + namespace |
| 520 | `db_evolve_memory` | evoluir memória | UUID + namespace |
| 554 | `db_update_memory` | atualizar memória | UUID + namespace |
| 583 | `db_list_memory_history` | consultar histórico | UUID + namespace |
| 596 | `db_delete_memories_matching` | excluir memórias | UUID + namespace |
| 602 | `db_delete_memory` | excluir memória | UUID |
| 637 | `db_list_projects` | listar projetos | UUID ou organização/equipe explicitamente autorizada |
| 654 | `db_save_project` | criar projeto | UUID + política de compartilhamento |
| 666 | `db_update_project` | atualizar projeto | UUID + autorização do recurso |
| 677 | `db_delete_project` | excluir projeto | UUID + autorização do recurso |
| 720 | `db_save_file` | armazenar arquivo | UUID + setor + política documental |
| 751 | `db_list_files` | listar arquivos | UUID + permissões de setor |
| 765 | `db_get_file` | obter arquivo | UUID + autorização do recurso |
| 774 | `db_delete_file` | excluir arquivo | UUID + autorização do recurso |
| 833 | `db_list_agenda` | listar agenda | UUID |
| 858 | `db_save_agenda_item` | criar item | UUID |
| 870 | `db_update_agenda_item` | atualizar item | UUID + autorização do recurso |
| 881 | `db_delete_agenda_item` | excluir item | UUID + autorização do recurso |
| 887 | `db_list_characters` | listar personagens legados | Fora do produto corporativo; retirar após análise de dependências |
| 893 | `db_save_character` | salvar personagem legado | Fora do produto corporativo; retirar após análise de dependências |
| 908 | `db_delete_character` | excluir personagem legado | Fora do produto corporativo; retirar após análise de dependências |
| 914 | `db_list_conversations` | listar conversas legadas | Migrar para histórico do assistente corporativo ou descontinuar |
| 920 | `db_save_conversation` | salvar conversa legada | Migrar para histórico do assistente corporativo |
| 939 | `db_get_conversation` | recuperar conversa legada | Migrar para histórico do assistente corporativo |
| 945 | `db_delete_conversation` | excluir conversa legada | Migrar para histórico do assistente corporativo |

As funções de normalização de payload não acessam o banco e não devem receber identidade de usuário.

## Requisitos de implementação

1. Criar um contexto autenticado por requisição, preenchido somente após validar a sessão. O contexto deve ser isolado entre threads.
2. Definir explicitamente os escopos: dados privados do usuário, dados compartilhados por organização/setor e dados administrativos. Não usar um único `owner_id` para todos esses conceitos.
3. Adicionar `user_id` obrigatório às funções de persistência privadas e propagar a identidade do handler até cada chamada. Não manter valor padrão `owner`.
4. Aplicar autorização por recurso nas operações de leitura, atualização, exclusão e download. UUID sozinho não substitui verificação de permissão.
5. Projetar o modelo de organização/setor e membership antes de permitir documentos e indicadores compartilhados.
6. Tratar arquivos no storage externo com ownership e autorização antes de gerar qualquer download.
7. Migrar o proprietário legado com transação, backup verificado, relatório de contagem e plano de rollback. Não atribuir automaticamente dados antigos ao primeiro usuário que se cadastrar.
8. Remover gradualmente as tabelas/rotas pessoais e de personagem que não pertencem ao produto, depois de preservar ou descartar os dados conforme política aprovada.

## Testes obrigatórios

- Criar contas A e B em banco de teste isolado.
- Criar conversas, memórias, arquivos, projetos e agenda sob A.
- Confirmar que B não consegue listar, consultar, baixar, atualizar ou excluir qualquer recurso de A, mesmo conhecendo IDs.
- Confirmar que A não acessa dados de B.
- Confirmar que ausência, expiração, revogação e adulteração de sessão bloqueiam todas as rotas privadas.
- Confirmar que troca de usuário no mesmo navegador não reutiliza dados em cache.
- Confirmar que permissões de setor não permitem leitura cruzada indevida.
- Testar migração e rollback com cópia representativa, sem tocar dados de produção.
- Executar testes de concorrência para garantir que o contexto de uma thread não contamine outra.

## Bloqueio de release

Até todos os requisitos e testes acima passarem, o produto não deve ser anunciado como multiusuário, histórico privado, biblioteca setorial segura ou pronto para dados corporativos reais. O PR #155 permanece draft e não deve ser mesclado.
