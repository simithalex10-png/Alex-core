# Equipe 03 — Auditoria e endurecimento da experiência de voz da Frieren

Data: 2026-12-22
Branch: `codex/frieren-ai-voice-2026-12-22`
Base: `codex/frontend-interface-audit-2026-12-22`

## Alterações desta rodada

- A síntese de fala continua usando o endpoint neural do servidor `/api/voice/synthesize`.
- Removido o fallback silencioso para `SpeechSynthesisUtterance`: quando o TTS neural falha, a resposta em texto permanece disponível e o erro real é mostrado.
- Achernar permanece como voz principal; vozes alternativas podem ser escolhidas na interface.
- A escolha de voz de saída é persistida localmente no navegador e enviada ao servidor na solicitação TTS.
- Adicionado controle explícito para interromper a reprodução neural em andamento.
- Gemini Live continua sendo o caminho de voz bidirecional com microfone e transcrições pt-BR; a sessão exige gesto do usuário, HTTPS, permissão de microfone e credenciais/cota válidas.

## Limites e bloqueios que não podem ser mascarados

- Não foi possível validar uma chamada real aos provedores nesta execução porque o repositório não expõe credenciais e não se deve imprimir ou solicitar segredos em commits. O teste real depende de `GEMINI_API_KEY` para Gemini Live e das credenciais Vertex AI (`GOOGLE_CLOUD_PROJECT` e `GOOGLE_SERVICE_ACCOUNT_JSON` ou ADC) para o TTS atual.
- A memória PostgreSQL existente é isolada por `character_id`, mas a gravação/recuperação automática no chat público depende de sessão administrativa autenticada e `DATABASE_URL`. Sem isso, o histórico permanece no armazenamento local do navegador. Não foi criado um atalho que exponha memória privada a visitantes.
- O avatar 2D atual é uma imagem estática; a classe CSS `talking` é apenas estado visual. Sincronização labial real exige modelo 3D com morph targets/visemas ou pipeline de alinhamento de áudio. Não foi rotulada como lip-sync real.
- O modo Gemini Live entrega áudio nativo e transcrições, mas precisa ser testado com chave habilitada, cobrança/cota e navegador real. Reprodução automática de TTS também pode ser bloqueada pelo autoplay policy; nesse caso o player de áudio continua disponível para toque manual.

## Validação

- Testes de contrato foram atualizados para impedir o retorno do fallback de voz local e verificar seleção de voz e interrupção.
- Os testes automatizados e a validação de integração real devem ser confirmados pelo workflow do GitHub Actions após o commit.
- Nenhum merge ou deploy em produção foi executado.
