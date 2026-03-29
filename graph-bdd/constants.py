"""Shared KG schema constants for the Causa Sabag Montiel knowledge graph."""

from typing import Literal

# ── Entity types relevant to the criminal trial ──
ENTITIES = Literal[
    "PERSONA",          # witnesses, defendants, judges, lawyers, prosecutors
    "ORGANIZACION",     # political parties, security forces, media, institutions
    "LUGAR",            # locations mentioned in testimony
    "EVENTO",           # events: assassination attempt, meetings, etc.
    "EVIDENCIA",        # physical evidence, weapons, phones, documents
    "TESTIMONIO",       # testimony / declaration reference
    "CARGO",            # role/position (judge, fiscal, abogado defensor, etc.)
    "DELITO",           # crimes charged
    "AUDIENCIA",        # trial hearing sessions
    "COMUNICACION",     # messages, calls, social media posts
    "ALIAS",            # nicknames, aliases, code names
]

# ── Relation types ──
RELATIONS = Literal[
    "DECLARO_EN",       # person testified in hearing
    "ACUSADO_DE",       # person accused of crime
    "PARTICIPO_EN",     # person participated in event
    "PERTENECE_A",      # person belongs to organization
    "UBICADO_EN",       # entity located at place
    "OCURRIO_EN",        # event occurred at place
    "TIENE_CARGO",      # person holds position
    "PRESENTO",         # person presented evidence
    "COMUNICO_CON",     # person communicated with person
    "IDENTIFICADO_CON", # entity identified with (alias, phone number, etc.)
    "DEFIENDE_A",       # lawyer defends defendant
    "INCAUTO",          # seizure of evidence
    "VINCULADO_A",      # person linked to evidence/event
    "CONTRADICE_A",     # testimony contradicts another testimony
    "CORROBORA_A",     # testimony corroborates another testimony
    "CONOCIDO_COMO",     # alias or nickname
]

# ── Relation properties ──
RELATION_PROPS = [
    ("justificacion", "Breve justificación textual. SOLO para relaciones CONTRADICE_A y CORROBORA_A. Para otras relaciones dejar vacío."),
    ("hearing_date", "Fecha de la audiencia a la que se refiere la relación, en formato YYYY-MM-DD."),
    ("youtube_url", "URL de YouTube de la audiencia a la que se refiere la relación."),
]

# ── Validation schema: which relations are valid per entity type ──
VALIDATION_SCHEMA = {
    "PERSONA": [
        "DECLARO_EN", "ACUSADO_DE", "PARTICIPO_EN", "PERTENECE_A",
        "UBICADO_EN", "TIENE_CARGO",
        "PRESENTO", "COMUNICO_CON", "IDENTIFICADO_CON",
        "DEFIENDE_A", "VINCULADO_A", "CONTRADICE_A", "CORROBORA_A", "CONOCIDO_COMO",
    ],
    "ALIAS": [
        "CONOCIDO_COMO", "IDENTIFICADO_CON",
    ],
    "ORGANIZACION": [
        "PERTENECE_A", "UBICADO_EN", 
    ],
    "LUGAR": [
        "UBICADO_EN", 
    ],
    "EVENTO": [
        "PARTICIPO_EN", "UBICADO_EN", "OCURRIO_EN",
    ],
    "EVIDENCIA": [
        "PRESENTO", "IDENTIFICADO_CON", "INCAUTO",
        "VINCULADO_A", "CONTRADICE_A", "CORROBORA_A",
    ],
    "TESTIMONIO": [
        "DECLARO_EN", "CONTRADICE_A", "CORROBORA_A",
    ],
    "CARGO": [
        "TIENE_CARGO", "PERTENECE_A", 
    ],
    "DELITO": [
        "ACUSADO_DE", 
    ],
    "AUDIENCIA": [
        "DECLARO_EN", "UBICADO_EN", 
    ],
    "COMUNICACION": [
        "COMUNICO_CON", 
        "IDENTIFICADO_CON", "VINCULADO_A",
    ],
}

# ── Extraction prompt ──
EXTRACT_PROMPT_TEMPLATE = (
    "Sos un experto en derecho penal argentino y en análisis de juicios orales. "
    "Estás procesando transcripciones del juicio oral de la Causa Sabag Montiel "
    "(atentado contra Cristina Fernández de Kirchner, 1 de septiembre de 2022), "
    "que se lleva adelante en el Tribunal Oral en lo Criminal Federal N°6.\n\n"
    "Extraé entidades y relaciones del siguiente fragmento de transcripción.\n\n"
    "Prestá especial atención a:\n"
    "- Nombres de testigos, imputados (Fernando Sabag Montiel, Brenda Uliarte, "
    "Nicolás Carrizo), jueces, fiscales y abogados\n"
    "- Organizaciones mencionadas (Revolución Federal, La Cámpora, etc.)\n"
    "- Evidencia física (arma Bersa calibre .32, teléfonos celulares, mensajes)\n"
    "- Lugares relevantes (Juncal y Uruguay, Recoleta, etc.)\n"
    "- Eventos clave (el atentado, detenciones, allanamientos)\n"
    "- Comunicaciones (mensajes de WhatsApp, Telegram, publicaciones en redes)\n"
    "- Cargos y delitos mencionados\n"
    "- Para relaciones CONTRADICE_A y CORROBORA_A, incluí siempre una propiedad "
    "'justificacion' explicando brevemente por qué se contradice o corrobora.\n\n"
    "---\n\n"
    "{text}"
)
