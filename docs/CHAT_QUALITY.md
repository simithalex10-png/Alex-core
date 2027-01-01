# Qualidade do chat ALEX CORE

Este documento descreve o contrato de resposta do chat profissional. Não substitui teste com chave real do provedor.

## Chamadas reais

O endpoint `POST /api/chat` chama o provedor configurado (`gemini_provider.py`, demais APIs em `servidor.py` ou Ollama local). Não há resposta simulada apresentada como saída do modelo. Testes automatizados usam mocks apenas para isolar HTTP; isso não equivale a uma conversa real.

Se a chave estiver ausente, a API informa o nome da variável, por exemplo `GEMINI_API_KEY`. As alternativas legadas `Key.grmini` e `gemini.ia` continuam reconhecidas para o Gemini.

## Contrato em português brasileiro

O prompt de sistema exige distinguir:

- procedimento oficial
- informação de documento
- hipótese
- alegação não confirmada
- recomendação, sempre com a exigência de autorização

Citações usam o formato `[fonte:ID]` e só podem apontar para fontes recuperadas. Sem fonte, o assistente deve recusar inventar procedimento.

## RAG e citações

Com sessão administrativa e `DATABASE_URL`, o chat consulta `alex_knowledge_documents` e o texto extraído dos arquivos indexados, e devolve `citations` no JSON. A interface do chat mostra as citações `[fonte:ID]` e o aviso de recusa quando não há fonte. Cada citação recuperada é clicável e abre o trecho real (`excerpt`) ou `GET /api/knowledge/source?id=`. O chat público não lê a base privada.

A recuperação atual é lexical (`knowledge_core.rank_documents`), não embeddings.

## Streaming

O contrato padrão continua JSON `{reply, model, provider, citations}`. Clientes podem enviar `"stream": true` para receber `text/event-stream` com deltas reais do provedor.

## Memória

O histórico enviado pelo cliente continua sendo a memória de conversa padrão. Com sessão administrativa, `DATABASE_URL` e `conversation_id`, o servidor recupera a conversa persistida se o cliente omitir `history`. A tela de chat lista somente conversas persistidas da conta autenticada; sem sessão ou sem registros, mostra estado vazio. Um arquivo anexado na conversa é gravado em `/api/files` e o texto extraído entra como fonte real.

Memórias, conversas e documentos ainda usam `owner_id='owner'`. Isolamento por conta individual depende da PR #155 e não faz parte desta alteração.

## Avaliação offline

`python -m unittest tests.test_chat_quality -v` verifica o contrato do prompt, citações, recusa sem fonte e os caminhos que não exigem chave viva.

O conjunto logístico fica em `tests/fixtures/logistics_eval.json`, com perguntas de Recebimento, Picking, Packing, Expedição, Inventário, Cubscan e Qualidade. Cobre saudação, pergunta sem documento, pergunta com fixture de documento e pedido de recomendação.

`python -m unittest tests.test_logistics_eval -v` roda no CI sem chamar o modelo. As respostas desse teste são mocks explícitos, não saída de provedor.

`python -m unittest tests.test_chat_document_e2e -v` sobe o servidor local, cria uma conta, envia um documento de fixture, pergunta sobre ele e confere citação, rótulo de confiança, recusa sem fonte e isolamento entre contas. O provedor continua mockado.

A avaliação com modelo real é manual:

```bash
python3 scripts/eval_chat_live.py --base-url https://alex-core-ve51.onrender.com --report /tmp/logistics-eval.json
```

O chat público não lê a base privada. Os casos com documento só comprovam citação quando `ALEX_EVAL_SESSION` autentica uma sessão e a base dessa sessão devolve a fonte. Sem citação recuperada, o script marca o caso como fonte não recuperada.

Sem documento recuperado, o contrato pede recusa de procedimento oficial. Com fonte, a resposta deve citar `[fonte:ID]`. Recomendação operacional deve dizer que a mudança precisa de autorização. Saudação continua sem rótulo de evidência.
