# ALEX AUTOPILOT: estado operacional e limites reais

## Estado implementado nesta branch

O ALEX CORE já possui uma fila de missões persistida em PostgreSQL, separação de especialistas, aprovação administrativa, execução de ferramentas permitidas, revisões por etapa, auditoria de conclusão e recuperação de etapas interrompidas.

O worker pode ser executado em processo separado com:

```bash
python agent_worker.py
```

O servidor web também pode iniciar um worker em thread quando `AGENT_WORKER_ENABLED=true`. No blueprint atual, essa opção está habilitada. Isso significa que o worker compartilha o ciclo de vida e os recursos do serviço web.

## O que o worker realmente faz

Ferramentas permitidas no registro atual:

- `search_web`: pesquisa web limitada e retorna resultados.
- `search_memory`: pesquisa memórias permitidas do proprietário.
- `task_history` e `compare_tasks`: consulta histórico de missões.
- `analyze_python`: compila sintaxe sem executar o código.
- `analyze_text_file`: analisa somente texto fornecido explicitamente.
- `generate_report`: cria relatórios Markdown.
- `creative_ideation`: solicita ideias ao provedor Gemini.
- `plan_task`: cria um plano revisável.
- `github_list_files` e `github_read_file`: inspecionam o repositório autorizado.
- `github_create_branch`: cria branch isolada `autopilot/*` a partir de `main`.
- `github_commit_file`: atualiza arquivos autorizados em branch isolada, exigindo SHA esperado.
- `github_open_pull_request`: abre um PR em rascunho para `main`, reutilizando um PR aberto existente quando aplicável.
- `github_check_ci`: consulta até dez execuções recentes do GitHub Actions por SHA completo ou resolve uma branch `autopilot/*` para seu SHA atual; considera apenas a tentativa mais recente de cada workflow e classifica o resultado como `pending`, `success`, `failure`, `neutral` ou `not_found`.
- `github_ci_details`: consulta jobs e etapas de uma execução Actions, destacando nomes, estados e etapas com falha; não baixa logs completos.\n- `github_ci_details`: consulta os jobs de uma execução e identifica os nomes das etapas que falharam, sem executar código ou alterar o workflow.

**Limite importante:** o Autopilot pode criar branches e commits isolados em módulos de agente, testes e documentação, além de abrir PRs em rascunho quando essa etapa estiver no plano. Não executa shell arbitrário dentro do processo web, não faz merge e não publica deploys.

## Execução isolada e evidências de CI

A execução automatizada de testes de código ocorre no workflow versionado do GitHub Actions, em runner efêmero, acionado pelo PR. O Autopilot não recebe um shell genérico nem escolhe comandos arbitrários: ele consulta o estado dos workflows por SHA ou branch `autopilot/*`. A ferramenta considera a tentativa mais recente de cada workflow. Somente `success` é evidência de aprovação; `pending`, `failure`, `neutral` e `not_found` devem ser relatados sem alegar validação concluída. A auditoria de missão também bloqueia a conclusão se um PR aberto pelo próprio plano não tiver uma etapa `github_check_ci` concluída com `success` para a mesma branch. Enquanto o CI estiver `pending`, a missão permanece em auditoria e o worker volta a consultar o estado atual da branch após 15 segundos, sem reutilizar o resultado antigo da etapa; estados diferentes de `success` após o término retêm a missão para revisão.

Essa abordagem reutiliza o executor de CI já configurado e evita provisionar um Render Sandbox ou expor credenciais do serviço ao código testado. Ainda não existe executor local/isolado controlado diretamente pelo Autopilot, nem download/análise dos logs completos de falha; a ferramenta nova identifica o job e a etapa com falha, mas ainda não extrai o traceback/saída detalhada.

## Integração GitHub

- O repositório permitido é fixado em `simithalex10-png/Alex-core`; uma configuração diferente é recusada.
- A API pública do GitHub é consultada sem token, com timeout e resposta limitada.
- Caminhos absolutos, traversal (`..`), `.git`, `.ssh`, arquivos `.env`, nomes com `secret`, `credential`, `token`, chaves privadas e certificados são bloqueados ou omitidos.
- Arquivos devem ser UTF-8, ter no máximo 200 KB e a saída é truncada em 16 mil caracteres.
- Escrita exige `ALEX_AUTOPILOT_GITHUB_TOKEN`, armazenado como segredo do serviço. Nunca inserir o token em prompts, tarefas ou logs.
- A credencial deve ser fine-grained e limitada ao repositório `simithalex10-png/Alex-core`, com `Contents: Read and write`; não conceder Actions, Administration, Secrets ou Deployments.
- A criação de branch aceita somente nomes `autopilot/<identificador>` e parte exclusivamente de `main`.
- Escrita é limitada aos módulos de agente autorizados, `tests/test_*.py` e `docs/*.md`; arquivos de produção, workflows, dependências e configurações de deploy são bloqueados.
- A leitura retorna o SHA do blob (`file_sha`), que deve ser enviado como `expected_sha` na atualização (controle otimista). Não há exclusão de arquivos, merge de PR ou deploy. A abertura de PR é idempotente e sempre começa como rascunho para revisão humana.
- Sem a variável de token, as ferramentas de escrita falham de forma fechada; a leitura pública continua disponível.
- O acesso público pode sofrer rate limit do GitHub; falhas são registradas como indisponibilidade, não como ausência de arquivos.

## Persistência e recuperação

- Missões, etapas, aprovações, revisões, mensagens e atividade são armazenadas no PostgreSQL.
- O worker consulta a fila em intervalos configuráveis por `AGENT_WORKER_POLL_SECONDS`.
- A concorrência é limitada por `AGENT_MAX_CONCURRENCY` e atualmente tem teto de duas tarefas.
- Etapas antigas em execução podem ser recuperadas após reinicialização.
- Heartbeats de worker são persistidos no PostgreSQL a cada 15 segundos, com estado `running`, `paused` ou `stopped`.
- O endpoint administrativo `/api/agents/worker` consulta esses heartbeats, reconhece workers em processos separados e marca registros sem atualização por 45 segundos como inativos.
- Heartbeat é sinal de vida do loop, não prova de que uma subtarefa específica está progredindo; a fila e as etapas continuam sendo a fonte de verdade do trabalho.
- Auditorias e vereditos persistidos podem ser retomados sem repetir chamadas ao modelo.
- O replanejamento é limitado a três ciclos.

## Limitações de hospedagem

O `render.yaml` atual declara apenas um serviço web. O worker é iniciado como thread dentro desse serviço, não como serviço independente.

Consequências:

- Se o serviço web reiniciar, o worker reinicia junto.
- Se o serviço gratuito entrar em suspensão, não há garantia de execução contínua.
- O worker compete por CPU e memória com o servidor HTTP.
- Um processo separado de background worker no Render exige um serviço adicional e pode exigir plano pago.
- Não há garantia de execução enquanto o provedor estiver indisponível ou o banco de dados estiver inacessível.

Para operação dedicada, o comando de start de um serviço de background worker pode ser `python agent_worker.py`, usando o mesmo repositório, região e `DATABASE_URL`. Não provisionar esse serviço automaticamente sem avaliar o plano, custos e aprovação do proprietário.

## Barreiras de segurança

- Novas missões exigem aprovação administrativa.
- Missões críticas exigem confirmação adicional.
- O modelo só pode escolher ferramentas registradas e validadas.
- Argumentos são validados por schema e orçamento de caracteres.
- Chats privados administrativos não são namespaces de memória acessíveis às ferramentas multiagentes.
- Nenhuma ferramenta executa shell arbitrário, altera a branch `main`, modifica arquivos de produção, faz merge ou publica deploy.
- Uma missão aprovada pode criar uma branch isolada e commits limitados nela; o PR continua sujeito a revisão humana.

## Próximas etapas para um agente de engenharia real

1. Evoluir a integração GitHub baseada em token do servidor para GitHub App/OAuth com permissões mínimas, se necessário.
2. Ampliar ferramentas read-only para issues, PRs e detalhes de jobs/logs; leitura de arquivos, branches e checks básicos já existe.
3. Implementado parcialmente: criação de branches isoladas `autopilot/*` e atualização de arquivos com allowlist de caminhos e SHA esperado; ainda faltam limite agregado de diff, testes isolados e abertura automatizada de PR.
4. Implementado parcialmente: o GitHub Actions executa os testes em runner efêmero sem credenciais de produção; ainda falta um executor isolado gerenciado diretamente pelo Autopilot.
5. Implementado: consulta de checks por SHA ou branch autopilot/*, usando a tentativa mais recente de cada workflow, e leitura dos jobs/etapas para localizar falhas. Falta baixar e resumir logs detalhados dos jobs.
6. Exigir aprovação humana para merge, publicação, alteração de segredos e operações destrutivas.
7. Adicionar limites de orçamento, tempo, tentativas, tamanho de patch e número de tarefas.
8. Separar worker do serviço web quando houver capacidade e orçamento para hospedagem dedicada.

## Critério de comunicação

Nunca declarar que uma tarefa foi concluída sem evidência registrada. Distinguir sempre:

- implementado no código;
- validado por teste automatizado;
- testado com integração real;
- bloqueado por credencial ou permissão;
- publicado em produção.

A existência de um worker ou de uma tarefa persistida não significa execução contínua garantida. A disponibilidade depende do processo ativo, da hospedagem, do banco e dos provedores externos.
