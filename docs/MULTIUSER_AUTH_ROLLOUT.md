# Multiusuário: base de autenticação e estado de integração

## O que esta branch adiciona
- Tabela `alex_user_accounts` com UUID por conta, nome único, hash Argon2id, papel e estado ativo.
- Tabela `alex_user_sessions` com sessões revogáveis, hash do token e expiração.
- Cadastro condicionado a `ALEX_USER_REGISTRATION_CODE`.
- Assinatura HMAC das sessões com `ALEX_USER_SESSION_SIGNING_KEY` (mínimo 32 caracteres).
- Testes de validação de entrada e rejeição de tokens malformados.

## O que ainda NÃO está habilitado
Esta branch é somente a fundação de identidade. Ela ainda não liga os endpoints de cadastro/login à interface, não exige sessão de conta no chat e ainda não troca o escopo fixo `owner` das consultas de conversa pelo UUID autenticado. Portanto, não deve ser mesclada nem publicada como solução de privacidade.

## Próximas etapas obrigatórias antes de produção
1. Integrar rotas de cadastro, login, sessão atual e logout.
2. Exigir sessão de conta no chat e em todas as operações de histórico.
3. Alterar SELECT/INSERT/UPDATE/DELETE para filtrar por `owner_id` autenticado no servidor; nunca aceitar owner_id do corpo/query.
4. Implementar interface de login/cadastro e guardar token com estratégia segura; remover dependência de histórico local como fonte principal.
5. Definir migração dos registros legados `owner` sem expor dados a novas contas.
6. Testar duas contas em navegadores separados, acesso cruzado por ID, logout, revogação, expiração, concorrência e sincronização entre dispositivos.
7. Rodar toda a suíte, smoke browser e validar deploy de staging antes de produção.

## Configuração prevista
- `ALEX_USER_REGISTRATION_CODE`: código de convite privado para criar contas.
- `ALEX_USER_SESSION_SIGNING_KEY`: segredo aleatório forte com pelo menos 32 caracteres.
- `DATABASE_URL`: PostgreSQL existente.

Não habilitar cadastro público sem proteção antiabuso, política de recuperação de conta e decisão explícita sobre verificação de e-mail.
