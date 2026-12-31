# ALEX CORE — registro de execução

Última atualização: 23/12/2026 (UTC)

Este documento separa código integrado, testes, integração real e publicação. A ausência de evidência é registrada como pendência.

## Código integrado à main

- #103, #129: navegação responsiva, acessibilidade, estados de foco e regiões de anúncio.
- #104, #105, #117, #122: identidade da Frieren no produto, direção vocal pt-BR, TTS neural com fallback de navegador, seleção persistente de voz e interrupção de fala.
- #106: resiliência do chat Gemini e fallback de modelos.
- #109: redirecionamento do GitHub Pages antigo e dependência HTTP do Google Auth.
- #111: runtime 3D com VRM, GLB/GLTF, morph targets e sincronização labial por amplitude; não inclui um avatar final.
- #114, #116, #120, #130, #134: contratos de API, proteção de segredos em URLs/logs, Argon2id, chave de sessão dedicada, fail-closed quando a chave falta/é curta, nonce de sessão, lockout progressivo e auditoria administrativa com metadados mínimos.
- #121: auditoria e documentação de memória/banco.
- #123: navegação e layout mobile.
- #128: heartbeats persistidos dos workers e status no painel administrativo.
- #131: geração de cenas do Vision sem exigir personagem salvo.
- #132: scripts de backup/restore PostgreSQL com checksum, destino separado, confirmação e validação de shell no CI.
- #133: auditorias históricas, runbook e Blueprint alinhado a credenciais administrativas sync:false.
- #135: placeholders sync:false para token GitHub do Autopilot e credenciais Google Cloud, além de correções na documentação de voz, segurança e operação.

## Último estado verificado

- main no momento desta atualização: d01c09ff9cc3ab1fa451478b6f0a75600d0531bb, integrado após a PR #135.
- CI da PR #134: aprovado em backend, JavaScript e smoke tests de navegador. CI da PR #135: aprovado. CI de push da main para o SHA acima: aprovado.
- Render alex-core-ve51: branch main, autoDeploy=yes, gatilho commit. O último deploy ainda marcado live era 531e7b8a5f9a996bb2fffce6aaa50803ea8b86d1, anterior à main. Nenhum SHA recente foi confirmado em produção. A issue #113 acompanha a reconexão do webhook GitHub/Render.
- PostgreSQL alex-core-memory: PostgreSQL 18, plano Free, status available, expiração informada para 18/01/2027 18:02:22 UTC. PR #132 colocou o procedimento e scripts no repositório, mas nenhum dump ou restore independente foi executado/validado.
- TTS neural: GOOGLE_CLOUD_PROJECT e GOOGLE_SERVICE_ACCOUNT_JSON não estavam presentes no ambiente Render. O fallback pt-BR do navegador continua sendo a alternativa; voz neural real ainda não foi validada em produção. Criação de voz personalizada é paga e não foi executada.
- AUTOPILOT: fila, agentes, histórico, aprovações, CI gate, branches/PRs e heartbeats existem. ALEX_AUTOPILOT_GITHUB_TOKEN não estava presente no Render; portanto, as escritas GitHub do app estão desabilitadas. A PR #136 propõe ampliar a allowlist para módulos Python da raiz, frontend estático, testes, documentação e arquivos-fonte em static/, com busca contextual para arquivos de até 250 KB, criação segura de arquivos novos e patches textuais exatos com SHA. A mudança ainda depende de CI e integração; configurações, workflows, dependências, scripts, migrações e segredos continuam bloqueados. Ainda não há shell arbitrário, sandbox de código gerenciado pelo agente, merge ou deploy.
- 3D: runtime suporta importação VRM/GLB/GLTF. A árvore da main não contém arquivos .vrm, .glb ou .gltf; falta um asset humanoide licenciado com skeleton, expressões e animações para validar o avatar final.
- Segurança: o novo formato de sessão inclui nonce e invalida sessões anteriores após o deploy; administradores podem precisar entrar novamente. A trilha alex_security_audit guarda evento, resultado, IP validado, caminho sem query e método, sem corpos, prompts, senhas ou tokens. O contador de lockout é local ao processo; escalar para múltiplas instâncias exige armazenamento compartilhado.

## Bloqueios externos e próximas ações

1. Reconectar a integração GitHub/webhook do Render no painel; confirmar deploy do SHA exato da main e executar smoke tests não destrutivos.
2. Configurar GOOGLE_CLOUD_PROJECT e GOOGLE_SERVICE_ACCOUNT_JSON no Render, com credenciais de mínimo privilégio; testar áudio neural real em desktop/mobile.
3. Configurar ALEX_AUTOPILOT_GITHUB_TOKEN como fine-grained token restrito a este repositório, com Contents read/write, Pull requests read/write e Actions read-only.
4. Executar scripts/backup_postgres.sh em ambiente confiável com acesso privado ao banco; guardar dump e checksum em armazenamento criptografado; restaurar em destino separado e validar schema/contagens antes de qualquer corte.
5. Fornecer/selecionar asset 3D licenciado e validar importação real, expressões e animações.
6. Implementar execução de testes isolada gerenciada pelo Autopilot, limites agregados de diff e orçamento por missão; atualmente a validação ocorre via GitHub Actions.
7. Estabelecer retenção para a trilha de auditoria e mover lockout para armazenamento compartilhado antes de escalar.

## Regras de conclusão

- Código integrado não significa publicado.
- CI da PR não substitui CI do commit exato da main.
- Deploy live precisa apontar para o SHA esperado.
- Configuração TTS não significa áudio neural testado.
- Runtime 3D não significa avatar final.
- Scripts de backup não significam backup restaurável.
- Worker ativo não significa autonomia de engenharia irrestrita.
- Nenhuma cobrança, migração irreversível ou alteração de plano foi executada.
