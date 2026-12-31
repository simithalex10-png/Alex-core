# ALEX AUTOPILOT: estado operacional e limites reais

## Estado implementado na main

O ALEX CORE possui fila de missões persistida em PostgreSQL, separação de especialistas, aprovação administrativa, execução de ferramentas registradas, revisões por etapa, auditoria de conclusão, recuperação de etapas interrompidas e heartbeats de workers.

O worker pode ser executado em processo separado com:

```bash
python agent_worker.py
```

O servidor web também pode iniciar um worker em thread quando AGENT_WORKER_ENABLED=true. No Blueprint atual essa opção está habilitada, então o worker compartilha o ciclo de vida e os recursos do serviço web.

## O que o worker realmente faz

Ferramentas permitidas no registro atual:

- search_web: pesquisa web limitada.
- search_memory: pesquisa memórias permitidas do proprietário.
- task_history e compare_tasks: consulta histórico de missões.
- analyze_python: compila sintaxe sem executar o código.
- analyze_text_file: analisa texto fornecido explicitamente.
- generate_report: cria relatórios Markdown.
- creative_ideation e plan_task: ideação e planejamento revisável.
- github_list_files e github_read_file: inspecionam o repositório autorizado.
- github_search_file: busca texto em arquivos UTF-8 de até 250 KB e retorna até dez trechos limitados com linha e SHA.
- github_create_branch: cria ou reutiliza branch autopilot/* baseada em main.
- github_commit_file: atualiza arquivo pequeno, até 16 mil caracteres, com SHA esperado.
- github_create_file: cria arquivo novo permitido, até 16 mil caracteres, sem sobrescrever arquivo existente.
- github_replace_text: substitui uma ocorrência exata e única em arquivo de até 250 KB, com SHA esperado e trechos antigo/novo de até 12 mil caracteres.
- github_open_pull_request: abre ou reutiliza PR em rascunho para main.
- github_check_ci: consulta até dez execuções recentes do GitHub Actions por SHA completo ou branch autopilot/*.
- github_ci_details: consulta jobs e etapas, mas não baixa logs completos.

**Limite importante:** o Autopilot pode alterar módulos Python da raiz, frontend estático, testes, documentação e arquivos-fonte em static/, sempre em branch isolada. Não executa shell arbitrário, não exclui arquivos, não faz merge e não publica deploy.

## Execução isolada e evidências de CI

A execução automatizada de testes ocorre no workflow versionado do GitHub Actions, em runner efêmero acionado pelo PR. O Autopilot não recebe shell genérico nem escolhe comandos arbitrários; consulta o estado dos workflows por SHA ou branch autopilot/*. Somente success é evidência de aprovação. pending, failure, neutral e not_found devem ser relatados sem alegar validação concluída.

A auditoria de missão bloqueia a conclusão se um PR aberto pelo próprio plano não tiver github_check_ci concluído com success para a mesma branch. Enquanto CI estiver pending, a missão permanece em auditoria e o worker consulta novamente o estado atual da branch após 15 segundos.

Ainda não existe executor local/isolado controlado diretamente pelo Autopilot nem download/análise de logs completos de falha. A ferramenta identifica o job e a etapa com falha, mas ainda não extrai traceback/saída detalhada. O código testado é executado pelo GitHub Actions, não dentro do serviço web.

## Integração GitHub

- O repositório permitido é fixado em simithalex10-png/Alex-core; outra configuração é recusada.
- A API pública do GitHub é consultada sem token para leitura, com timeout e resposta limitada.
- Caminhos absolutos, traversal (..), .git, .ssh, arquivos .env, nomes com secret, credential ou token, chaves privadas e certificados são bloqueados ou omitidos.
- A busca contextual aceita arquivos UTF-8 de até 250 KB; retorna no máximo dez correspondências com contexto limitado. A leitura direta retorna até 16 mil caracteres.
- A allowlist de escrita aceita módulos Python da raiz, frontend estático da raiz, README.md, tests/test_*.py, docs/*.md e arquivos .js/.css/.html em static/.
- Configurações de deploy, render.yaml, workflows .github, dependências e lockfiles, scripts, migrações, arquivos binários e segredos não podem ser escritos pelo Autopilot.
- A criação de branch aceita somente autopilot/<identificador> e parte exclusivamente de main.
- github_create_file só cria arquivo inexistente; nunca sobrescreve.
- github_replace_text exige SHA atual e uma única ocorrência exata do trecho antigo. Se houver zero ou múltiplas ocorrências, a operação falha sem commit.
- github_commit_file exige SHA esperado. A criação e atualização não podem escrever diretamente em main.
- Não há ferramenta para excluir arquivos, fazer merge ou publicar deploy.
- A abertura de PR é idempotente e começa como rascunho para revisão humana.
- ALEX_AUTOPILOT_GITHUB_TOKEN deve ser fine-grained e limitado somente a este repositório, com Contents: Read and write, Pull requests: Read and write e Actions: Read-only. Não conceder Administration, Secrets, Deployments ou permissões de outros repositórios.
- Na auditoria de 23/12/2026, ALEX_AUTOPILOT_GITHUB_TOKEN não estava presente no ambiente Render; portanto, as ferramentas de escrita do Autopilot permanecem desabilitadas até o proprietário configurar o segredo.
- Sem token, leitura pública continua disponível; erros de rate limit são tratados como indisponibilidade, não como ausência de arquivos.

## Persistência e recuperação

- Missões, etapas, aprovações, revisões, mensagens e atividade são armazenadas no PostgreSQL.
- O worker consulta a fila em intervalos configuráveis por AGENT_WORKER_POLL_SECONDS.
- A concorrência é limitada por AGENT_MAX_CONCURRENCY e tem teto de duas tarefas.
- Etapas antigas em execução podem ser recuperadas após reinicialização.
- Heartbeats são persistidos no PostgreSQL a cada 15 segundos, com estado running, paused ou stopped.
- O endpoint administrativo /api/agents/worker consulta esses heartbeats e marca registros sem atualização por 45 segundos como inativos.
- Heartbeat é sinal de vida do loop, não prova de que uma subtarefa específica está progredindo; fila e etapas continuam sendo a fonte de verdade.
- Auditorias e vereditos persistidos podem ser retomados sem repetir chamadas ao modelo.
- O replanejamento é limitado a três ciclos.

## Limitações de hospedagem

O render.yaml declara apenas um serviço web. O worker é iniciado como thread dentro desse serviço, não como serviço independente.

Consequências:

- Se o serviço web reiniciar, o worker reinicia junto.
- Se o serviço gratuito entrar em suspensão, não há garantia de execução contínua.
- O worker compete por CPU e memória com o servidor HTTP.
- Um serviço de background worker separado no Render pode exigir plano pago; não é provisionado automaticamente.
- Não há garantia de execução enquanto provedor ou banco estiver indisponível.

Para operação dedicada, o comando de start pode ser python agent_worker.py, usando o mesmo repositório, região e DATABASE_URL. Não provisionar automaticamente sem avaliar custo e aprovação do proprietário.

## Barreiras de segurança

- Novas missões exigem aprovação administrativa.
- Missões críticas exigem confirmação adicional.
- O modelo só pode escolher ferramentas registradas e validadas.
- Argumentos são validados por schema e orçamento de caracteres.
- Chats privados administrativos não são namespaces de memória acessíveis às ferramentas multiagentes.
- Nenhuma ferramenta executa shell arbitrário, altera main, exclui arquivos, faz merge ou publica deploy.
- Uma missão aprovada pode criar branch isolada, criar arquivos permitidos e aplicar patches com SHA; o PR continua sujeito a revisão humana.

## Próximas etapas

1. Configurar ALEX_AUTOPILOT_GITHUB_TOKEN no Render com as permissões mínimas listadas acima; sem ele, escrita permanece desabilitada.
2. Adicionar execução de testes isolada gerenciada pelo Autopilot, sem credenciais de produção.
3. Implementar limite agregado de diff e orçamento por missão, além de limites de tentativas, tempo e concorrência.
4. Baixar e resumir logs detalhados dos jobs do GitHub Actions.
5. Mover lockout de autenticação para armazenamento compartilhado antes de escalar para múltiplas instâncias.
6. Estabelecer retenção para a trilha de auditoria.
7. Separar worker do serviço web quando houver capacidade e orçamento para hospedagem dedicada.

## Critério de comunicação

Nunca declarar tarefa concluída sem evidência registrada. Distinguir sempre implementado no código, validado por teste automatizado, testado com integração real, bloqueado por credencial/permissão e publicado em produção. Worker ou tarefa persistida não significam execução contínua garantida.
