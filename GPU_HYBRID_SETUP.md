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

## Implementado nesta PR

- Diagnóstico local de CUDA, GPU e VRAM em `gpu_runtime_check.py`.
- Dependências isoladas em `requirements-gpu-worker.txt`, sem contaminar o runtime web da Render.
- Fila PostgreSQL em `gpu_jobs.py`, com claim concorrente, lease de 5 minutos, recuperação de tarefas abandonadas e validação MP4 de até 32 MB.
- Registro persistente de workers em `gpu_pool.py`, com heartbeat, expiração automática após 90 segundos, capacidade por worker e balanceamento pelo número de tarefas em execução.
- Rotas administrativas para consultar o pool, criar tarefas e consultar histórico.
- Rotas de worker protegidas por `ALEX_GPU_WORKER_TOKEN), separado da senha administrativa:
  - `POST /api/creative/gpu/worker/heartbeat`
  - `POST /api/creative/gpu/worker/claim`
  - `POST /api/creative/gpu/worker/finish`
- Rotas administrativas:
  - `GET /api/creative/gpu/pool`
  - `GET /api/creative/gpu/jobs` e `GET /api/creative/gpu/jobs?id=...`
  - `POST /api/creative/gpu/jobs`
- Nenhum segredo foi adicionado ao Git; nenhuma variável do Render, serviço, banco, produção ou contratação foi alterada.

## Ainda não é uma geração funcional ponta a ponta

O pool e as rotas de fila estão implementados, mas ainda faltam o cliente/worker executável com inferência Wan 2.2, a integração visual do Character Studio, cancelamento e entrega/expiração de arquivos por armazenamento privado. Até essas partes serem concluídas e testadas em GPU real, o pool pode registrar workers e enfileirar tarefas, mas não consegue produzir vídeos sozinho.
## Diagnóstico em runtime GPU

No notebook Kaggle, selecione um acelerador GPU e execute:

```bash
python -m pip install -r requirements-gpu-worker.txt
python gpu_runtime_check.py
```

O diagnóstico é local e não publica uma porta. Revise o nome da GPU e a VRAM antes de tentar baixar os pesos.

## Contrato do worker

O runtime GPU precisa enviar heartbeat a cada 30 segundos. O servidor considera o worker offline após 90 segundos sem heartbeat. O token fica somente em variável de ambiente no Render e no runtime GPU; nunca deve ser commitado.

Exemplo de heartbeat:

```json
{
  "worker_id": "kaggle-t4-01",
  "provider": "kaggle",
  "device_name": "NVIDIA T4",
  "vram_gb": 16,
  "slots": 1,
  "capabilities": ["wan2.2-ti2v"]
}
```

O worker chama `/claim` quando tem capacidade e envia o MP4 em Base64 para `/finish` quando conclui. Se cair, o lease expira e outro worker pode recuperar a tarefa. A autenticação usa o cabeçalho `X-Alex-GPU-Token`.

## Próximas etapas obrigatórias

1. Criar o cliente de worker executável e integrar inferência Wan 2.2 TI2V-5B, com offload e verificação real de VRAM.
2. Integrar o Character Studio à fila, com polling, progresso, cancelamento e erros explícitos.
3. Migrar a entrega dos arquivos para armazenamento privado com expiração e limites; hoje a fila guarda MP4 no PostgreSQL com limite de 32 MB.
4. Adicionar testes automatizados de autorização, concorrência, lease, retomada, heartbeat expirado e payloads grandes.
5. Testar em GPU real, reinício do runtime, perda de conexão, timeout e permissões.
6. Só depois avaliar merge e deploy, mediante autorização específica.

## Referências

- Wan 2.2: https://github.com/Wan-Video/Wan2.2
- Kaggle Notebooks: https://www.kaggle.com/docs/notebooks
- Google Colab FAQ: https://research.google.com/colaboratory/faq.html


## Limites operacionais atuais

- O endpoint de criação de tarefas é autenticado e sujeito ao rate limit administrativo existente.
- A fila é persistente no PostgreSQL. O vídeo final é guardado como BYTEA no banco, limitado a 32 MB por tarefa nesta fase; mover para object storage privado é requisito antes de uso intensivo.
- O registro do worker não executa inferência. É necessário um runtime GPU compatível e um adaptador de modelo para consumir a fila.
- A interface atual do Character Studio ainda usa o fluxo de vídeo existente; a nova fila GPU ainda não foi ligada aos controles visuais.
