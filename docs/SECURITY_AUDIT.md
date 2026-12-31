# Segurança administrativa e trilha de auditoria

## Autenticação

- Senhas administrativas são verificadas exclusivamente por hash Argon2id.
- A assinatura de sessão deriva de `ALEX_SESSION_SIGNING_KEY` (mínimo de 32 caracteres) e do hash Argon2id atual.
- Cada sessão inclui nonce aleatório, assinatura HMAC-SHA256 e expiração de oito horas.
- Alterar o hash ou a chave invalida sessões existentes; após a publicação da mudança de nonce, administradores podem precisar entrar novamente.
- O login administrativo e as rotas protegidas possuem bloqueio progressivo após falhas repetidas de autenticação. O contador atual é local ao processo; antes de escalar para múltiplas instâncias, ele deve migrar para um armazenamento compartilhado.
- A senha legada em texto puro não é aceita pelo backend atual.

## Trilha de auditoria

A tabela `alex_security_audit` registra apenas eventos administrativos mínimos:

- evento e resultado;
- IP do cliente validado;
- caminho da rota sem query string;
- método HTTP;
- horário gerado pelo PostgreSQL.

A trilha não armazena corpo da requisição, senha, token de sessão, prompt, conteúdo de conversa ou cabeçalho de autorização. O campo de IP é dado operacional sensível e deve permanecer acessível somente a administradores; a retenção automática ainda precisa ser definida. Se o banco estiver indisponível, o fallback em stdout registra apenas evento, resultado, caminho, método e classe do erro, sem IP ou conteúdo sensível.

A trilha é acessível somente por ferramentas administrativas com acesso ao PostgreSQL. Não há endpoint público de leitura.

## Voz da Frieren

`POST /api/voice/synthesize` permanece acessível sem sessão administrativa para que a experiência pública da companheira não seja bloqueada por login. A rota continua sob o rate limit de requisições do servidor. O TTS neural só funciona quando as credenciais do provedor estiverem configuradas; a criação de voz personalizada não é executada automaticamente e pode gerar cobrança.

`POST /api/live/session` exige sessão administrativa (`X-Alex-Session`) pelo mesmo `require_access` das demais rotas privadas. Pedidos sem sessão recebem 401 e não disparam `create_live_session`, portanto não recebem `authToken` do provedor. A rota mantém o limite próprio mais baixo por IP, além do limite geral.

## Cabeçalhos e conectores

- Todas as respostas HTTP recebem `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy` e `Permissions-Policy`.
- `Strict-Transport-Security` é enviado quando o proxy informa `X-Forwarded-Proto: https`.
- Arquivos SVG públicos usam CSP sem execução de script.
- `POST /mcp` e as rotas `/api/creative/gpu/worker/*` passam por limite de taxa por IP.
- `POST /api/private-character-editor` rejeita `Origin`/`Referer` de outro host, aplica o limite de requisições e o bloqueio progressivo após tokens inválidos.

## Validação

Os testes verificam:
- unicidade do nonce e expiração de sessão;
- rejeição de tokens malformados;
- remoção de query strings da auditoria;
- allowlist de eventos, resultados e métodos;
- ausência de IP, tokens e conteúdo no fallback de log;
- preservação do acesso público ao TTS com rate limit;
- cabeçalhos de segurança, CSP de SVG, autenticação e limite de sessão ao vivo, limite dos conectores e origem do editor privado.

A criação da tabela é aditiva e não altera registros existentes. Nenhum dado de produção foi migrado ou removido nesta implementação.
