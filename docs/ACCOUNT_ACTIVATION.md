# Ativar contas em produção

Este documento descreve o caminho seguro para ligar cadastro e login de contas no ALEX CORE. Ele não altera o Render, não executa migração e não autoriza colocar segredo no repositório.

## O que precisa existir

O servidor só emite sessão de conta quando estas duas variáveis estão definidas no ambiente do serviço:

- `ALEX_USER_SESSION_SIGNING_KEY`: segredo aleatório com pelo menos 32 caracteres. Assina a sessão `X-Alex-User-Session`.
- `ALEX_USER_REGISTRATION_CODE`: código de convite exigido no cadastro.

`DATABASE_URL` também precisa apontar para o PostgreSQL já usado pelo serviço. Sem banco, o cadastro falha fechado.

O login administrativo legado (`ALEX_ACCESS_PASSWORD_HASH` e `ALEX_SESSION_SIGNING_KEY`) continua independente. Ativar contas não substitui esse login e não move o histórico `owner`.

## Como gerar os valores

Gere os dois valores fora do Git, fora de issue, fora de chat e fora de log.

1. Em uma máquina confiável, gere a chave de sessão com um gerador criptográfico. O valor precisa ter 32 caracteres ou mais.
2. Gere o código de cadastro do mesmo modo. Não reutilize a senha administrativa nem a chave de sessão.
3. Guarde os valores só no gerenciador de segredos ou no painel privado do Render.
4. Não cole o valor em commit, pull request, documentação, print ou mensagem.

Este repositório não contém os valores de produção. Os testes usam apenas segredos locais de CI, que não servem para produção.

## Como configurar no Render

Quem administra o serviço faz isto no painel privado, sem enviar o valor para outra pessoa pelo repositório:

1. Abrir o serviço `alex-core-ve51`.
2. Em Environment, criar `ALEX_USER_SESSION_SIGNING_KEY` e `ALEX_USER_REGISTRATION_CODE`.
3. Salvar e esperar o serviço reiniciar.
4. Não alterar plano, banco ou outras variáveis nesta etapa.

Trocar `ALEX_USER_SESSION_SIGNING_KEY` invalida as sessões de conta já emitidas. Trocar `ALEX_USER_REGISTRATION_CODE` impede novos cadastros com o código antigo. Contas já criadas continuam existindo.

## Como conferir sem expor o segredo

1. Confirmar `/health` com o commit publicado.
2. Tentar cadastro com código errado. A API deve recusar e não criar conta.
3. Cadastrar uma conta de teste com o código correto, digitado só no formulário.
4. Entrar e confirmar `/api/account/me` com `X-Alex-User-Session`.
5. Confirmar que essa conta não lê conversa de outra conta.
6. Confirmar que o login administrativo por senha continua abrindo o painel legado.

Não registrar o código, a chave, a senha ou o token da sessão.

## O que não fazer

- Não colocar valor real neste arquivo, no README ou em teste versionado.
- Não enviar o código de cadastro em URL.
- Não usar a chave de sessão de conta como senha administrativa.
- Não migrar o histórico `owner` só porque as contas foram ativadas. A migração tem plano próprio em `docs/OWNER_HISTORY_MIGRATION.md` e não faz parte desta ativação.
- Não apagar contas nem sessões para “limpar” uma configuração errada. Corrija a variável e teste de novo.
