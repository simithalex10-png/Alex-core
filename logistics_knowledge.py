"""Conhecimento operacional de logística para a Frieren e o ALEX CORE.

Material de referência geral. Procedimentos internos, limites de segurança e regras
locais do site sempre prevalecem; o módulo não inventa políticas específicas.
"""
import re

TOPICS = {
    "recebimento": """RECEBIMENTO E INBOUND
- Conferir agendamento, documentação, identificação do veículo/carga e condições de segurança antes da descarga.
- Validar quantidade, SKU, unidade de medida, lote/validade quando aplicável, integridade da embalagem e divergências contra ASN/nota/ordem.
- Segregar avarias, excesso, falta, item divergente e suspeita de violação; registrar evidência rastreável e abrir tratativa conforme SOP.
- Evitar misturar produto sem identificação ou liberar divergência sem autorização. Preservar cadeia de custódia e rastreabilidade.
- Indicadores: docas/veículos atendidos, tempo de ciclo, produtividade por hora, acuracidade do recebimento, divergência e avaria por origem.""",
    "armazenagem": """ARMAZENAGEM, ENDEREÇAMENTO E SLOTting
- Manter correspondência entre SKU, unidade logística, endereço físico e registro no WMS.
- Aplicar regras de compatibilidade, capacidade, peso, dimensões, empilhamento, risco, temperatura e segregação.
- Slotting considera giro, afinidade, dimensões, peso, ergonomia, frequência de acesso e distância percorrida; revisar com dados reais.
- FIFO/FEFO devem ser aplicados quando a categoria e a política exigirem; não confundir FIFO com FEFO.
- Evitar endereço bloqueado, sobrecarga, mistura não permitida e estoque sem leitura/confirmacão sistêmica.
- Indicadores: ocupação cúbica, utilização de posições, acuracidade de localização, tempo putaway, deslocamento e produtividade.""",
    "picking": """PICKING E SEPARAÇÃO
- Confirmar onda/tarefa, SKU, endereço, quantidade, unidade de medida e identificação da caixa/tote.
- Usar leitura de código de barras e confirmação no WMS; tratar divergência de endereço, falta, sobra e produto danificado sem improvisar.
- Estratégias: discrete, batch, cluster, zone e wave picking; selecionar conforme perfil de pedido, layout, volume e capacidade.
- Reduzir caminhada com slotting e roteirização, sem sacrificar segurança, acuracidade ou ergonomia.
- Indicadores: linhas e unidades por hora, pick accuracy, short pick, erro por milhão, tempo de ciclo e distância.""",
    "packing": """PACKING, EMBALAGEM E CUBAGEM
- Validar itens, quantidades, condição, pedido e restrições antes de fechar o pacote.
- Selecionar embalagem que proteja o produto e evite volume ocioso, excesso de material ou compressão inadequada.
- Conferir etiqueta, código de rastreio, destino, serviço e integridade do fechamento.
- Cubagem mede dimensões externas da embalagem e pode determinar peso dimensional/faturável conforme regra do transportador.
- Cubscan: garantir calibração, superfície adequada, pacote corretamente posicionado, leitura estável e unidade de medida correta; investigar divergências entre dimensões medidas e cadastro.
- Indicadores: tempo por pacote, reembalagem, dano, erro de conteúdo, consumo de material e divergência de peso/dimensão.""",
    "expedicao": """EXPEDIÇÃO, SORTATION E OUTBOUND
- Conferir rota, transportadora, serviço, destino, janela, manifesto e associação correta entre pacote e carga.
- Segregar por rota/serviço com identificação legível e confirmação sistêmica; evitar pacote órfão, leitura duplicada ou mistura de destinos.
- Validar quantidade carregada contra manifesto e registrar exceções, lacres e transferência de responsabilidade.
- Indicadores: dock-to-stock inverso, cutoff compliance, despacho no prazo, pacotes por hora, erro de sort e perda/extravio.""",
    "inventario": """INVENTÁRIO E ACURACIDADE
- Distinguir acuracidade por SKU, endereço, unidade e valor; definir denominador e tolerância antes de calcular.
- Contagem cíclica baseada em risco, giro, valor, histórico de divergência e criticidade.
- Investigar causa raiz: transação não confirmada, unidade de medida, endereço incorreto, dano, perda, duplicidade, processo ou integração.
- Ajustes devem ter evidência, motivo, aprovação e trilha de auditoria; nunca ajustar para apenas fazer o sistema coincidir.
- Indicadores: inventory record accuracy, shrinkage, variância absoluta, taxa de recontagem e aging de divergências.""",
    "qualidade": """QUALIDADE OPERACIONAL, AUDITORIA E MELHORIA
- Definir padrão, amostra, critério de aprovação, evidência, responsável e plano de reação antes da auditoria.
- Separar defeito, sintoma e causa raiz. Usar 5 Porquês, Ishikawa, Pareto, PDCA e A3 conforme complexidade.
- Classificar criticidade por impacto no cliente, segurança, compliance, custo e recorrência.
- Contenção imediata não substitui ação corretiva; validar eficácia após implementação.
- Calcular taxa com numerador, denominador, período e população explícitos. Não comparar indicadores com bases diferentes.
- Registrar treinamento, reciclagem, auditoria, plano de ação, prazo, dono e evidência de fechamento.""",
    "seguranca": """SEGURANÇA, ERGONOMIA E 5S
- Segurança vem antes de produtividade. Respeitar circulação, pedestres, equipamentos móveis, limites de carga, EPIs e bloqueios definidos pelo site.
- Não recomendar intervenção em equipamento, trabalho em altura, eletricidade ou área restrita sem pessoa autorizada e procedimento local.
- Ergonomia considera alcance, repetição, postura, peso, altura e pausas; reportar condição insegura e quase acidente.
- 5S: utilização, ordenação, limpeza, padronização e disciplina; manter identificação e rotas desobstruídas.""",
    "gestao": """GESTÃO DE OPERAÇÃO, CAPACIDADE E INDICADORES
- Produtividade = unidades/linhas/pedidos processados divididos por horas efetivas, com definição consistente de hora e população.
- SLA mede cumprimento de prazo; lead time mede tempo decorrido; cycle time mede duração de uma etapa. Não tratar como sinônimos.
- Capacidade deve considerar gargalo, mix, variabilidade, disponibilidade, pausas, curva de aprendizagem e retrabalho.
- Balancear fluxo entre processos para evitar excesso de WIP, fila e sobrecarga de uma estação.
- Ao recomendar meta, explicitar baseline, período, amostra, restrições e trade-offs de qualidade/segurança.""",
    "sistemas": """WMS, TMS, ERP, DADOS E AUTOMAÇÃO
- WMS controla estoque, endereços, tarefas e movimentos; TMS apoia planejamento e execução de transporte; ERP integra processos empresariais.
- Distinguir dado mestre (SKU, unidade, dimensão, peso, endereço) de transação (recebimento, movimento, picking, expedição).
- Integrações precisam de identificador idempotente, validação, tratamento de falha, reconciliação e trilha de auditoria.
- Automação deve ter fallback operacional, monitoramento, controle de acesso e procedimento de contingência.
- Não presumir que um sistema ou tela executou uma operação sem confirmação de retorno.""",
    "reversa": """LOGÍSTICA REVERSA E DEVOLUÇÕES
- Identificar pedido, motivo, condição, integridade, acessórios, lote e elegibilidade conforme política vigente.
- Classificar para reintegração, reembalagem, reparo, quarentena, descarte autorizado ou retorno ao fornecedor.
- Manter rastreabilidade, evidência fotográfica quando permitida, segregação e atualização sistêmica.
- Indicadores: taxa de devolução, tempo de triagem, recuperação de valor, motivo por SKU/origem e reincidência.""",
    "treinamento": """TREINAMENTO, ONBOARDING E PADRONIZAÇÃO
- Quebrar tarefa em objetivo, pré-requisitos, riscos, sequência padrão, pontos críticos, confirmação sistêmica e critérios de qualidade.
- Demonstrar, permitir prática acompanhada, observar execução e validar competência com checklist objetivo.
- Usar instrução visual atualizada e linguagem simples; registrar versão, instrutor, data e reciclagem.
- Não ensinar atalhos que burlem leitura, conferência, segurança ou controles do WMS."""
}

ALIASES = {
    "recebimento": ("recebimento", "inbound", "doca", "descarga", "asn"),
    "armazenagem": ("armazenagem", "putaway", "slotting", "endereçamento", "endereco", "estoque", "posição", "posicao"),
    "picking": ("picking", "separação", "separacao", "onda", "short pick", "coleta"),
    "packing": ("packing", "embalagem", "cubscan", "cubagem", "peso dimensional", "reembalagem"),
    "expedicao": ("expedição", "expedicao", "outbound", "sortation", "manifesto", "transportadora"),
    "inventario": ("inventário", "inventario", "acuracidade", "contagem cíclica", "contagem ciclica", "divergência", "divergencia"),
    "qualidade": ("qualidade", "auditoria", "pareto", "pdca", "causa raiz", "5 porquês", "ishikawa", "defeito"),
    "seguranca": ("segurança", "seguranca", "ergonomia", "5s", "epi", "acidente", "quase acidente"),
    "gestao": ("produtividade", "sla", "lead time", "cycle time", "capacidade", "gargalo", "indicador", "kpi", "wip"),
    "sistemas": ("wms", "tms", "erp", "automação", "automacao", "integração", "integracao", "dados mestre"),
    "reversa": ("logística reversa", "logistica reversa", "devolução", "devolucao", "triagem"),
    "treinamento": ("treinamento", "onboarding", "reciclagem", "checklist", "instrução de trabalho", "instrucao de trabalho"),
}

def build_logistics_context(question):
    """Return only relevant domain notes to keep unrelated conversations lean."""
    query = re.sub(r"\s+", " ", str(question or "").casefold()).strip()
    if not query:
        return ""
    selected = []
    for topic, aliases in ALIASES.items():
        if any(alias in query for alias in aliases):
            selected.append(topic)
    if not selected:
        return ""
    blocks = ["REFERÊNCIA TÉCNICA DE LOGÍSTICA E OPERAÇÕES\n"
              "Use estes princípios como conhecimento geral. Procedimentos oficiais, legislação aplicável, "
              "instruções de segurança e SOPs do local prevalecem. Não invente regras internas, metas ou "
              "limites; quando faltarem dados, peça a informação necessária. Diferencie hipótese de fato."]
    blocks.extend(TOPICS[topic] for topic in selected)
    return "\n\n".join(blocks)
