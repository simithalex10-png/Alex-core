# Pesquisa de direção vocal da Frieren

## Objetivo

Definir uma identidade vocal original para a companheira Frieren do ALEX CORE, em português brasileiro. A referência é a interpretação dramática da personagem, não a reprodução da gravação ou da identidade vocal de uma atriz.

## Evidências públicas consultadas

### Dublagem brasileira

- Entrevista com Jacque Souza, voz brasileira de Frieren, publicada pelo Minha Série em 28/03/2026: https://www.tecmundo.com.br/minha-serie/603499-como-frieren-mudou-na-2-temporada-dubladora-comenta-evolucao.htm
  - A atriz descreve uma base vocal contida/quase apática, com nuances pequenas de ironia, compreensão e nostalgia.
  - A interpretação precisa manter o eixo reservado da personagem e inserir essas nuances quando a narrativa pede.
- Entrevista com elenco e direção de dublagem na CCXP 2024: https://ovicio.com.br/exclusivo-elenco-de-frieren-fala-sobre-o-processo-de-dublagem-do-anime/
  - Jacque Souza descreve o briefing inicial e o processo de imersão na personagem.

### Interpretação original japonesa

- Entrevista com Atsumi Tanezaki e equipe, publicada pelo Anime! Anime!: https://s.animeanime.jp/article/2023/09/29/80240.html
  - Tanezaki descreve uma emissão sem esforço corporal, relaxada e não excessivamente aguda.
- Entrevista com o diretor Keiichiro Saito e o designer de som Shoji Hata: https://shinseiki.blog/2024/04/07/saito-hata-interview-frieren/
  - A direção destaca que a voz suave transmite calor humano mesmo com expressão facial contida; a personagem não se esforça para falar e não deve soar simplesmente fria.

### Recurso técnico de voz

- Documentação oficial Gemini Live: https://docs.cloud.google.com/gemini/platform/models/live-api/configure-language-voice?hl=pt-br
  - Permite selecionar vozes predefinidas e orientar tom/sotaque por instruções do sistema.
  - Achernar é descrita pelo provedor como uma voz suave e está disponível como opção feminina.

## Especificação vocal resultante

- Idioma: português brasileiro natural.
- Base: voz feminina adulta, registro médio, relaxada e sem tensão aparente.
- Emissão: macia, estável, clara; sem sopros artificiais, sem infantilização e sem agudo constante.
- Energia: serenidade e economia de esforço, sem confundir calma com tristeza ou lentidão.
- Neutralidade: ponto de partida contido, nunca monotonia fixa.
- Ironia: seca, breve e com timing preciso.
- Curiosidade: pequena elevação tonal, sem entusiasmo exagerado.
- Compreensão/afeto: calor discreto, sem sentimentalismo teatral.
- Nostalgia: suavidade e pausas ligeiramente mais espaçosas.
- Humor: brincadeira espontânea e pontual, preservando a expressão geralmente reservada.
- Ritmo: conversacional moderado, variável conforme a ideia; pausas sem padrão mecânico.
- Dicção: vogais naturais e consoantes claras do português brasileiro.

## Como validar

1. Comparar as vozes predefinidas femininas suportadas pelo Gemini Live, começando por Achernar; não presumir que a descrição do catálogo garante o resultado em pt-BR.
2. Usar frases de teste originais, não falas copiadas do anime.
3. Avaliar separadamente leitura local do navegador e conversa Gemini Live: são pipelines diferentes e podem soar diferentes.
4. Testar cinco intenções com o mesmo texto-base: neutra, ironia seca, curiosidade, compreensão e nostalgia.
5. Registrar preferência auditiva, inteligibilidade, naturalidade, ritmo e consistência; ajustar uma variável por rodada.
6. Não tratar instruções textuais como treinamento acústico. A direção de voz guia o modelo, mas a identidade final depende do sintetizador e da voz predefinida escolhida.

## Limites

Esta pesquisa não é uma análise espectrográfica de todos os episódios. Não foram extraídos nem usados episódios completos, trilhas de áudio ou diálogos protegidos para treinamento. Entrevistas públicas e documentação técnica sustentam a direção geral. A implementação deve continuar sendo uma voz original, sem clonagem de uma dubladora específica.


## Síntese neural padrão no ALEX CORE

A leitura de respostas usa `/api/voice/synthesize`. O provedor principal é Gemini 3.8 Flash TTS por `generateContent` no Vertex AI, autenticado com OAuth. O modelo 3.8 não aceita Interactions API. O padrão é Achernar, uma voz predefinida feminina descrita pelo Google como suave. A solicitação inclui direção de estilo em português brasileiro para favorecer cadência conversacional, articulação clara, calor discreto e variação natural de entonação.

O Gemini 3.8 exige projeto Google Cloud, Vertex AI API habilitada, billing e credenciais OAuth com papel Vertex AI User (`roles/aiplatform.user`). O servidor aceita `GOOGLE_SERVICE_ACCOUNT_JSON` ou Application Default Credentials. Quando essas credenciais não estão disponíveis ou o Vertex falha, o adaptador tenta `gemini-2.5-flash-preview-tts` pela Gemini Developer API usando `GEMINI_API_KEY` ou a variável legada `Key.grmini`. A disponibilidade do fallback depende do acesso e da cota da chave. A resposta PCM do modelo 2.5 é convertida em WAV antes de ser entregue ao navegador. Se ambos os provedores falharem, a interface usa a voz pt-BR disponível no navegador. A alternativa do navegador pode variar entre iPhone, Safari, Android e desktop.

### Voz personalizada original

O repositório inclui `create_frieren_voice.py`, que solicita ao Gemini Voice Design uma identidade feminina original em português brasileiro, com registro médio, timbre macio e natural, sotaque neutro do Sudeste e interpretação conversacional. A criação é uma operação cobrada pelo Google e **não é executada automaticamente**.

O Voice Design personalizado continua sendo uma operação separada, potencialmente cobrada e baseada em Vertex AI. Para criá-la, configure localmente `GOOGLE_CLOUD_PROJECT`, `GOOGLE_SERVICE_ACCOUNT_JSON` e `FRIEREN_TTS_LOCATION=global`, confira a tabela de preços do Google e execute explicitamente:

```bash
python create_frieren_voice.py --confirm-billed-operation
```

O comando grava uma amostra WAV e imprime o ID retornado. Configure esse ID como `FRIEREN_TTS_VOICE_ID` nas variáveis privadas do Render. A partir daí, a síntese usa a identidade personalizada; Achernar continua como fallback. Nunca coloque o JSON da service account ou tokens no GitHub.

A conversa Gemini Live e a leitura TTS são pipelines distintos. O Live usa Achernar por padrão; a leitura de respostas usa a voz definida por `FRIEREN_TTS_VOICE_ID` ou Achernar. A voz é original e não clona o ChatGPT, uma dubladora ou qualquer pessoa real.
