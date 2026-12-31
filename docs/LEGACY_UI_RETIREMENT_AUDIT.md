# ALEX CORE — auditoria de interface legada e retirada segura

Data: 2026-12-31  
Branch de inspeção: `feat/shopee-professional-design` (PR #156)  
Backend de referência: `feat/individual-user-accounts-history` (PR #155)

## Evidências verificadas no código

### Navegação atual não corresponde à especificação corporativa

Os botões de navegação existentes são: Início, Chat, Projetos, Memória, Arquivos, Ferramentas, Agentes (Autopilot), Agenda, Configurações e Administração.

A especificação corporativa exige: Visão geral, Assistente IA, Diagnóstico operacional, Base de conhecimento, Treinamentos, Ocorrências, Indicadores, Relatórios e Administração.

Não se deve simplesmente renomear botões. Diagnóstico, treinamento, ocorrências, indicadores e relatórios precisam de modelos, APIs, permissões, persistência, estados vazios e testes reais antes de aparecerem como módulos disponíveis.

### Telas fora do escopo corporativo ainda estão no HTML

O documento atual contém, entre outros, os IDs de página:

- `companion`, `characters` e `adultStudio`;
- `vision`, ligada a fluxos de criação de conteúdo;
- `memory`, `projects`, `agents` e `agenda`, que precisam ser avaliados quanto à utilidade corporativa antes de serem mantidos ou substituídos.

O HTML contém numerosas referências à experiência Frieren/personagem e à área adulta. Essas áreas não fazem parte do produto aprovado.

### Rotas do backend ainda expõem funcionalidades legadas

A lista de rotas POST ainda inclui fluxos como:

- `/api/frieren/action`, `/api/voice/synthesize` e `/api/live/session`;
- `/api/admin/adult/chat`;
- `/api/creative/*`;
- `/api/characters` e `/api/conversations`.

A retirada deve ser feita após mapear dependências compartilhadas. Não remover módulos inteiros por busca/substituição: autenticação administrativa, chat, arquivos e armazenamento podem compartilhar funções.

### Autenticação individual ainda não está integrada ao frontend

Na branch de interface inspecionada, não há referência a `/api/account` nem ao header `X-Alex-User-Session`. Já a branch de autenticação implementa `/api/account/me`, cadastro, login e logout, mas o backend ainda usa o proprietário fixo `owner` em operações de persistência.

Portanto, não declarar login individual integrado, histórico privado sincronizado ou isolamento entre contas.

### Módulos corporativos ainda não possuem contratos próprios

Na interface atual não foram encontradas referências a endpoints específicos de diagnóstico, treinamento, ocorrências, indicadores ou relatórios. Isso não prova que não exista código reutilizável, mas confirma que esses módulos ainda não estão conectados na experiência principal.

## Plano de transição sem regressões

1. Congelar a expansão das experiências pessoais, de personagem e criação adulta.
2. Inventariar os handlers JavaScript, IDs DOM, rotas, tabelas e dependências compartilhadas de cada tela legada.
3. Concluir identidade autenticada no backend e testes de isolamento entre duas contas antes de abrir o sistema a colaboradores.
4. Criar o shell corporativo com navegação baseada em módulos realmente disponíveis. Módulos ainda não implementados devem ficar ausentes ou explicitamente marcados como indisponíveis, nunca simulados.
5. Migrar as funções úteis para o produto corporativo: chat de trabalho, arquivos, busca documental, projetos operacionais e agenda de ações, conforme contratos e permissões.
6. Desativar gradualmente rotas e telas fora de escopo, com testes de regressão para as capacidades compartilhadas.
7. Implementar os módulos corporativos ponta a ponta, cada um com autorização, persistência, auditoria, interface, estados de erro/vazio e testes.
8. Validar visualmente em iPhone, tablet e desktop antes de promover a reformulação.

## Critérios de conclusão desta retirada

- Nenhum item de navegação aponta para experiência adulta, personagem ou criação pessoal.
- Nenhuma rota fora de escopo permanece publicamente acessível sem necessidade operacional justificada.
- Fluxos corporativos preservados continuam funcionando após a remoção.
- Não há botões que apenas mudam de página sem executar uma capacidade real.
- A suíte automatizada e os smoke tests mobile/desktop passam após cada etapa.
- Dados legados são preservados conforme política de retenção e não são expostos durante a migração.

## Limites desta auditoria

Este documento registra inspeção estática do HTML e do servidor. Não afirma que todos os handlers foram exercitados em navegador nem que todos os módulos estão implementados. A execução de CI aprovada valida a suíte existente, não substitui testes de aceite dos novos módulos.
