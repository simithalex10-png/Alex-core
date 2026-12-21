# Estúdio de histórias interativas

Esta branch adiciona a primeira camada de domínio do Estúdio Narrativo do ALEX CORE.

## Incluído
- Perfis de personagens fictícios adultos com identidade, personalidade e passado.
- Histórias privadas por padrão, com gêneros e premissa.
- Capítulos com 2 a 6 escolhas ramificadas.
- Registro de escolhas e avanço de capítulo.
- Estado de continuidade (local, tempo, relações, fatos e tramas abertas).
- Compilador de contexto para conectar qualquer provedor de texto já configurado.
- Modo adulto opcional com restrições explícitas: personagens adultos, consentimento e limites legais.

## Integração pendente
Esta entrega é a camada de domínio, não a experiência completa. A próxima etapa é conectar rotas autenticadas no servidor, persistência PostgreSQL por proprietário, interface no site e testes de integração. Nenhuma chave de provedor é necessária neste módulo.

## Testes
`python -m unittest tests.test_story_core`
