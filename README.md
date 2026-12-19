# ALEX CORE · Intelligence System

Projeto pessoal com interface própria e inteligência executada localmente. Não exige chave de API nem assinatura de IA.

## Preparação
1. Instale Python 3: https://www.python.org/downloads/
2. Instale Ollama: https://ollama.com/download
3. Abra o Ollama.
4. No terminal, execute: `ollama pull qwen2.5:3b`
5. Windows: dê dois cliques em `iniciar.bat`.
6. macOS/Linux: execute `sh iniciar.sh`.
7. Acesse http://127.0.0.1:8765.

O modelo 3B é apenas um ponto de partida. O desempenho e a memória necessária dependem do hardware; se não couber, escolha um modelo menor.

## Online e offline
- Após baixar o modelo uma vez, a conversa generativa funciona offline no próprio computador.
- Online, o chat pode buscar resultados públicos pela pesquisa DuckDuckGo e entregar os trechos ao modelo local. O processamento de IA continua local, sem API de IA externa.
- Offline, a pesquisa na internet fica indisponível, mas a conversa com o modelo baixado continua funcionando.
- O GitHub Pages hospeda apenas a interface estática. Para usar o cérebro local, inicie o aplicativo no computador. Um site remoto não pode iniciar programas locais sozinho.

## Privacidade
- O servidor escuta somente em 127.0.0.1 e não fica exposto à rede.
- Mensagens são enviadas ao Ollama local, não a uma API de IA externa.
- Os módulos existentes guardam dados no armazenamento do navegador; exporte/registre backups, pois limpar os dados do navegador pode apagá-los.
- Não armazene informações confidenciais de terceiros ou da empresa sem autorização.
- A IA não tem acesso automático aos arquivos ou aplicativos do computador. Ferramentas adicionais exigem implementação e permissões explícitas.

## Arquivos
- `index.html`: interface.
- `servidor.py`: servidor local e integração com Ollama.
- `iniciar.bat`: iniciador Windows.
- `iniciar.sh`: iniciador macOS/Linux.

Software gratuito, sem API paga. Hardware, energia e espaço em disco continuam necessários.

## Modo multi-IA

O servidor aceita modelos locais via Ollama e provedores online compatíveis com Chat Completions: OpenAI, Google Gemini, OpenRouter, Groq, DeepSeek, Mistral e Together AI. O seletor fica no chat. A opção Automático usa um provedor online configurado; caso nenhum esteja configurado, tenta o Ollama local.

**Segurança:** nunca coloque chaves de API em index.html, no GitHub ou no navegador. Configure-as como variáveis de ambiente privadas no servidor. Variáveis aceitas: `OPENAI_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `GROQ_API_KEY`, `DEEPSEEK_API_KEY`, `MISTRAL_API_KEY`, `TOGETHER_API_KEY`. Cada provedor também aceita uma variável opcional de modelo, por exemplo `GEMINI_MODEL`.

## Publicar para acessar pelo celular

O GitHub Pages hospeda apenas os arquivos estáticos e não executa o servidor Python. Para o chat funcionar no Safari sem instalar nada no iPhone, publique o repositório como Web Service no Render usando o arquivo `render.yaml` (Blueprint). Depois, adicione `GEMINI_API_KEY` e `ALEX_ACCESS_PASSWORD` nas variáveis privadas do serviço. Crie uma senha longa e exclusiva para proteger o endpoint. A chave do Gemini pode ter cota gratuita conforme região e limites atuais; não há garantia de uso ilimitado. O plano gratuito do host pode entrar em suspensão após inatividade.

Após o deploy, use o endereço HTTPS fornecido pelo Render, não o endereço github.io, para conversar com o modelo online. O histórico continua salvo no navegador do aparelho, não sincronizado entre dispositivos.

## Executar localmente

Defina a variável de ambiente do provedor antes de iniciar o servidor. Exemplo no Windows PowerShell: `$env:GEMINI_API_KEY='SUA_CHAVE'` e depois `python servidor.py`. No macOS/Linux: `export GEMINI_API_KEY='SUA_CHAVE'` e depois `python3 servidor.py`. Não compartilhe a chave nem faça commit dela.
