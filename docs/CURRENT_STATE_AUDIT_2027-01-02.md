# Auditoria do estado real do ALEX CORE

Data da inspeção: 2027-01-02  
Base inspecionada: `main`  
Objetivo: distinguir funcionalidades presentes no código de funcionalidades ainda não comprovadas em produção.

## Resumo executivo

A inspeção de `main` encontrou mais funcionalidades do que constava na auditoria anterior. O frontend já contém fluxos de cadastro/login/logout de conta, envio de `X-Alex-User-Session`, e páginas para Treinamentos, Ocorrências, Indicadores e Relatórios. O backend também contém rotas e persistência por `owner_id` para diversos recursos.

Isso não significa que a plataforma esteja pronta para uso corporativo multiusuário. A sessão de conta é armazenada no `sessionStorage` e enviada por JavaScript no cabeçalho `X-Alex-User-Session`; não foi encontrada nesta inspeção uma sessão via cookie HttpOnly. A separação entre dados privados por conta existe em várias consultas, mas ainda requer testes de integração que demonstrem isolamento entre duas contas em todos os recursos e rotas.

## Evidências encontradas

### Contas e sessão

- `user_accounts.py` implementa cadastro, login, autenticação e revogação de sessões.
- O frontend contém formulários e chamadas para `/api/account/register`, `/api/account/login` e logout.
- O token é guardado em `sessionStorage` como `alex_user_session` e enviado no cabeçalho `X-Alex-User-Session`.
- `servidor.py` usa `ContextVar` (`DATA_OWNER`) para definir o proprietário durante uma requisição e restaura o contexto em `handle_one_request`.
- `require_data_access` aceita uma sessão de conta válida ou a autenticação administrativa legada.
- O modelo de token em `sessionStorage` continua exposto a código JavaScript executado na origem; avaliar migração para cookie HttpOnly, Secure e SameSite com proteção CSRF adequada.

### Persistência com escopo por proprietário

Foram verificadas consultas que filtram por `current_data_owner()` em:
- documentos de conhecimento e arquivos extraídos;
- arquivos e download por identificador;
- projetos;
- agenda;
- treinamentos;
- ocorrências;
- memórias e conversas persistentes.

As operações de atualização e exclusão de treinamentos e ocorrências também incluem `owner_id` na condição de atualização/exclusão. A existência desses filtros é uma evidência estática, não substitui testes de acesso cruzado.

### Módulos operacionais já presentes

- Treinamentos: cadastro, listagem, filtros, edição, status e progresso.
- Ocorrências: cadastro, listagem, filtros, edição, severidade e status.
- Indicadores: consulta de métricas reais do workspace, com estados indisponíveis sem preencher números fictícios.
- Relatórios: geração a partir do snapshot do workspace e exportação JSON.
- Setores e diretório de contas: módulo administrativo com tabelas de setores e vínculos de membros.

### Conhecimento documental

- Existem rotas de conhecimento e persistência de documentos.
- A busca combina documentos de conhecimento com texto extraído dos arquivos.
- A extração de arquivos é executada em segundo plano/por backfill.
- Ainda precisa ser demonstrado, com fixtures e testes, que upload, extração, busca, citação e download respeitam o mesmo escopo de conta em todos os caminhos.

## Lacunas e riscos prioritários

1. **Sessão no navegador:** token em `sessionStorage` e cabeçalho JavaScript. Avaliar cookie HttpOnly/Secure/SameSite, renovação, expiração e proteção CSRF. Não migrar sem testes de compatibilidade.
2. **Teste de isolamento ponta a ponta:** criar duas contas A e B e provar que B não consegue listar, ler, baixar, editar ou excluir recursos de A, mesmo conhecendo IDs.
3. **Cobertura completa de rotas:** auditar todas as rotas GET/POST/PUT/PATCH/DELETE, inclusive rotas de conhecimento, conversas, memória, arquivos, agentes, indicadores e relatórios. Confirmar que cada rota privada chama a autenticação antes de consultar dados.
4. **Dados legados:** definir formalmente quem é dono dos registros antigos com `owner_id='owner'`; não atribuir automaticamente esses dados ao primeiro usuário cadastrado.
5. **Escopo organizacional:** setores e membros existem, mas isso não prova que os documentos e recursos compartilhados por setor tenham autorização de leitura/escrita implementada. Definir explicitamente recursos privados, compartilhados por setor e administrativos.
6. **Treinamento corporativo:** o módulo atual registra itens e progresso; ainda não comprova trilhas estruturadas, conteúdo oficial, avaliações, quizzes, atribuição por setor ou histórico de conclusão auditável.
7. **Diagnóstico operacional:** há endpoint de diagnóstico, mas é necessário validar que os resultados se baseiam em dados/documentos disponíveis e que não apresenta inferências como fatos.
8. **Interface visual:** o arquivo `index.html` da branch `main` ainda contém código e telas legadas de personagem/estúdio. O CSS Shopee do PR #156 não está referenciado no `index.html` de `main`; a proposta visual ainda não foi integrada à base principal.
9. **Produção:** a inspeção do repositório não comprova que a versão atual do Render esteja no mesmo commit de `main`, nem que cada módulo tenha sido validado no ambiente publicado.

## Critérios mínimos antes de declarar multiusuário seguro

- Testes de integração com duas contas reais em banco PostgreSQL isolado.
- Testes de leitura, listagem, download, atualização e exclusão cruzadas para cada tipo de recurso.
- Testes de token adulterado, expirado, revogado e conta desativada.
- Testes de isolamento do `ContextVar` em requisições concorrentes e reutilização de conexões.
- Testes de migração dos dados legados e rollback.
- Auditoria de todas as rotas privadas e recursos administrativos.
- Smoke tests no navegador para cadastro, login, logout e expiração.
- Revisão de segurança do armazenamento de sessão e dos limites de autorização por setor.

## Próxima sequência técnica recomendada

1. Criar matriz automatizada de rotas privadas e requisitos de autenticação.
2. Implementar testes de isolamento entre duas contas com PostgreSQL.
3. Corrigir qualquer rota que não aplique escopo de proprietário antes de consultar ou alterar dados.
4. Projetar a migração de sessão para cookie seguro.
5. Definir autorização por setor e recursos compartilhados.
6. Retomar o redesign visual em uma branch separada, com validação real de navegador antes de integrar.

## Limite desta auditoria

Esta auditoria é uma inspeção estática do código de `main` e dos arquivos consultados. Não afirma que houve teste contra o PostgreSQL de produção, teste visual em iPhone, nem verificação do commit atualmente implantado no Render.
