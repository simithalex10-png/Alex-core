# ALEX CORE

Workspace pessoal de inteligência artificial com dashboard modular, chat profissional, projetos, memória, arquivos, ferramentas, agentes, agenda e administração.

## Backup e recuperação\n\nNa Administração, o botão **Baixar backup verificado** gera um arquivo custom do PostgreSQL, valida a leitura com `pg_restore --list` e inclui manifesto e checksum SHA-256. O ZIP deve ser guardado fora do Render. A restauração deve ocorrer em um banco novo ou vazio; nunca execute o comando de restauração sobre um banco com dados que deseja preservar.\n\n## Workspace principal\n\nA interface principal segue o dashboard navy/laranja da referência, com menu lateral no desktop e navegação inferior compacta no celular. A barra superior oferece pesquisa global autenticada, notificações de serviços e acesso ao perfil. O dashboard usa indicadores reais e não preenche números demonstrativos. Os módulos incluem Início, Chat, Projetos, Memória, Arquivos, Ferramentas, Agentes/Autopilot, Agenda, Configurações e Administração. Indicadores operacionais só são preenchidos quando há dados reais disponíveis; estados indisponíveis não são substituídos por números fictícios.\n\n## O que existe neste projeto

- Interface responsiva para celular e computador.
- Chat com seleção automática ou manual de provedor. O prompt profissional exige português brasileiro, citações `[fonte:ID]` e distinção entre procedimento oficial, informação de documento, hipótese e alegação não confirmada. Sem fonte recuperada, o assistente deve recusar inventar procedimento. Detalhes em [docs/CHAT_QUALITY.md](docs/CHAT_QUALITY.md).
- ALEX VISION: estúdio de geração de imagens com Gemini e fallback opcional para OpenAI, protegido pela sessão administrativa.
- Provedores compatíveis com API de chat: Gemini, OpenAI, Anthropic, Groq, DeepSeek, OpenRouter, Mistral e Together AI.
- Modo local com Ollama quando o servidor é executado no computador que possui o modelo.
- Personalidade e notas configuráveis, com sincronização administrativa opcional.
- Histórico local e conversas persistentes no PostgreSQL, com namespace profissional padrão e compatibilidade de leitura com o histórico legado.
- Recursos legados da Frieren (personagem, imagens, APIs, TTS e ferramentas 3D) permanecem preservados no repositório e no banco, mas não aparecem na navegação principal do workspace profissional. O runtime 3D não é carregado na tela inicial para evitar downloads e processamento desnecessários. Consulte [FRIEREN_3D_INTEGRATION.md](docs/FRIEREN_3D_INTEGRATION.md) e [FRIEREN_VOICE_RESEARCH.md](docs/FRIEREN_VOICE_RESEARCH.md) antes de reativar esses recursos.
- Aplicativo web instalável (PWA) e cache da interface para reabrir a tela sem conexão.

## Implantar para usar no iPhone

O GitHub Pages serve arquivos estáticos e não executa o servidor Python. Para conversar com IA online pelo Safari, publique o serviço em um host de aplicações Python, como Render.

1. Abra o [Blueprint do Render](https://dashboard.render.com/blueprint/new?repo=https%3A%2F%2Fgithub.com%2Fsimithalex10-png%2FAlex-core).
2. Autorize o acesso ao repositório `simithalex10-png/Alex-core` e selecione a branch `main`.
3. O Render lê o arquivo `render.yaml` e cria o serviço.
4. Em Environment, configure `DATABASE_URL` com a URL interna do PostgreSQL e `GEMINI_API_KEY` com sua chave privada do [Google AI Studio](https://aistudio.google.com/app/apikey). O servidor também reconhece temporariamente a variável antiga `Key.grmini` para compatibilidade.
5. Gere as credenciais administrativas localmente. Com as dependências instaladas, execute os comandos abaixo e configure os valores retornados em `ALEX_ACCESS_PASSWORD_HASH` e `ALEX_SESSION_SIGNING_KEY` nas variáveis privadas do Render. A variável legada `ALEX_ACCESS_PASSWORD` não é mais aceita pelo backend.

```bash
python -c "from getpass import getpass; from argon2 import PasswordHasher; print(PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2).hash(getpass('Senha administrativa: ')))"
python -c "import secrets; print(secrets.token_hex(32))"
```

6. Salve e faça o deploy. Abra a URL HTTPS que o Render fornecer.
7. No ALEX CORE, digite a mesma senha privada no campo de acesso e escolha Automático ou Google Gemini.

**Não envie chaves de API ou senhas no chat, no código HTML ou em commits do GitHub.** Elas devem ficar apenas nas variáveis privadas do servidor.

## Variáveis de ambiente

A síntese principal usa `gemini-3.8-flash-tts` por `generateContent` no Vertex AI e exige OAuth, `GOOGLE_CLOUD_PROJECT`, Vertex AI API habilitada, billing e uma credencial Google Cloud com papel Vertex AI User (`roles/aiplatform.user`). O adaptador aceita `GOOGLE_SERVICE_ACCOUNT_JSON` ou Application Default Credentials. Se Vertex AI não estiver configurado ou estiver indisponível, o servidor tenta o fallback `gemini-2.5-flash-preview-tts` pela Gemini Developer API com `GEMINI_API_KEY` ou a variável legada `Key.grmini`; o acesso ao modelo e a cota dependem da conta. Se os dois provedores falharem, a interface usa a voz pt-BR disponível no navegador. O Gemini 3.8 TTS **não usa Interactions API**. A criação opcional de uma voz original com Gemini Voice Design é uma operação separada e potencialmente cobrada: confira os preços e execute explicitamente `python create_frieren_voice.py --confirm-billed-operation`; ela também exige credenciais Google Cloud/Vertex AI e nunca ocorre automaticamente.

| Variável | Uso |
|---|---|
| `ALEX_ACCESS_PASSWORD_HASH` | Hash Argon2id da senha administrativa; obrigatório |
| `ALEX_SESSION_SIGNING_KEY` | Segredo aleatório independente, com pelo menos 32 caracteres; obrigatório |
| `ALEX_ACCESS_PASSWORD` | Variável legada ignorada; remova somente após confirmar o novo deploy e validar o login Argon2id |
| `GEMINI_API_KEY` | Chave Gemini para chat, imagens e fallback TTS 2.5 |
| `GEMINI_IMAGE_MODEL` | Modelo Gemini de geração de imagens; padrão `gemini-2.5-flash-image` |
| `GEMINI_TTS_MODEL` | Modelo Vertex TTS principal; padrão `gemini-3.8-flash-tts` |
| `GEMINI_TTS_FALLBACK_MODEL` | Modelo Gemini Developer API alternativo; padrão `gemini-2.5-flash-preview-tts` |
| `FRIEREN_TTS_VOICE_ID` | ID opcional de voz personalizada Vertex TTS (`voice_...` ou `voicekey_...`); no fallback 2.5 usa Achernar |
| `GOOGLE_CLOUD_PROJECT` | Projeto Google Cloud para Gemini 3.8 TTS/Vertex AI, Voice Design e Veo |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | JSON privado da service account para Gemini 3.8 TTS/Voice Design; ADC também é aceito |
| `FRIEREN_TTS_LOCATION` | Região do Vertex TTS/Voice Design: `global` (padrão), `us` ou `eu` |
| `OPENAI_IMAGE_MODEL` | Modelo OpenAI de geração de imagens; padrão `gpt-image-1` |
| `OPENAI_API_KEY` | Chave OpenAI |
| `ANTHROPIC_API_KEY` | Chave Anthropic |
| `GROQ_API_KEY` | Chave Groq |
| `DEEPSEEK_API_KEY` | Chave DeepSeek |
| `OPENROUTER_API_KEY` | Chave OpenRouter |
| `MISTRAL_API_KEY` | Chave Mistral |
| `TOGETHER_API_KEY` | Chave Together AI |
| `DATABASE_URL` | URL interna do PostgreSQL para memória, personagens e conversas persistentes |
| `ALEX_AUTOPILOT_GITHUB_TOKEN` | Token fine-grained privado e limitado ao repositório, para branches isoladas, commits permitidos e PRs em rascunho |
| `OLLAMA_URL` | URL do Ollama, padrão `http://127.0.0.1:11434` |
| `OLLAMA_MODEL` | Modelo local preferido |

Os nomes de modelo podem ser definidos por variáveis como `GEMINI_MODEL` ou `OPENAI_MODEL`. O modo Automático tenta, em sequência, os provedores que possuem chave configurada, priorizando Gemini e depois OpenAI. A presença de uma chave significa apenas que ela foi detectada, não que esteja válida ou com cota; use o botão Testar na área administrativa para validar a conexão. Se todos falharem, o servidor tenta Ollama quando disponível.

## Agentes e execução em segundo plano

A Central de Agentes usa uma fila persistente no PostgreSQL. Depois da aprovação administrativa, o worker consome uma etapa por vez, executa somente ferramentas registradas, grava resultados e atividade e solicita ao Gemini uma revisão textual baseada nas evidências. Falhas transitórias recebem até três tentativas com espera progressiva. Claims abandonados são recuperados após cinco minutos.

No deploy atual, o worker é iniciado como thread do processo web para reutilizar a conexão privada existente com PostgreSQL e evitar criar uma infraestrutura paga sem aprovação. O worker continua enquanto a instância Render está ativa; serviços gratuitos podem hibernar por inatividade, portanto isso **não equivale a disponibilidade contínua 24/7**. Para execução ininterrupta, crie um Background Worker Render separado em plano pago, com `DATABASE_URL` e a variável secreta Gemini configuradas no ambiente do worker.

A arquitetura inicial registra Frieren, Pesquisador, Desenvolvedor, Analista e Auditor. As etapas são encaminhadas por especialidade e as revisões são registradas no histórico. Ainda não há agentes independentes com sessões/modelos separados, delegação recursiva, contabilização real de tokens ou orçamento financeiro automático. As tarefas permanecem vinculadas ao proprietário administrativo único `owner`.

O modelo só pode propor ferramentas da allowlist. A aprovação administrativa é obrigatória antes de iniciar uma missão; deploys, credenciais e alterações de produção não fazem parte das ferramentas executáveis. Saídas de ferramentas são tratadas como dados não confiáveis nas revisões do modelo.

### GitHub Autopilot

O Desenvolvedor pode ler arquivos permitidos do repositório ALEX CORE, criar branches `autopilot/*`, atualizar somente módulos de agentes/testes/documentação com SHA esperado e abrir PRs em rascunho. O worker exige CI aprovado na mesma branch antes de declarar a missão concluída. Não há merge, deploy, shell arbitrário ou escrita na `main`. Para habilitar escrita, configure `ALEX_AUTOPILOT_GITHUB_TOKEN` diretamente no Render com permissões fine-grained `Contents: Read and write`, `Pull requests: Read and write` e `Actions: Read-only` somente neste repositório. A leitura pública e consulta de CI não precisam do token. Consulte [AUTOPILOT_GITHUB.md](docs/AUTOPILOT_GITHUB.md) para limites, allowlist e configuração segura.


## Conector Meta Muse (MCP)

O endpoint `POST /mcp` implementa uma ponte MCP Streamable HTTP para o Muse, negociando a versão `2025-03-26`. O endpoint exige `Content-Type: application/json`, os dois formatos no cabeçalho `Accept` e rejeita versões de transporte incompatíveis. Requisições com cabeçalho `Origin` só são aceitas quando a origem está na lista `ALEX_MUSE_ALLOWED_ORIGINS`; requisições servidor-a-servidor sem `Origin` continuam permitidas. O conector é desativado até que `ALEX_MUSE_MCP_TOKEN` seja configurado no ambiente privado do servidor. Use um segredo aleatório longo e exclusivo; nunca o coloque no GitHub, no corpo de uma conversa ou em arquivos do site.

Ferramentas disponibilizadas:
- `alex_status`: estado básico do serviço e do worker.
- `list_tasks`, `get_task`: leitura somente de metadados operacionais das tarefas (status, progresso e nomes das etapas). Descrições, argumentos de ferramentas, resultados, erros, logs e mensagens internas entre agentes não são exportados.
- `submit_task`: registra uma missão no estado `pending_approval`. A missão não começa até aprovação administrativa no ALEX CORE.

O conector não permite aprovar/rejeitar tarefas, executar ferramentas diretamente, acessar chats privados, alterar código, controlar GPU, administrar credenciais ou publicar deploys. A autenticação usa `Authorization: Bearer` e comparação constante do token. O endpoint não usa a sessão/senha administrativa do site.

### Ativação após o deploy

1. No Render, abra o serviço ALEX CORE e adicione `ALEX_MUSE_MCP_TOKEN` como variável secreta. Gere um valor aleatório forte (pelo menos 32 bytes); não reutilize nenhuma senha. Se o cliente Muse enviar um cabeçalho `Origin`, adicione somente a origem exata observada e validada em `ALEX_MUSE_ALLOWED_ORIGINS` (origens separadas por vírgula; nunca use `*`).
2. Depois que a alteração estiver publicada, no Muse abra Settings > Connectors e peça para criar um Custom Connector para `https://alex-core-ve51.onrender.com/mcp`.
3. Escolha transporte MCP Streamable HTTP, se solicitado, e autenticação por Bearer token/API key. Insira o token somente no fluxo seguro de credenciais do Muse, nunca na mensagem comum.
4. Comece usando `alex_status` e `list_tasks`. Teste `submit_task` apenas com uma missão pequena e confirme no ALEX CORE que ela fica pendente de aprovação.
5. Revogue o conector no Muse e rotacione o token no Render se houver qualquer suspeita de exposição.

A Meta informa que conectores personalizados não são revisados por ela. Revise cuidadosamente as permissões e mantenha este conector com acesso mínimo. A URL de produção só deve ser usada depois de o código estar publicado e o token configurado.

## ALEX VISION

A aba Vision gera imagens originais a partir de descrições e direções artísticas. A rota `/api/images/generate` exige a senha administrativa e mantém as chaves exclusivamente no servidor. O mecanismo tenta Gemini e, quando configurado, usa OpenAI como alternativa. O ALEX CORE não impõe uma cota diária própria nessa rota; a disponibilidade, os limites técnicos, a cobrança e as regras de conteúdo continuam dependendo das contas e dos provedores configurados. Para usar, configure `GEMINI_API_KEY` (ou a variável compatível já existente `gemini.ia`) e publique o serviço.

## Creative Core: identidade visual persistente

O módulo `character_core.py` mantém perfis visuais estruturados no PostgreSQL, separados da galeria de personagens legada. Cada perfil versionado registra nome, idade, estrutura facial, cor dos olhos, cabelo, acessórios, proporções, direção artística, paleta, figurino, restrições, características imutáveis/variáveis e metadados de referências. O módulo `creative_assets.py` armazena os arquivos privados de referência e de geração em tabelas PostgreSQL próprias.

Rotas administrativas:
- `GET /api/creative/characters`: lista perfis visuais.
- `GET /api/creative/characters?id=<id>`: consulta um perfil.
- `POST /api/creative/characters`: cria ou atualiza um perfil usando `{"id":"...","profile":{...}}`.
- `POST /api/images/generate`: aceita opcionalmente `character_id`; quando informado, injeta a identidade persistida no prompt de geração.

O perfil é salvo em `alex_visual_characters`, com versão e timestamps. As referências externas precisam usar HTTPS. O perfil e os arquivos binários ficam em tabelas distintas. A consistência é reforçada pelo prompt e por referências reais encaminhadas quando há consentimento, mas não há garantia de identidade pixel a pixel.

## Executar localmente e usar offline

É necessário um computador para executar o servidor e o Ollama:

1. Instale Python 3 e [Ollama](https://ollama.com/download).
2. Baixe um modelo, por exemplo `ollama pull qwen2.5:3b`.
3. Execute `python servidor.py` na pasta do projeto.
4. Abra `http://127.0.0.1:8765`.

Depois de baixar o modelo, o chat local pode funcionar sem internet. O desempenho depende do computador e do modelo. O iPhone, sozinho, não executa este servidor Python/Ollama de forma persistente. O cache PWA mantém a interface disponível, mas não transforma um provedor online em IA offline.

## Privacidade e limites

- As chaves ficam no ambiente do servidor, não no navegador.
- A autenticação administrativa exige `ALEX_ACCESS_PASSWORD_HASH` (Argon2id) e `ALEX_SESSION_SIGNING_KEY` (segredo independente com pelo menos 32 caracteres). A senha mestra é usada somente no bootstrap de login em `/api/status`; as demais rotas administrativas exigem sessão assinada, com expiração e nonce. A variável legada `ALEX_ACCESS_PASSWORD` não é aceita pelo backend atual e só deve ser removida do Render depois que a nova versão estiver publicada e o login seguro for validado. O chat (`/api/chat`), a pesquisa (`/api/search`) e a síntese de voz da Frieren continuam públicos, com rate limit; dados privados só são anexados ao chat quando uma sessão administrativa válida é enviada.
- Sem `DATABASE_URL`, memória, personagens e conversas permanecem apenas no navegador. Com PostgreSQL configurado, os endpoints protegidos persistem os dados do administrador. O modelo atual é de proprietário único; contas multiusuário ainda exigem autenticação individual.
- A instância alex-core-memory (PostgreSQL 18, plano Free) tem expiração informada para 18/01/2027 18:02:22 UTC. Os scripts de backup/restauração estão em scripts/, mas ainda não houve dump nem restauração independente validada. A avaliação de dependência e as opções antes dessa data estão em [docs/POSTGRES_DEPENDENCY_ASSESSMENT.md](docs/POSTGRES_DEPENDENCY_ASSESSMENT.md).
- No modo online, o conteúdo enviado é processado pelo provedor selecionado e segue as políticas dele.
- No modo local, o processamento ocorre no Ollama acessível pela URL definida em `OLLAMA_URL`. No Render, `127.0.0.1` aponta para o próprio contêiner, não para o seu iPhone ou computador pessoal; por padrão, o fallback local não estará disponível na hospedagem.
- O serviço gratuito de hospedagem pode dormir, ter limites ou exigir configuração adicional. Provedores de IA também possuem cotas e políticas. Não existe acesso ilimitado garantido.
- A Frieren possui fallback 2D e runtime 3D com importação VRM/GLB/GLTF; ainda não há um asset humanoide final no repositório. A voz neural padrão usa Gemini API com a chave já configurada; Voice Design personalizado é opcional e pode exigir credenciais Google Cloud separadas.

## Biblioteca de arquivos e base de conhecimento

O upload autenticado em `POST /api/files` continua gravando o arquivo original. Depois do armazenamento, o servidor tenta extrair texto real de TXT, Markdown, JSON, CSV, PDF, DOCX, XLSX, PPTX e ZIP com esses formatos internos. Imagens PNG/JPEG/WebP só entram na busca quando o Tesseract OCR está instalado no servidor; sem OCR o arquivo permanece salvo e a extração fica marcada como indisponível. Formatos Office legados `.doc`, `.xls` e `.ppt` são armazenados, mas não geram texto inventado. A pesquisa da biblioteca (`GET /api/files?q=`) passa a considerar o texto extraído, além do nome e da pasta. `GET /api/omnibrain/knowledge?q=` ranqueia documentos indexados e o texto extraído dos arquivos.

A página **Base de conhecimento** usa `GET/POST/DELETE /api/knowledge`. Aceita PDF, DOCX, XLSX, CSV, PPTX e imagens PNG/JPEG/WebP, extrai o texto real, guarda versões e detecta conflitos somente quando os textos extraídos divergem. Sem documentos gravados, a biblioteca permanece vazia. Documentos sem setor ficam visíveis a sessões autenticadas; documentos com setor só aparecem para membros reais desse setor e para a Administração.

## Arquivos

- `index.html`: interface e lógica do navegador.
- `servidor.py`: API HTTP, autenticação Argon2id, sessões assinadas e roteamento dos modelos.
- `knowledge_core.py`: extração real de texto, normalização, ranqueamento lexical e detecção de conflito.
- `knowledge_library.py`: biblioteca da base de conhecimento, versões e acesso por setor.
- `alex-avatar.svg`: avatar vetorial.
- `app.webmanifest` e `sw.js`: instalação PWA e cache da interface.
- `render.yaml`: definição do serviço Render.
- `.github/workflows/validate.yml`: validação automática de sintaxe.


## Missão 26: Visual Identity Engine e Creative Studio

O módulo `character_core.py` agora separa características imutáveis, características variáveis e figurinos, além de manter snapshots versionados de cada identidade. A tabela `alex_visual_character_versions` preserva o perfil anterior a cada atualização.

O módulo `creative_assets.py` implementa armazenamento privado de imagens no PostgreSQL:
- Upload autenticado de PNG, JPEG e WebP, com verificação de assinatura binária e MIME, limite de 8 MB por arquivo e máximo de 20 referências ativas por personagem.
- Tipos: imagem principal, rosto, corpo inteiro, figurino e estilo artístico.
- Referências só são encaminhadas aos provedores quando o proprietário marca explicitamente a autorização de processamento externo.
- Download protegido por sessão administrativa; exclusão física do registro e dos bytes associados, além de metadados de integridade SHA-256.
- Histórico de geração com provedor, modelo, prompt, parâmetros e estado pendente/aprovado/rejeitado.

A rota `POST /api/images/generate` aceita até quatro variações por solicitação. O adaptador Gemini encaminha imagens de referência como partes multimodais; OpenAI usa a API de edição quando referências estão disponíveis e geração quando não estão. A seleção de provedores declara explicitamente suporte a texto-para-imagem, imagem-para-imagem e edição. Inpainting, outpainting e vídeo permanecem desabilitados porque não estão implementados por esses adaptadores.

Rotas privadas adicionais:
- `POST /api/creative/assets`, `GET /api/creative/assets`, `DELETE /api/creative/assets?id=...`.
- `GET /api/creative/generations` e `POST /api/creative/generations/review`.
- `GET /api/creative/characters/versions?id=...`.
- `GET /api/creative/video-projects` e `POST /api/creative/video-projects`.

O Creative Studio inclui upload, consentimento explícito para envio ao provedor, tipos de referência, prompt estruturado, pose, expressão, iluminação, enquadramento, proporção, variações, avaliações e projetos de continuidade cinematográfica. Projetos cinematográficos guardam roteiro, cenas, movimento, câmera, duração, iluminação, proporção e espaço para quadros-chave. Não há geração de vídeo ativa; a interface informa isso e não chama uma sequência de imagens de vídeo.

**Armazenamento e retenção:** os bytes ficam em PostgreSQL, não no disco local do Render. Isso é persistente entre deploys, mas a instância atual do banco gratuito tem expiração prevista; para retenção de longo prazo, migre o banco para plano durável ou configure um bucket privado S3 compatível. Nenhuma credencial S3 é exigida pela implementação atual. O serviço não gera URLs públicas para referências.


## Missão 27 — memória visual e pipeline cinematográfico

### Memória visual por personagem
- Tabela `alex_visual_memory` com vínculo obrigatório a `character_id`, asset, metadados, tags, status de aprovação, SHA-256 e assinatura perceptual.
- A busca textual é **lexical por sobreposição de termos**, não usa embeddings semânticos.
- A comparação de imagens usa **pHash DCT de 64 bits + distância de Hamming**. É uma heurística de semelhança visual/duplicidade, não reconhecimento facial nem uma porcentagem de identidade.
- Referências são recuperadas por personagem e ordenadas por relevância lexical; somente referências com consentimento explícito (`provider_allowed`) são enviadas ao provedor de imagens.
- A indexação é derivada dos metadados fornecidos no upload e do hash perceptual; não há visão computacional que descreva automaticamente o conteúdo da imagem.

### Cinematic Studio e agentes
- `cinematic_core.py` normaliza projetos, cenas, keyframes e propaga estado visual de uma cena para a seguinte, bloqueando alterações em atributos imutáveis.
- `creative_agents.py` implementa oito especialistas determinísticos com contratos e saídas rastreáveis: Creative Director, Character Designer, Script Writer, Scene Planner, Visual Consistency, Image Generation, Video Generation e Quality Evaluator.
- O pipeline cria e persiste um plano revisável. Não gera automaticamente todas as imagens nem executa tarefas destrutivas sem aprovação humana.

### Vídeo
- `video_engine.py` implementa o adaptador assíncrono oficial **Google Vertex AI Veo 3.1** por `predictLongRunning` e `fetchPredictOperation`.
- Suporta texto-para-vídeo e imagem inicial-para-vídeo, clipes de 4/6/8 segundos, 16:9 ou 9:16, com saída MP4 em bucket privado GCS.
- Não implementa vídeo-para-vídeo, extensão, múltiplas imagens de referência, nem download/entrega do MP4 dentro da interface. O URI GCS é privado.
- Limite diário padrão: duas tarefas de vídeo por conta, configurável por `ALEX_VIDEO_DAILY_JOB_LIMIT`. Não há estimativa de preço automática; confira os preços e cotas do Google Cloud antes de ativar.
- Sora não é integrado: sua API foi encerrada em 24 de setembro de 2026.

### Configuração Veo no Render
Defina como variáveis privadas:
- `GOOGLE_CLOUD_PROJECT`
- `GOOGLE_CLOUD_LOCATION=us-central1`
- `GOOGLE_SERVICE_ACCOUNT_JSON` (JSON de service account com permissão de Vertex AI e escrita no bucket)
- `ALEX_VIDEO_GCS_OUTPUT_URI=gs://seu-bucket/pasta`
- Opcional: `VEO_MODEL_ID=veo-3.1-fast-generate-001`
- Opcional: `ALEX_VIDEO_DAILY_JOB_LIMIT=2`

### Dependências
- `Pillow`: decodificação e hash perceptual de imagens.
- `google-auth`: autenticação OAuth2 de service account para Vertex AI.
- As referências binárias continuam armazenadas no PostgreSQL, não no disco efêmero do Render. Planejar migração para object storage externo se o volume crescer.


### Armazenamento de objetos (opcional, recomendado para bibliotecas maiores)
- O backend padrão é PostgreSQL persistente; o disco efêmero do Render não é usado.
- O fallback PostgreSQL tem limite de segurança de **128 MB** para bytes de assets.
- Para S3 compatível, configure `ALEX_ASSET_STORAGE_BACKEND=s3`, `ALEX_S3_BUCKET`, `ALEX_S3_ACCESS_KEY_ID`, `ALEX_S3_SECRET_ACCESS_KEY`, `ALEX_S3_REGION` e, para R2/MinIO, `ALEX_S3_ENDPOINT_URL`.
- Objetos são gravados sem ACL pública e só são recuperados pelo backend autenticado. A aplicação não cria URLs públicas nem presigned URLs.
- Não há migração automática de blobs antigos do PostgreSQL para S3; configure e planeje a migração antes de trocar o backend.


### Planejamento com Gemini
- O pipeline local continua disponível sem enviar dados a terceiros.
- Há uma opção explícita no Creative Studio para enviar o roteiro e os atributos textuais de identidade ao Gemini e receber um plano JSON de cenas.
- A opção vem desmarcada por padrão e não envia imagens de referência. A saída é validada contra o schema de cenas e os traços imutáveis antes de ser salva.
- Os oito especialistas continuam sendo componentes locais determinísticos com responsabilidades separadas; não são oito LLMs independentes.

## Validação de produção e limites operacionais

- O endpoint `/api/status` aplica limitação por IP antes de validar a senha mestra, protegendo o bootstrap da sessão administrativa contra tentativas repetidas.
- O modelo de texto padrão do Gemini no Render é `gemini-3.5-flash-lite`; confirme a disponibilidade e a cota da chave privada no provedor antes de usar recursos que chamem o modelo.
- O worker multiagente executa tarefas aprovadas por meio de uma fila PostgreSQL, com ferramentas allowlist, revisões e auditoria. Os testes automatizados simulam os provedores externos; eles não substituem um teste operacional com uma chave Gemini válida.
- No plano gratuito do Render, o worker roda dentro do processo web e pode parar quando a instância hiberna ou reinicia. Não há garantia de processamento 24/7.
- A validação do deploy cobre testes automatizados e compilação. A conclusão de uma missão real deve ser confirmada separadamente no histórico de tarefas e nas atividades dos agentes.
