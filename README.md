# ALEX CORE

Assistente pessoal com interface web, seleção de provedores de IA e opção de execução local via Ollama.

## Acesso pelo iPhone (Render)

O GitHub Pages publica apenas arquivos estáticos. Para conversar pelo Safari, o servidor Python precisa estar hospedado em um serviço como o Render.

Este repositório já inclui `render.yaml` para criar um Web Service:
- Runtime: Python
- Build: `python -m py_compile servidor.py`
- Start: `python servidor.py`
- Health check: `/api/status`

### Implantação

1. Entre no Render com sua conta GitHub.
2. Crie um Blueprint e selecione este repositório e a branch `main`.
3. O Render deve detectar o arquivo `render.yaml`.
4. Antes ou depois do primeiro deploy, configure as variáveis privadas:
   - `GEMINI_API_KEY`: chave criada no Google AI Studio.
   - `ALEX_ACCESS_PASSWORD`: senha exclusiva criada por você.
   - `GEMINI_MODEL`: já definida como `gemini-2.5-flash` no Blueprint.
5. Faça o deploy e abra a URL HTTPS fornecida pelo Render no Safari.
6. Digite no campo de senha do ALEX CORE a mesma senha definida em `ALEX_ACCESS_PASSWORD`.

**Nunca envie sua chave de API ou senha pelo chat, nem as coloque no GitHub ou no HTML.** Insira-as somente nos campos privados de Environment do Render.

## Provedores de IA

O servidor aceita:
- Google Gemini: `GEMINI_API_KEY`
- OpenAI: `OPENAI_API_KEY`
- OpenRouter: `OPENROUTER_API_KEY`
- Groq: `GROQ_API_KEY`
- DeepSeek: `DEEPSEEK_API_KEY`
- Mistral: `MISTRAL_API_KEY`
- Together AI: `TOGETHER_API_KEY`

Cada provedor pode receber uma variável opcional de modelo, como `GEMINI_MODEL`. O modo Automático escolhe o primeiro provedor configurado, priorizando OpenAI quando disponível. Com apenas Gemini configurado, ele será usado automaticamente.

O uso de provedores online exige internet, está sujeito a cotas, políticas e limites do provedor e pode envolver cobrança conforme a conta e o plano. Não existe uso ilimitado garantido.

## Modo local e offline

Para executar a IA no próprio computador:
1. Instale Python 3 e Ollama.
2. Abra o Ollama e baixe um modelo, por exemplo: `ollama pull qwen2.5:3b`.
3. Inicie o servidor com `python servidor.py`.
4. Abra `http://127.0.0.1:8765`.

Depois de baixar o modelo, a conversa local pode funcionar sem internet. O desempenho depende do hardware disponível. O iPhone, sozinho, não executa este servidor Python/Ollama como um serviço local persistente.

## Privacidade e armazenamento

- As chaves dos provedores ficam nas variáveis de ambiente do servidor, nunca no navegador.
- No modo online, o texto enviado é processado pelo provedor selecionado, de acordo com os termos e a política dele.
- No modo local, as mensagens são processadas pelo Ollama no computador.
- O histórico e as notas atuais são armazenados no `localStorage` do navegador e não sincronizam automaticamente entre aparelhos.
- A senha opcional `ALEX_ACCESS_PASSWORD` protege a rota de conversa. Use uma senha longa e exclusiva.
- Não coloque informações confidenciais de terceiros ou da empresa sem autorização.

## Arquivos principais

- `index.html`: interface web.
- `servidor.py`: servidor HTTP, chat e integrações.
- `render.yaml`: configuração do serviço Render.
- `iniciar.bat` e `iniciar.sh`: iniciadores locais, se presentes no repositório.

## Limitações atuais

O ALEX CORE é um projeto em desenvolvimento. A interface da Frieren usa animações 2D e a síntese de voz disponível no navegador; ainda não é um avatar 3D realista. O sistema não tem acesso automático a todos os aplicativos, arquivos ou modelos de IA existentes. Cada integração precisa ser configurada e autorizada.
