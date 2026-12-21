# ALEX AUTOPILOT: integração GitHub

## O que esta versão permite

- Ler a árvore do repositório ALEX CORE e arquivos de texto permitidos.
- Criar ou reutilizar branches isoladas `autopilot/*` baseadas em `main`. A criação é idempotente para permitir retomada após interrupções.
- Atualizar somente módulos do agente, testes `tests/test_*.py` e documentação `docs/*.md`.
- Exigir o SHA atual do arquivo antes de cada atualização, bloqueando sobrescritas concorrentes.
- Bloquear caminhos de segredos e conteúdo que pareça conter chaves, tokens ou senhas.
- Abrir ou reutilizar Pull Requests em rascunho para `main`.
- Consultar CI por branch/SHA e inspecionar jobs/etapas.
- Impedir que uma missão que abriu PR seja declarada concluída sem CI aprovado para a mesma branch.

## O que continua proibido

- Shell arbitrário, execução de código do modelo, alteração de `main`, merge de PR, deploy, edição de segredos, controle de GPU e acesso aos chats privados.
- Escrita fora da allowlist de caminhos.
- Escrita sem `expected_sha` correspondente ao arquivo atual.
- Escrita sem o token do GitHub configurado no ambiente privado do servidor.

## Configuração de credencial

Para habilitar escrita, configure `ALEX_AUTOPILOT_GITHUB_TOKEN` diretamente no painel seguro do Render. Use um Fine-grained Personal Access Token limitado somente ao repositório `simithalex10-png/Alex-core`, com:

- `Contents: Read and write` para criar branches e atualizar arquivos.
- `Pull requests: Read and write` para abrir PRs em rascunho.
- `Actions: Read-only` para consultar execuções e etapas de CI de forma autenticada. Em repositório público, a leitura também pode funcionar sem esse escopo, sujeita a limites menores.

Não use token clássico amplo, não coloque o valor no GitHub, no código, em logs ou em mensagens do chat. Sem a variável, as operações de escrita falham de forma fechada. A leitura pública do repositório e do CI continua disponível sem esse segredo.

## Fluxo de uma missão de engenharia

1. A missão é planejada e aguarda aprovação administrativa.
2. O Desenvolvedor lê os arquivos necessários e recebe seus SHAs.
3. Cria uma branch `autopilot/<identificador>`.
4. Atualiza somente arquivos permitidos, sempre com SHA esperado.
5. Abre um PR em rascunho para `main`.
6. Consulta o CI da mesma branch. Enquanto estiver pendente, a auditoria aguarda; em falha, a missão fica bloqueada/pausada.
7. A aprovação humana continua necessária para merge e publicação.

## Limites operacionais

- O conteúdo lido é limitado a 16.000 caracteres por arquivo e 200 KB de tamanho original.
- Cada arquivo escrito é limitado a 16.000 caracteres.
- Os nomes de branch aceitos seguem `autopilot/<identificador>`.
- A API GitHub tem limites de taxa; erros de limite são reportados sem repetir indefinidamente.
- O worker atual roda no serviço web do Render. No plano Free, suspensão/reinício do serviço pode interromper o trabalho. Não há garantia de execução 24/7.
- Um worker dedicado exige serviço de background separado e pode gerar custo; não é provisionado automaticamente.

## Como saber o que realmente aconteceu

Separar sempre: planejado, aprovado, executado, testado, PR aberto, CI aprovado, mergeado e publicado. Um PR aberto não significa merge; CI aprovado não significa produção atualizada.