"""Prompts e limites de domínio para o núcleo criativo."""
DOMAINS = {
    "general": "Criação original de textos, conceitos, personagens e mundos fictícios.",
    "adult_private": "Conteúdo adulto ficcional consensual somente entre adultos, incluindo erotismo e nudez artística quando permitido pelo provedor e pela lei.",
}


def build_creative_context(domain="general"):
    if domain not in DOMAINS:
        raise ValueError("Domínio criativo desconhecido.")
    return DOMAINS[domain] + " Não sexualize menores, não inclua coerção ou exploração e respeite as capacidades do provedor."
