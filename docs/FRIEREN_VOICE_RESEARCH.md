# Direção vocal da Frieren no ALEX CORE

## Objetivo
Criar uma identidade vocal original em português brasileiro para a companheira Frieren do ALEX CORE, com base em traços gerais de serenidade, observação, contenção emocional e humor seco. Não clona gravações nem a identidade de uma dubladora.

## Arquitetura correta
- Síntese pelo Gemini 3.8 Flash TTS usando a API GenerateContent da Vertex AI.
- Voz personalizada criada pela Voices API (Voice Design), com `store=true`, `type=VOICE_TYPE_PROMPTED` e sem campo `model`.
- O ID `voice_...` é reutilizado nas solicitações TTS.
- O áudio WAV é enviado ao navegador e reproduzido por um elemento de áudio; não há saída por SpeechSynthesis do dispositivo.
- Gemini Live continua sendo o transporte de microfone/transcrição. A fala audível da resposta é refeita pelo TTS personalizado, pois a voz customizada é aplicada ao Gemini TTS, não ao transporte Live.

## Configuração obrigatória no Render
A API Gemini 3.8 Flash TTS/Voice Design usada aqui é a API da Vertex AI, não a API Interactions do Gemini Developer API. Configure:
- `GOOGLE_CLOUD_PROJECT`: ID do projeto Google Cloud com Gemini/Vertex AI habilitado e faturamento ativo.
- `GOOGLE_SERVICE_ACCOUNT_JSON`: JSON de uma service account com permissão de uso da Vertex AI.
- Opcional: `FRIEREN_TTS_VOICE_ID`: ID `voice_...` já criado para evitar nova resolução.
- Opcional: `GEMINI_TTS_MODEL`: `gemini-3.8-flash-tts` (padrão) ou `gemini-3.8-flash-lite-tts`.

A chave `Key.grmini` isolada não autentica essa API Vertex TTS. O endpoint retorna erro explícito enquanto as credenciais não estiverem configuradas. Não usa fallback silencioso para voz local.

## Perfil vocal
Voz feminina adulta, registro médio relaxado, articulação clara de português brasileiro, ritmo conversacional moderado, serenidade sem monotonia, calor discreto, ironia seca pontual e variação emocional sutil. Evitar infantilização, agudo constante, sussurro artificial e atuação teatral.

## Referências técnicas
- Gemini TTS: https://docs.cloud.google.com/gemini/platform/models/text-to-speech
- Voice Design: https://docs.cloud.google.com/gemini/platform/models/text-to-speech/voice-design
