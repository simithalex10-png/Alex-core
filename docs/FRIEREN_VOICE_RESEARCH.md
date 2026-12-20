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

A leitura de respostas usa o endpoint privado do servidor `/api/voice/synthesize`, que chama o Gemini TTS com a voz predefinida Achernar e estilo em português brasileiro. O áudio WAV é devolvido ao navegador para reprodução; nenhuma voz instalada no dispositivo nem `SpeechSynthesisUtterance` é usada para falar as respostas.

- Modelo padrão: `gemini-3.8-flash-tts` (pode ser substituído por `GEMINI_TTS_MODEL`). A primeira síntese procura uma voz personalizada persistida chamada `ALEX CORE Frieren` e a cria via Voice Design se ainda não existir; o ID pode ser fixado por `FRIEREN_TTS_VOICE_ID`.
- Voz personalizada: identidade original criada pelo Gemini Voice Design com base em descrição vocal própria; `Achernar` é fallback se Voice Design não estiver disponível.
- Idioma: `pt-BR`.
- Chave: reutiliza `GEMINI_API_KEY` / aliases já aceitos pelo módulo Gemini.
- Limites: até 3.500 caracteres por síntese; endpoint sujeito ao limitador de solicitações existente.
- A conversa ao vivo continua usando Gemini Live com Achernar; a leitura de respostas usa o endpoint TTS dedicado.
- A direção vocal é original e inspirada em traços gerais da personagem. Não clona a gravação nem a identidade vocal de uma dubladora.

O Gemini TTS recebe o texto literal, uma anotação `speech_metadata` curta e o ID da voz personalizada. A implementação usa `POST /v1beta/interactions`, `response_format: audio` e recebe áudio WAV na etapa `model_output`. A voz é criada uma vez por projeto e reutilizada nas sínteses seguintes.
