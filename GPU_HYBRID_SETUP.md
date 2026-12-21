# ALEX CORE: infraestrutura híbrida de GPU (zero custo)

## Estado real

A infraestrutura de fila, API, interface e cliente de worker está implementada em código. **Ainda não há uma GPU conectada nem inferência validada em hardware real.** Para começar a gerar vídeos, é necessário configurar o mesmo segredo `ALEX_GPU_WORKER_TOKEN` no Render e no runtime GPU e iniciar uma sessão GPU com `gpu_worker.py`.

O servidor Render permanece como plano de controle. O worker externo executa os modelos; o serviço web não provisiona nem paga GPUs.

## Arquitetura

1. **Render:** autenticação administrativa, fila PostgreSQL, histórico e entrega de MP4.
2. **GPU Pool:** cadastro de workers por heartbeat, slots e balanceamento por carga.
3. **Worker externo:** consulta a fila, renova o lease durante inferência, executa Diffusers e devolve o MP4.
4. **Sem GPU:** tarefas ficam salvas como `queued`; não há compra de créditos nem fallback pago.
5. **Falha do worker:** o lease expira e outra sessão ativa pode recuperar a tarefa.

## Modelos selecionados por VRAM

- **Wan 2.1 T2V 1.3B:** seleção automática a partir de aproximadamente 9 GB de VRAM, saída 480p. A página oficial informa 8,19 GB como referência de VRAM e recomenda 480p para maior estabilidade. [Modelo oficial Wan 2.1](https://huggingface.co/Wan-AI/Wan2.1-T2V-1.3B-Diffusers).
- **Wan 2.2 TI2V 5B:** seleção automática a partir de 24 GB de VRAM. O modelo oficial descreve execução single-GPU em classe RTX 4090/24 GB. Uma GPU gratuita T4 de 16 GB não deve ser considerada compatível com esse modelo. [Modelo oficial Wan 2.2](https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B-Diffusers).

O worker escolhe o modelo pela VRAM, ou aceita `ALEX_GPU_MODEL=wan21` / `wan22`. O modo padrão é `auto`. Isso não garante que todo provedor gratuito disponibilize GPU; disponibilidade e tempo de sessão continuam variáveis.

## Preparar um runtime GPU externo

O proprietário inicia uma sessão GPU no provedor escolhido (por exemplo, Kaggle ou Colab), clona este repositório e instala as dependências isoladas do worker:

```bash
git clone https://github.com/simithalex10-png/Alex-core.git
cd Alex-core
pip install -r requirements-gpu-worker.txt
python gpu_runtime_check.py
```

Configure estas variáveis **como segredos do runtime**, sem colocá-las no código ou no Git:

```bash
export ALEX_GPU_SERVER_URL=https://alex-core-ve51.onrender.com
export ALEX_GPU_WORKER_TOKEN='mesmo-token-secreto-configurado-no-Render'
export ALEX_GPU_PROVIDER=kaggle
export ALEX_GPU_MODEL=auto
python gpu_worker.py
```

O token precisa ser configurado manualmente no serviço Render como `ALEX_GPU_WORKER_TOKEN` e no ambiente GPU. Nenhum token foi criado, salvo ou enviado pelo repositório. Não publique o token em notebook compartilhado, logs, prints ou commits.

## Operação do worker

- Envia heartbeat a cada 30 segundos; o servidor expira workers após 90 segundos sem heartbeat.
- Busca tarefas disponíveis e executa uma por slot.
- Renova o lease de 5 minutos enquanto gera o vídeo, evitando que uma tarefa longa seja entregue a outro worker.
- Produz MP4 em 480p, 16 fps, com 4, 5 ou 6 segundos e proporção 16:9 ou 9:16.
- Envia o resultado ao servidor; o MP4 é validado e armazenado no PostgreSQL até 32 MB.
- Em caso de falha, registra o erro; se a conexão cair, o lease permite recuperação após expiração.

## Endpoints

### Administrativos (sessão do proprietário)
- `GET /api/creative/gpu/pool`
- `GET /api/creative/gpu/jobs`
- `GET /api/creative/gpu/jobs?id=...`
- `GET /api/creative/gpu/jobs/download?id=...`
- `POST /api/creative/gpu/jobs`

### Worker (cabeçalho `X-Alex-GPU-Token`)
- `POST /api/creative/gpu/worker/heartbeat`
- `POST /api/creative/gpu/worker/claim`
- `POST /api/creative/gpu/worker/finish`

## Limitações e itens pendentes

- Nenhum provedor gratuito garante GPU, disponibilidade contínua ou sessões 24/7.
- Wan 2.2 5B não cabe com segurança em uma GPU T4 de 16 GB; nesses casos o worker seleciona Wan 2.1 1.3B.
- O worker foi validado por testes de lógica e sintaxe, **não foi executado em uma GPU real nesta implementação**.
- A configuração do segredo no Render e no runtime externo ainda depende do proprietário.
- O Character Studio consulta a tarefa manualmente; polling automático, progresso por etapa e cancelamento ainda não estão implementados.
- O MP4 é armazenado como BYTEA no PostgreSQL com limite de 32 MB. Para uso intenso, migrar para object storage privado com expiração.
- A fila de vídeo é text-to-video nesta fase; image-to-video ainda não está conectado ao worker.

## Referências

- [Wan 2.1 T2V 1.3B: modelo e requisitos](https://huggingface.co/Wan-AI/Wan2.1-T2V-1.3B-Diffusers)
- [Wan 2.2 TI2V 5B: modelo e requisitos](https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B-Diffusers)
- [Diffusers: API Wan](https://huggingface.co/docs/diffusers/main/en/api/pipelines/wan)
- [Diffusers: export_to_video](https://huggingface.co/docs/diffusers/en/api/utilities)
- [Kaggle Notebooks](https://www.kaggle.com/docs/notebooks)
- [Google Colab FAQ](https://research.google.com/colaboratory/faq.html)
