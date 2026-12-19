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
