# Equipe 03 — Auditoria Backend, IA e Voz

Data: 2026-12-22  
Branch: `audit/team-03-backend-ai-voice-2026-12-22`  
Base auditada: `main` em `212acf329d1f26dd4470f8b909f022456f6a9099`

## Resumo executivo

A API é servida por `servidor.py`, com adaptadores separados para Gemini, Gemini Live, TTS, roteamento de provedores e módulos de persistência. O backend já possui autenticação administrativa Argon2id, tokens de sessão HMAC, PostgreSQL, telemetria sem conteúdo de prompts e namespaces separados para conversas privadas.

Esta auditoria encontrou dois problemas de roteamento/autorização que foram corrigidos nesta branch:

1. `POST /api/frieren/action` tinha implementação e rate limit, mas não constava na allowlist de rotas POST. A rota terminava em 404 antes de chegar ao executor. Ela foi registrada como rota pública limitada, coerente com `frieren_actions.PUBLIC_ACTIONS`, que permite somente pesquisa web, planejamento e ideação.
2. `POST /api/voice/synthesize` era público apesar de consumir a integração TTS faturável. Agora exige sessão administrativa válida. O frontend envia `X-Alex-Session` e encaminha usuários sem sessão para o login administrativo antes de solicitar a síntese.

## APIs e provedores

Provedores configurados no roteador: Anthropic, OpenAI, OpenRouter, Groq, Gemini, DeepSeek, Mistral e Together AI. Ollama é o caminho local/fallback quando disponível.

- As credenciais são lidas do ambiente do servidor; não devem ser enviadas ao navegador.
- O adaptador Gemini valida o identificador do modelo, limita o timeout, classifica erros HTTP e remove padrões conhecidos de API key das mensagens.
- A telemetria armazena provedor, modelo, duração, status HTTP, tokens e categoria de erro, sem gravar prompt ou chave.
- Falhas e cotas externas não podem ser corrigidas pelo código local; dependem do projeto e da conta do provedor.

## Conversação e persistência

- Conversas, personagens e memórias administrativas usam PostgreSQL quando `DATABASE_URL` está configurada.
- O histórico persistido é validado, limitado a 80 mensagens e 5.000 caracteres por mensagem.
- Os registros atuais usam `owner_id = "owner"`: o modelo é de proprietário único, não de contas multiusuário.
- Sem PostgreSQL, a interface mantém sua experiência local no navegador; isso não equivale a persistência central no servidor.
- Conversas adultas e de criador usam `alex_private_conversations`, com namespaces `admin_adult_chat` e `admin_creator_chat`, separados da conversa principal da Frieren.
- As rotas administrativas de leitura/escrita e os namespaces privados exigem sessão administrativa.

## Autenticação e segurança

- Hash Argon2id tem precedência sobre a variável legada `ALEX_ACCESS_PASSWORD`.
- Sessões são assinadas com HMAC, expiram após 8 horas e são invalidadas quando a credencial muda.
- A configuração de produção deve usar `ALEX_ACCESS_PASSWORD_HASH` e `ALEX_SESSION_SIGNING_KEY`, removendo `ALEX_ACCESS_PASSWORD` legado.
- A voz neural TTS passou a exigir sessão administrativa porque cada solicitação pode consumir cota faturável.
- A conversa pública continua sem sessão, mas não recebe memórias privadas; as ações públicas da Frieren são limitadas a uma allowlist de ferramentas de baixo risco.
- Gemini Live continua criando sessão e token temporário para o cliente, com rate limit. O token de sessão não deve ser confundido com a chave principal do provedor.

## Voz

Há dois fluxos distintos:

1. **Leitura neural (TTS):** `/api/voice/synthesize`, adaptador `frieren_tts.py`, Vertex AI/Gemini TTS e reprodução WAV no navegador. O backend procura ou provisiona uma identidade vocal original persistente (`ALEX CORE Frieren`) por projeto e mantém cache concorrente seguro; se a Voice Library/Design não estiver disponível, usa Achernar como fallback. O navegador pode recorrer à voz pt-BR local se o serviço neural falhar.
2. **Conversa ao vivo:** `/api/live/session` e `live_voice.py`, com sessão Gemini Live, áudio do microfone, transcrição pt-BR e reprodução de áudio nativo.

A voz principal é ativada por padrão na interface e pode ser desativada localmente. O navegador ainda pode exigir uma interação do usuário para conceder microfone e liberar reprodução de áudio. Os testes atuais validam contratos, payloads, erros e limpeza de recursos; não simulam uma chamada faturável real nem comprovam áudio audível sem credenciais Google válidas.

Configuração externa para TTS neural: `GOOGLE_CLOUD_PROJECT`, `GOOGLE_SERVICE_ACCOUNT_JSON` (ou ADC) e acesso Vertex AI. Gemini Live depende de chave Gemini com acesso ao recurso. Nenhuma credencial foi alterada nesta missão.

## Streaming de respostas — lacuna confirmada

O caminho atual de chat é síncrono: adaptadores OpenAI-compatíveis enviam `stream: false`, Gemini usa `generateContent` sem streaming e Ollama também recebe `stream: false`. A API devolve JSON após a resposta completa; não há contrato SSE/NDJSON de ponta a ponta no frontend.

Portanto, streaming em tempo real ainda não está implementado. Não foi marcado como concluído nem substituído por uma animação visual. A implementação exige contrato de eventos, cancelamento, tratamento de desconexão, adaptação dos provedores e consumo incremental no frontend, preservando persistência e limites.

## Validação

- Foram adicionados testes de regressão para o registro/execução pública de `/api/frieren/action`, incluindo rate limit.
- Foi adicionado contrato de segurança para exigir sessão na síntese neural e confirmar que o frontend envia o token.
- No primeiro CI do PR, a suíte Python e a validação JavaScript passaram; o smoke test Chromium falhou ao esperar a resposta simulada do chat ficar visível, embora o elemento estivesse no DOM em estado oculto. É uma falha de navegação/visibilidade da interface a investigar com a Equipe 02, não um teste de áudio/IA. As alterações posteriores de provisionamento da voz personalizada e recuperação de áudio foram adicionadas depois dessa execução e ainda não receberam uma execução CI própria. A tentativa de clonar o repositório para executar localmente não foi possível porque o ambiente de execução não tem resolução de rede para github.com. Testes de integração com Google Cloud dependem de credenciais externas e não serão simulados como sucesso.
- Nenhum merge, deploy, alteração de secrets ou publicação em produção foi executado.
