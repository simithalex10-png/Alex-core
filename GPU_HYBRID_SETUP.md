# ALEX CORE — infraestrutura híbrida de GPU (fase zero-custo)

## Objetivo

Manter o ALEX CORE e suas APIs na Render. O processamento pesado fica em um runtime GPU externo, iniciado manualmente e desligado ao terminar. O site não deve depender de uma sessão gratuita para funcionar.

## Limite real do orçamento zero

- Kaggle oferece notebooks com GPU sem custo, mas disponibilidade e duração são limitadas; pode haver fila e interrupção.
- Google Colab gratuito não garante GPU nem tempo de execução. A FAQ oficial informa limite variável, até 12 horas em geral, e alerta que runtimes gratuitos costumam ser encerrados quando usados como backend de geração por interface web.
- Portanto, não existe SLA, fila 24/7 ou geração sob demanda garantida com R$ 0.
- O Wan 2.2 TI2V-5B suporta texto/vídeo e imagem/vídeo em 720p/24fps, mas o projeto oficial demonstra execução em GPU de consumidor como RTX 4090. Uma GPU gratuita tipo P100/T4 não deve ser tratada como compatibilidade garantida.

## Arquitetura alvo

1. **Render (controle):** autenticação, perfis, fila, estado e histórico.
2. **GPU externa (execução):** runtime efêmero Kaggle ou máquina própria, executando o worker.
3. **Armazenamento privado:** resultados devem ser enviados ao backend autenticado ou object storage privado. Não usar disco efêmero do Render para arquivos finais.
4. **Modo indisponível:** se não houver GPU conectada, a interface deve informar que a geração está offline, sem fingir que o vídeo está sendo produzido.

## Fase implementada nesta PR

- Este repositório passa a incluir um diagnóstico de GPU para validar CUDA, modelo da GPU e VRAM antes de baixar modelos grandes.
- Dependências de GPU ficam isoladas em `requirements-gpu-worker.txt`; não são adicionadas ao `requirements.txt` do Render.
- Nenhum segredo, chave de provedor ou token foi adicionado ao Git.
- Nenhuma variável do Render, serviço de produção, banco de dados ou branch principal foi alterado.
- Esta PR ainda **não ativa geração de vídeo**: `gpu_jobs.py` contém apenas as primitivas da fila e armazenamento de resultado no PostgreSQL. As rotas HTTP autenticadas, worker de inferência Wan, integração com a interface e testes ponta a ponta ainda precisam ser implementados antes de conectar a interface.

## Diagnóstico em runtime GPU

No notebook Kaggle, selecione um acelerador GPU e execute:

```bash
python -m pip install -r requirements-gpu-worker.txt
python gpu_runtime_check.py
```

O diagnóstico é local e não publica uma porta. Revise o nome da GPU e a VRAM antes de tentar baixar os pesos.

## Próximas etapas obrigatórias

1. Integrar `gpu_jobs.py` às rotas autenticadas do servidor e criar testes de concorrência, lease, retomada e autorização.
2. Criar autenticação de worker com token dedicado e rotação, separado da senha administrativa.
3. Implementar adaptador Wan 2.2 TI2V-5B com offload, limites de duração/resolução e validação de entrada.
4. Entregar MP4 por armazenamento privado com limite de tamanho, expiração e autorização por proprietário.
5. Integrar o estúdio à fila, com cancelamento, polling, progresso e erros explícitos.
6. Testar com GPU real, reinício de runtime, perda de conexão, timeout, arquivo grande e permissões.
7. Só depois avaliar merge e deploy, mediante autorização específica.

## Referências

- Wan 2.2: https://github.com/Wan-Video/Wan2.2
- Kaggle Notebooks: https://www.kaggle.com/docs/notebooks
- Google Colab FAQ: https://research.google.com/colaboratory/faq.html
