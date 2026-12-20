# Voz neural da Frieren no ALEX CORE

A voz do ALEX CORE é uma voz original inspirada no perfil de personagem desejado. Ela não reproduz a gravação nem imita a atriz de voz do anime.

## Configuração do Google Cloud

A síntese usa Gemini 3.8 Flash TTS pela Gemini Platform API e a criação da voz usa a Voices API (prévia).

1. Crie ou selecione um projeto Google Cloud com faturamento habilitado.
2. Habilite a Vertex AI API / Gemini Enterprise conforme a disponibilidade do projeto.
3. Crie uma service account dedicada ao ALEX CORE e conceda o papel **Vertex AI User**.
4. Gere uma chave JSON da service account e guarde-a como segredo. Nunca a envie por chat, commit ou arquivo do repositório.
5. No Render, adicione estas variáveis privadas ao serviço:
   - `GOOGLE_CLOUD_PROJECT`: ID do projeto Google Cloud.
   - `GOOGLE_SERVICE_ACCOUNT_JSON`: conteúdo JSON completo da chave da service account.
   - Opcional: `GOOGLE_CLOUD_LOCATION=global`.
   - Opcional: `GEMINI_TTS_MODEL=gemini-3.8-flash-tts`.
   - Opcional: `FRIEREN_TTS_VOICE_ID`: ID `voice_...` caso uma voz já tenha sido criada manualmente.
6. Faça login na área administrativa do ALEX CORE antes de usar a síntese. A rota de síntese é protegida porque gera consumo faturável.

## Provisionamento da voz

Na primeira síntese autenticada, o servidor consulta as vozes promptadas já armazenadas no projeto. Se não encontrar uma voz chamada `ALEX CORE Frieren`, cria uma voz original em português brasileiro com Voice Design e guarda o ID no projeto Google Cloud. As solicitações seguintes reutilizam esse ID.

A criação de voz é um recurso em prévia e pode ter cobrança e cotas próprias. Se a API estiver indisponível, o servidor informa o erro; não substitui silenciosamente a voz personalizada por um áudio de teste.

## Segurança

- Nunca faça commit da chave JSON.
- Restrinja a service account ao projeto e às permissões necessárias.
- Mantenha `ALEX_ACCESS_PASSWORD` configurada no Render.
- O endpoint `/api/voice/synthesize` exige sessão administrativa válida e aplica limite de solicitações.
