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


## Auditoria complementar — 2026-12-31

A revisão do código de integração confirmou que a base de contas ainda não está conectada ao escopo de dados das rotas existentes:

- Foram encontradas 39 referências literais ao proprietário `"owner"` em `servidor.py`.
- Os pontos atingem documentos de conhecimento, conversas privadas, memórias e histórico, projetos, arquivos, agenda, personagens e conversas.
- As rotas `/api/account/register`, `/api/account/login` e `/api/account/me` existem na branch, mas as rotas de dados continuam chamando funções que usam o proprietário fixo.
- O frontend principal ainda não apresenta fluxo de login/cadastro de conta individual nem envia `X-Alex-User-Session`; o acesso administrativo legado usa `X-Alex-Session`, que é outro mecanismo.
- O histórico no navegador não comprova sincronização privada entre dispositivos.

### Critério adicional de bloqueio

Não mesclar até que cada função de persistência receba a identidade autenticada obtida no servidor, que as rotas privadas exijam sessão, e que testes automatizados provem isolamento entre duas contas. A migração dos registros legados deve ser explícita, revisável e não pode atribuir automaticamente dados existentes a qualquer nova conta.

A autenticação deve ser integrada à interface e ao ciclo completo de sessão. Avaliar cookie `HttpOnly; Secure; SameSite` em vez de expor token de sessão ao JavaScript. Se o header continuar sendo usado, documentar e testar os riscos de armazenamento e XSS.

Nenhuma alteração de produção foi feita por esta auditoria.
