# ALEX CORE — auditoria de aderência ao produto corporativo

Data da inspeção: 2026-12-31  
Escopo: branch `main`, PR #155 e PR #156.  
Objetivo: registrar diferenças verificáveis entre o produto atual e a especificação corporativa aprovada.

## Resumo executivo

O repositório contém uma aplicação funcional em evolução, mas ainda não corresponde à plataforma de inteligência operacional descrita na especificação. O trabalho deve ser incremental, preservar os fluxos existentes que forem úteis e retirar da experiência corporativa os recursos fora de escopo.

## Estado observado

| Área | Evidência atual | Situação em relação ao objetivo |
|---|---|---|
| Identidade visual | `alex-core-redesign.css` ainda define uma identidade escura com violeta/azul; PR #156 adiciona uma camada laranja | Em transição; revisão visual de navegador pendente |
| Navegação | Dashboard, Chat, Projetos, Memória, Arquivos, Ferramentas, Agentes, Agenda, Configurações e Administração | Navegação atual não corresponde aos módulos corporativos planejados |
| Dashboard | Existe shell e carregamento de status/serviços | Não comprova painel de indicadores operacionais reais |
| Assistente IA | Existe rota de chat e integração com provedores | Precisa de validação funcional e identidade de conta |
| Base de conhecimento | Há código e rotas de conhecimento/omnibrain | Não comprova biblioteca documental completa com ciclo de versões, acesso setorial e fontes no chat |
| Diagnóstico operacional | Não há módulo dedicado visível na navegação atual | Não implementado como fluxo corporativo |
| Treinamentos | Não há módulo dedicado visível na navegação atual | Não implementado como LMS corporativo |
| Ocorrências | Não há módulo dedicado visível na navegação atual | Não implementado como fluxo de registro e acompanhamento |
| Indicadores e relatórios | Há status e telemetria técnica | Não comprova KPIs operacionais com filtros e dados de negócio |
| Tema claro/escuro | Não foi localizado controle de tema com persistência por conta | Pendente |
| Multiusuário | PR #155 adiciona base de contas, mas mantém owner fixo em operações de dados | Bloqueado; não declarar isolamento |
| Mobile | Há CSS responsivo e testes de browser existentes | Exige validação específica da nova camada laranja e dos módulos |

## Desvio de escopo a corrigir

A interface e o backend ainda contêm experiências pessoais/de personagem e rotas administrativas de chat adulto, que não pertencem ao produto corporativo definido. Esses recursos devem ser retirados da navegação e descontinuados de forma controlada, após mapear dependências e garantir que a remoção não afete autenticação, chat corporativo, arquivos ou rotas compartilhadas.

Não criar novas telas de diagnóstico, treinamento, ocorrências ou relatórios com dados de demonstração apresentados como reais. Cada módulo deve nascer ligado a modelos, permissões, APIs e estados vazios honestos.

## Próxima sequência recomendada

1. **Segurança primeiro:** completar autenticação, identidade autenticada em todas as operações privadas, migração segura e testes de duas contas.
2. **Estabilidade:** validar contratos HTTP, chat, upload, leitura e gravação, erros JSON e smoke tests.
3. **Design system:** validar PR #156 no navegador e ajustar todas as superfícies reais, não apenas o shell.
4. **Navegação corporativa:** substituir gradualmente as áreas fora de escopo por módulos corporativos implementados de ponta a ponta.
5. **Conhecimento:** consolidar ingestão, indexação, controle setorial, versões, RAG e referências.
6. **Operação:** implementar ocorrências, diagnóstico, ações corretivas/preventivas, treinamentos e indicadores sobre dados reais.
7. **Produção:** staging, QA, segurança, mobile/desktop e aprovação antes de publicar.

## Regras de evidência

- Uma rota existente não prova que a funcionalidade esteja completa.
- Uma tela renderizada não prova que seus botões executem ações reais.
- Testes com mocks não provam que credenciais ou provedores externos estejam configurados.
- Uma sessão administrativa não equivale a uma conta individual.
- Um tema CSS não equivale a alternância de tema persistida.
- Nenhum PR desta auditoria deve ser mesclado ou publicado sem os critérios de aceite correspondentes.
