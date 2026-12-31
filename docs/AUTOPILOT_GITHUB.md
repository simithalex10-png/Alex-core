# ALEX AUTOPILOT: integração GitHub

## O que esta versão permite

- Ler a árvore do repositório ALEX CORE e arquivos de texto permitidos.
- Buscar texto em arquivos UTF-8 de até 250 KB e retornar até dez trechos com linhas de contexto e SHA, sem despejar o arquivo inteiro no contexto do modelo.
- Criar ou reutilizar branches isoladas autopilot/* baseadas em main. A criação é idempotente para permitir retomada após interrupções.
- Criar arquivos novos permitidos de até 16 mil caracteres, sem sobrescrever arquivos existentes.
- Atualizar arquivos pequenos de até 16 mil caracteres com SHA esperado.
- Aplicar uma substituição textual exata e única em arquivos de até 250 KB, com SHA esperado; cada trecho antigo/novo é limitado a 12 mil caracteres.
- Abrir ou reutilizar Pull Requests em rascunho para main.
- Consultar CI por branch/SHA e inspecionar jobs/etapas.
- Impedir que uma missão que abriu PR seja declarada concluída sem CI aprovado para a mesma branch.

A allowlist de escrita inclui módulos Python da raiz, frontend estático da raiz, testes tests/test_*.py, documentação docs/*.md e arquivos .js/.css/.html em static/. Caminhos de configuração, workflows, dependências, scripts, migrações e segredos são bloqueados. Não existe ferramenta para excluir arquivos.

## O que continua proibido

- Shell arbitrário ou execução de código do modelo dentro do serviço.
- Alteração direta de main, merge de PR ou deploy.
- Edição de render.yaml, requirements/lockfiles, .github/workflows, scripts, migrações, segredos ou credenciais.
- Acesso a chats privados e conteúdo sensível do usuário.
- Sobrescrita de arquivo sem SHA atual, patch com ocorrência ambígua ou criação sobre arquivo existente.

## Configuração de credencial

Para habilitar escrita, configure ALEX_AUTOPILOT_GITHUB_TOKEN diretamente no painel seguro do Render. Use um Fine-grained Personal Access Token limitado somente ao repositório simithalex10-png/Alex-core, com:

- Contents: Read and write para criar branches, criar arquivos e atualizar conteúdo.
- Pull requests: Read and write para abrir PRs em rascunho.
- Actions: Read-only para consultar execuções e etapas de CI.

Não conceda Administration, Secrets, Deployments ou permissões de outros repositórios. Não use token clássico amplo, não coloque o valor no GitHub, no código, em logs ou em mensagens do chat. Sem a variável, as operações de escrita falham de forma fechada. A leitura pública do repositório e do CI continua disponível sem esse segredo.

Na auditoria de 23/12/2026, ALEX_AUTOPILOT_GITHUB_TOKEN não estava presente no ambiente Render. Portanto, os novos recursos estão integrados no código, mas a escrita do Autopilot no site ainda não pode ser ativada até que o proprietário configure o segredo.

## Fluxo de uma missão de engenharia

1. A missão é planejada e aguarda aprovação administrativa.
2. O Desenvolvedor lê arquivos ou busca trechos e registra os SHAs.
3. Cria uma branch autopilot/<identificador>.
4. Cria arquivos novos ou aplica patches exatos apenas em caminhos permitidos.
5. Abre um PR em rascunho para main.
6. Consulta o CI da mesma branch. Enquanto estiver pendente, a auditoria aguarda; em falha, a missão fica bloqueada/pausada.
7. A aprovação humana continua necessária para merge e publicação.

## Limites operacionais

- Leitura direta: até 16 mil caracteres retornados; busca contextual em arquivos de até 250 KB.
- Criação de arquivo e atualização integral: até 16 mil caracteres.
- Patch textual: arquivo até 250 KB, uma ocorrência exata, SHA atual e trechos antigo/novo até 12 mil caracteres.
- Nomes de branch aceitos: autopilot/<identificador>.
- A API GitHub tem limites de taxa; erros são reportados sem repetição indefinida.
- O worker atual roda no serviço web do Render. No plano Free, suspensão/reinício pode interromper o trabalho. Não há garantia de execução 24/7.
- Não há executor isolado/sandbox gerenciado pelo Autopilot; os testes são executados pelo GitHub Actions.
- Um worker dedicado exige serviço de background separado e pode gerar custo; não é provisionado automaticamente.

## Como saber o que realmente aconteceu

Separar sempre: planejado, aprovado, executado, testado, PR aberto, CI aprovado, mergeado e publicado. Um PR aberto não significa merge; CI aprovado não significa produção atualizada.
