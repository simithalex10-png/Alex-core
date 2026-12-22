# Equipe 04 — Segurança e Administração

Data: 2026-12-22  
Branch: `audit/team-04-security-admin-2026-12-22`  
Base: `audit/team-03-backend-ai-voice-2026-12-22`

## Resumo executivo

A auditoria confirma que as rotas administrativas principais já passam por autorização no servidor, não apenas pela interface. Foram encontradas e corrigidas falhas no ciclo de sessão: a emissão assinava o token com uma chave derivada, mas a validação de requisições comuns usava diretamente a credencial. Com `ALEX_SESSION_SIGNING_KEY` configurada, isso fazia as sessões falharem. A validação agora usa a mesma chave derivada usada na emissão.

Também foram endurecidos os requisitos de autenticação: somente hashes com prefixo Argon2id são aceitos como hash; senhas enviadas têm limite de tamanho; a senha legada em texto puro fica desabilitada por padrão e só pode ser ativada explicitamente para migração; a chave de sessão dedicada é obrigatória e precisa ter ao menos 32 caracteres.

## Correções implementadas

1. **Argon2id:** validação estrita de hash Argon2id, com piso de 64 MiB, 3 iterações e paralelismo 2; limites superiores de 256 MiB, 10 iterações e paralelismo 8 evitam parâmetros extremos no hash configurado. O hasher de referência usa `PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)`. Hash inválido, algoritmo diferente, parâmetros abaixo do piso ou senha excessivamente longa falham fechados.
2. **Força bruta:** bloqueio progressivo por IP após cinco falhas em janela de 15 minutos, com cooldown inicial de 60 segundos e máximo de uma hora. Sucesso limpa o contador.
3. **Sessões:** tokens agora incluem nonce aleatório, assinatura HMAC-SHA256, expiração de oito horas e validação estrita de formato. A emissão e a validação usam a mesma chave derivada de `ALEX_SESSION_SIGNING_KEY` e da credencial atual. Rotacionar hash ou signing key invalida as sessões.
4. **Configuração legada:** `ALEX_ACCESS_PASSWORD` não é aceita por padrão. Para migração temporária, é necessário definir `ALEX_ALLOW_LEGACY_PASSWORD=true`; remova essa opção após configurar `ALEX_ACCESS_PASSWORD_HASH`.
5. **Autorização:** `require_access()` continua protegendo rotas administrativas no servidor. TTS, chats privados, memória, personagens, conversas, agentes, provedores e recursos criativos não dependem de ocultação de botões.
6. **Auditoria:** eventos de login (sucesso, falha e bloqueio), acesso administrativo permitido/negado e entrega do editor privado registram apenas metadados. PostgreSQL recebe os eventos em `alex_security_audit`; se o banco estiver indisponível, o fallback é stdout. Senhas, tokens, prompts e corpos de requisição não são gravados.
7. **Editor privado:** a página de autenticação pode ser pública; o HTML real do editor só é entregue após validar sessão assinada pelo servidor.

## Isolamento de conversas

- `/api/admin/adult/chat` e `/api/admin/chat` exigem sessão administrativa antes de executar o handler.
- Histórico adulto usa namespace `admin_adult_chat`; criador usa `admin_creator_chat`.
- O chat público não possui rota para ler `alex_private_conversations`; as rotas de histórico privado exigem sessão.
- `private_memory_context()` rejeita namespaces não privados e só aceita os dois namespaces administrativos explicitamente permitidos.
- A proteção é aplicada no backend; a interface não é a fronteira de segurança.

## Revisão OWASP Top 10 (avaliação estática)

| Área | Resultado |
|---|---|
| A01 Broken Access Control | Rotas administrativas centrais protegidas no servidor; testes negativos adicionados. Revisar novamente quando novas rotas forem adicionadas. |
| A02 Cryptographic Failures | Argon2id e HMAC-SHA256; chave dedicada obrigatória; segredo legado desabilitado por padrão. |
| A03 Injection | Consultas SQL observadas usam parâmetros; não foi identificada concatenação de entrada em SQL nos caminhos auditados. |
| A04 Insecure Design | Isolamento por namespace; limite e bloqueio de autenticação; dependência de armazenamento de auditoria documentada. |
| A05 Security Misconfiguration | Configuração de produção exige hash Argon2id e chave de sessão de 32+ caracteres. CSP ainda contém `unsafe-inline`, dívida técnica. |
| A06 Vulnerable Components | Dependências precisam de varredura automatizada atualizada no CI; esta revisão estática não substitui SCA. |
| A07 Identification and Authentication Failures | Correção de assinatura/validação, nonce, TTL, Argon2id e lockout progressivo. |
| A08 Software and Data Integrity Failures | Não foi realizada revisão completa de cadeia de build/artefatos; adicionar pinning/attestation como etapa separada. |
| A09 Security Logging and Monitoring Failures | Eventos administrativos registrados sem conteúdo sensível; stdout é fallback se PostgreSQL cair. |
| A10 SSRF | Provedores e URLs externas devem permanecer allowlisted; revisão completa dos módulos de geração/ingestão ainda necessária. |

## Limitações e riscos residuais

- O bloqueio progressivo e o rate limit atuais são por processo. Em múltiplas instâncias Render, cada instância terá seus próprios contadores. Para proteção distribuída, configurar rate limiting/WAF no edge ou migrar os contadores para Redis/PostgreSQL compartilhado.
- Os registros de auditoria são persistidos no PostgreSQL quando disponível; stdout é apenas fallback operacional, não trilha durável.
- A chave `ALEX_SESSION_SIGNING_KEY` deve ser um segredo aleatório de pelo menos 32 caracteres, idealmente 64 bytes gerados por CSPRNG, configurado apenas no ambiente privado do Render.
- Produção com somente `ALEX_ACCESS_PASSWORD` ficará bloqueada por padrão. Configure `ALEX_ACCESS_PASSWORD_HASH` e `ALEX_SESSION_SIGNING_KEY`; não coloque valores reais no repositório.
- A árvore versionada não contém nomes óbvios de arquivos `.env`, chaves privadas ou service-account. Uma varredura por padrões de chaves literais também não encontrou correspondências nos arquivos principais de frontend e nos módulos de credenciais/provedores inspecionados; isso não equivale a uma varredura exaustiva de todo o histórico Git.
- Não foi possível comprovar o estado real das variáveis secretas do Render sem acesso autorizado ao ambiente; nenhum segredo foi lido ou alterado nesta missão.
- A revisão OWASP é estática e direcionada aos caminhos de autenticação/administração; não é certificação nem pentest externo.
- A sessão é stateless; revogação imediata exige rotacionar hash/chave. Logout no browser deve descartar o token local.
- A proteção contra CSRF depende de não habilitar CORS permissivo e do uso do header customizado `X-Alex-Session`; revisar se a política CORS mudar.

## Testes adicionados

`tests/test_security_admin.py`, `tests/test_admin_auth.py` e `tests/test_servidor.py` cobrem:
- Argon2id válido, hash inválido e senha excessivamente longa;
- desativação padrão da senha em texto puro e opt-in temporário;
- exigência de signing key dedicada;
- nonce, integridade HMAC e expiração de sessão;
- bloqueio progressivo e reset após autenticação válida;
- rejeição de namespaces de memória fora dos ambientes privados;
- separação dos handlers de chat público e histórico administrativo;
- ausência de conteúdo de senha/token/body no helper de auditoria.

Os testes são automatizados, mas ainda precisam executar no CI desta branch. A consulta GitHub Actions/check-runs não retornou nenhuma execução para o head atual; por isso, nenhum teste é declarado como aprovado. Não houve pentest externo, teste contra instâncias Render em produção, alteração de secrets, merge ou deploy.
