# Migração segura do histórico legado `owner`

Este plano não executa a migração. Ele descreve como mover o histórico hoje gravado com `owner_id = 'owner'` para a conta pessoal do Alex, sem apagar dados.

## Estado atual

- A sessão administrativa continua lendo e gravando o proprietário legado `owner`.
- Uma conta pessoal lê e grava somente o próprio UUID.
- O histórico antigo não aparece para uma conta nova até ser migrado.
- Nada neste plano remove linhas, tabelas ou o banco `alex-core-memory`.

## Pré-condições

1. Backup verificado do PostgreSQL, com restore testado fora de produção.
2. Conta do Alex criada pelo cadastro normal, com o UUID anotado.
3. `ALEX_USER_SESSION_SIGNING_KEY` e `ALEX_USER_REGISTRATION_CODE` configurados pelo responsável. Esta frente não altera variáveis do Render.
4. Janela em que ninguém grava histórico administrativo.

## Passos

1. Contar, por tabela, as linhas com `owner_id = 'owner'`: conversas, memórias, histórico de memória, personagens, projetos, arquivos, agenda, documentos e conversas privadas.
2. Confirmar que o UUID de destino existe em `alex_user_accounts` e está ativo.
3. Em uma transação, copiar cada linha legada para o UUID do Alex, preservando ids, textos, arquivos e datas. Não atualizar a linha `owner` nesta etapa.
4. Se a cópia colidir com um id já existente na conta do Alex, parar e revisar. Não sobrescrever.
5. Recontar as linhas do UUID do Alex e comparar com a contagem legada.
6. Entrar com a conta do Alex e conferir conversas, memórias e histórico por id.
7. Manter as linhas `owner` intactas até essa conferência. A remoção, se um dia for feita, é uma etapa separada e explícita.
8. Só depois da conferência, a sessão administrativa pode passar a usar o UUID do Alex. Até lá, o painel administrativo continua no legado para não esconder o histórico atual.

## O que não fazer

- Não apagar linhas `owner` durante a cópia.
- Não reatribuir o histórico legado a todas as contas.
- Não migrar em produção sem backup e sem a conta de destino já criada.
- Não usar este documento como autorização para executar a migração.
