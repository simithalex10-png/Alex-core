# ALEX CORE

Assistente pessoal com interface web, personalidade configurável, histórico local, companheira virtual e integração com modelos de IA online ou locais.

## O que existe neste projeto

- Interface responsiva para celular e computador.
- Chat com seleção automática ou manual de provedor.
- Provedores compatíveis com API de chat: Gemini, OpenAI, Anthropic, Groq, DeepSeek, OpenRouter, Mistral e Together AI.
- Modo local com Ollama quando o servidor é executado no computador que possui o modelo.
- Personalidade e notas configuráveis, armazenadas no navegador.
- Histórico de conversa local.
- Frieren como companheira visual 2D, com animação e síntese de voz nativa do navegador.
- Aplicativo web instalável (PWA) e cache da interface para reabrir a tela sem conexão.

## Implantar para usar no iPhone

O GitHub Pages serve arquivos estáticos e não executa o servidor Python. Para conversar com IA online pelo Safari, publique o serviço em um host de aplicações Python, como Render.

1. Abra o [Blueprint do Render](https://dashboard.render.com/blueprint/new?repo=https%3A%2F%2Fgithub.com%2Fsimithalex10-png%2FAlex-core).
2. Autorize o acesso ao repositório `simithalex10-png/Alex-core` e selecione a branch `main`.
3. O Render lê o arquivo `render.yaml` e cria o serviço.
4. Em Environment, configure `GEMINI_API_KEY` com sua chave privada do [Google AI Studio](https://aistudio.google.com/app/apikey). O servidor também reconhece temporariamente a variável antiga `Key.grmini` para compatibilidade.
5. Configure `ALEX_ACCESS_PASSWORD` com uma senha longa e exclusiva. Não reutilize sua senha de outros serviços.
6. Salve e faça o deploy. Abra a URL HTTPS que o Render fornecer.
7. No ALEX CORE, digite a mesma senha privada no campo de acesso e escolha Automático ou Google Gemini.

**Não envie chaves de API ou senhas no chat, no código HTML ou em commits do GitHub.** Elas devem ficar apenas nas variáveis privadas do servidor.

## Variáveis de ambiente

| Variável | Uso |
|---|---|
| `GEMINI_API_KEY` | Chave do Google Gemini |
| `OPENAI_API_KEY` | Chave OpenAI |
| `ANTHROPIC_API_KEY` | Chave Anthropic |\n| `GROQ_API_KEY` | Chave Groq |
| `DEEPSEEK_API_KEY` | Chave DeepSeek |
| `OPENROUTER_API_KEY` | Chave OpenRouter |
| `MISTRAL_API_KEY` | Chave Mistral |
| `TOGETHER_API_KEY` | Chave Together AI |
| `ALEX_ACCESS_PASSWORD` | Senha obrigatória para rotas administrativas (`/api/status` e `/api/provider-test`) |
| `OLLAMA_URL` | URL do Ollama, padrão `http://127.0.0.1:11434` |
| `OLLAMA_MODEL` | Modelo local preferido |

Os nomes de modelo podem ser definidos por variáveis como `GEMINI_MODEL` ou `OPENAI_MODEL`. O modo Automático tenta, em sequência, os provedores que possuem chave configurada, priorizando Gemini e depois OpenAI. A presença de uma chave significa apenas que ela foi detectada, não que esteja válida ou com cota; use o botão Testar na área administrativa para validar a conexão. Se todos falharem, o servidor tenta Ollama quando disponível.

## Executar localmente e usar offline

É necessário um computador para executar o servidor e o Ollama:

1. Instale Python 3 e [Ollama](https://ollama.com/download).
2. Baixe um modelo, por exemplo `ollama pull qwen2.5:3b`.
3. Execute `python servidor.py` na pasta do projeto.
4. Abra `http://127.0.0.1:8765`.

Depois de baixar o modelo, o chat local pode funcionar sem internet. O desempenho depende do computador e do modelo. O iPhone, sozinho, não executa este servidor Python/Ollama de forma persistente. O cache PWA mantém a interface disponível, mas não transforma um provedor online em IA offline.

## Privacidade e limites

- As chaves ficam no ambiente do servidor, não no navegador.
- A senha protege `/api/status` e `/api/provider-test`. O chat (`/api/chat`) e a pesquisa (`/api/search`) são públicos; o chat possui um limite básico por IP. Não compartilhe o link publicamente se não quiser que terceiros consumam a cota do provedor.
- O histórico, as notas e a personalidade são armazenados no navegador e não sincronizam automaticamente entre aparelhos.
- No modo online, o conteúdo enviado é processado pelo provedor selecionado e segue as políticas dele.
- No modo local, o processamento ocorre no Ollama acessível pela URL definida em `OLLAMA_URL`. No Render, `127.0.0.1` aponta para o próprio contêiner, não para o seu iPhone ou computador pessoal; por padrão, o fallback local não estará disponível na hospedagem.
- O serviço gratuito de hospedagem pode dormir, ter limites ou exigir configuração adicional. Provedores de IA também possuem cotas e políticas. Não existe acesso ilimitado garantido.
- O avatar atual é 2D animado e usa a voz disponível no navegador. Não é um modelo 3D realista nem uma voz neural exclusiva.

## Arquivos

- `index.html`: interface e lógica do navegador.
- `servidor.py`: API HTTP, autenticação simples e roteamento dos modelos.
- `alex-avatar.svg`: avatar vetorial.
- `app.webmanifest` e `sw.js`: instalação PWA e cache da interface.
- `render.yaml`: definição do serviço Render.
- `.github/workflows/validate.yml`: validação automática de sintaxe.
