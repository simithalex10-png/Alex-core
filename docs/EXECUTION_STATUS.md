# ALEX CORE — registro de execução

Última atualização: 2026-12-23 (UTC)

Este arquivo registra fatos verificados e separa implementação integrada de recursos disponíveis na produção.

## Integrado à main

- PR #103: navegação responsiva e acessibilidade.
- PR #104 e #105: identidade do criador e voz Frieren como padrão inicial, respeitando preferências posteriores.
- PR #106: resiliência do chat Gemini e fallback entre modelos.
- PR #109: redirecionamento do GitHub Pages antigo para o Render e dependência HTTP do Google Auth.
- PR #111: runtime 3D com suporte VRM, GLB/GLTF e morph targets; não fornece por si só um modelo final da Frieren.
- PR #114: contratos de API, tratamento de erros JSON e proteção de dados de requisição.
- PR #116: bloqueio progressivo contra força bruta no login administrativo.
- PR #117: direção de voz Frieren em português brasileiro, fallback do navegador e criação de voz personalizada somente por operação explícita.

## Verificações da rodada

- Commit da main após PR #117: `142f96a1c7dbff29918e5b249f6f9e243eca7501`.
- CI da PR #117: aprovado, incluindo backend, validação JavaScript e smoke tests de navegador desktop/mobile.
- CI do commit da main: iniciado em `51285748217`; resultado ainda precisa ser confirmado.
- Render: serviço `alex-core-ve51`, branch `main`, auto-deploy declarado como habilitado.
- Render ainda reporta como live o commit `531e7b8a5f9a996bb2fffce6aaa50803ea8b86d1`, anterior às integrações recentes. Não há evento recente de deploy. A issue #113 acompanha a reconexão/validação do webhook.
- TTS neural: não está pronto em produção enquanto as credenciais Google Cloud exigidas não estiverem configuradas.
- PostgreSQL `alex-core-memory`: plano Free, status disponível, expiração informada para 2027-01-18 18:02:22 UTC. Backup restaurado e migração ainda não foram validados.
- Personagem 3D: runtime suporta VRM/GLB/GLTF, mas o asset humanoide final com rig, expressões e animações ainda não foi fornecido/validado.
- AUTOPILOT: fila, agentes, auditoria, memória de tarefas e worker existem no código; execução de engenharia com escrita GitHub/isolamento completo ainda tem lacunas e deve ser validada antes de ser anunciada como autônoma.

## Bloqueios e próximos trabalhos prioritários

1. Resolver a sincronização do webhook GitHub/Render e confirmar o SHA publicado sem sobrepor auto-deploy.
2. Validar CI de main e executar smoke tests não destrutivos na URL publicada após o deploy correto.
3. Preservar PostgreSQL antes da expiração: exportar, restaurar em destino separado, validar schema/contagens e só então planejar a troca.
4. Configurar credenciais Google Cloud no Render para TTS neural, sem enviar segredos para GitHub ou chat; validar áudio real e latência.
5. Fornecer e validar um asset humanoide Frieren licenciado com skeleton, animações e expressões.
6. Auditar PRs antigas individualmente e recuperar apenas mudanças não duplicadas e compatíveis.
7. Endurecer autenticação administrativa: remover gradualmente o fallback legado em texto puro somente após provisionar hash Argon2id e chave de assinatura dedicados, com plano de recuperação.
8. Evoluir AUTOPILOT com execução isolada, permissões mínimas, limites, logs e CI vinculado ao SHA exato da branch.

## Regra de status

- Código integrado não significa publicado.
- Teste automatizado não substitui teste com provedor/credenciais reais.
- Um runtime 3D não significa que exista um avatar final.
- Uma configuração de TTS não significa que áudio neural esteja ativo.
- Nenhum bloqueio externo autoriza expor segredos, gerar cobranças ou arriscar dados de produção.
