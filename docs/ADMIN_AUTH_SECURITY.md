# Segurança administrativa — ALEX CORE

## Requisitos de produção

- Configure `ALEX_ACCESS_PASSWORD_HASH` com um hash Argon2id criado fora do repositório.
- Configure `ALEX_SESSION_SIGNING_KEY` como segredo aleatório dedicado, independente da senha administrativa, com pelo menos 32 caracteres.
- O backend não aceita mais `ALEX_ACCESS_PASSWORD` como credencial de autenticação. A variável legada pode permanecer temporariamente no ambiente sem ser usada; remova-a após a validação da implantação.
- Sessões são assinadas com material derivado da chave dedicada e do hash Argon2id atual. Alterar o hash revoga sessões anteriores.
- Nunca coloque valores dessas variáveis em issues, commits, logs ou mensagens.

## Implantação segura

1. Confirmar que as duas variáveis exigidas estão provisionadas no serviço Render sem revelar seus valores.
2. Integrar esta alteração somente após CI aprovado.
3. Confirmar deploy e SHA publicado.
4. Testar login administrativo e rejeição de senha incorreta em sessão autenticada de teste.
5. Confirmar que sessões existentes são renovadas quando necessário.
6. Remover a variável legada `ALEX_ACCESS_PASSWORD` pelo painel seguro depois de validar o login com Argon2id.

## Compatibilidade

A alteração falha de forma fechada se faltar o hash Argon2id ou se a chave de assinatura dedicada tiver menos de 32 caracteres. Isso é intencional: não há fallback para senha em texto puro nem para assinatura baseada na credencial. O teste automatizado cobre ambos os casos, além de rejeitar parâmetros Argon2id abaixo do piso de 64 MiB, 3 iterações e paralelismo 2.
