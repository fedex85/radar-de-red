"""Taxonomía cerrada. Si cambia, hay que subir PROMPT_VERSION y crear una migración."""

from enum import StrEnum


class Category(StrEnum):
    INFORMACION_PUBLICA = "informacion_publica"
    AUTORIZACION_ADMINISTRATIVA_PREVIA = "autorizacion_administrativa_previa"
    AUTORIZACION_CONSTRUCCION = "autorizacion_construccion"
    DECLARACION_UTILIDAD_PUBLICA = "declaracion_utilidad_publica"
    EVALUACION_AMBIENTAL = "evaluacion_ambiental"
    CONCURSO_CAPACIDAD = "concurso_capacidad"
    OTRO_ENERGIA = "otro_energia"
    NO_RELEVANTE = "no_relevante"


class Technology(StrEnum):
    FOTOVOLTAICA = "fotovoltaica"
    EOLICA = "eolica"
    ALMACENAMIENTO = "almacenamiento"
    HIBRIDA = "hibrida"
    HIDROGENO = "hidrogeno"
    LINEA_SUBESTACION = "linea_subestacion"
    OTRA = "otra"


CATEGORY_DESCRIPTIONS: dict[Category, str] = {
    Category.INFORMACION_PUBLICA: (
        "Se somete a información pública una solicitud (de autorización, de utilidad pública, "
        "de impacto ambiental...). Tiene prioridad: si el anuncio abre un plazo de información "
        "pública, es esta categoría aunque mencione otros trámites."
    ),
    Category.AUTORIZACION_ADMINISTRATIVA_PREVIA: (
        "Resolución que otorga la autorización administrativa previa (AAP) de una instalación."
    ),
    Category.AUTORIZACION_CONSTRUCCION: (
        "Resolución que otorga la autorización administrativa de construcción (AAC), sola o "
        "junto con la previa."
    ),
    Category.DECLARACION_UTILIDAD_PUBLICA: (
        "Resolución que declara la utilidad pública de una instalación (expropiaciones)."
    ),
    Category.EVALUACION_AMBIENTAL: (
        "Declaración o informe de impacto ambiental, o su tramitación cuando es el objeto "
        "principal del anuncio."
    ),
    Category.CONCURSO_CAPACIDAD: (
        "Concursos o reservas de capacidad de acceso a la red (nudos de transición justa, "
        "concursos de capacidad)."
    ),
    Category.OTRO_ENERGIA: (
        "Relacionado con el sector eléctrico o energético pero sin ser un proyecto concreto: "
        "normativa, precios, procedimientos de operación, retribuciones..."
    ),
    Category.NO_RELEVANTE: "No tiene que ver con proyectos ni con el sector energético.",
}

TECHNOLOGY_DESCRIPTIONS: dict[Technology, str] = {
    Technology.FOTOVOLTAICA: "Planta solar fotovoltaica.",
    Technology.EOLICA: "Parque eólico.",
    Technology.ALMACENAMIENTO: "Baterías u otro almacenamiento independiente.",
    Technology.HIBRIDA: "Combinación de tecnologías (p. ej. fotovoltaica + baterías).",
    Technology.HIDROGENO: "Hidrógeno o electrolizadores.",
    Technology.LINEA_SUBESTACION: "Solo infraestructura de red: líneas, subestaciones, CT.",
    Technology.OTRA: "Cualquier otra, o no aplica.",
}

# Nombres para personas (los mismos que usa el panel).
CATEGORY_LABELS: dict[str, str] = {
    Category.INFORMACION_PUBLICA: "Información pública",
    Category.AUTORIZACION_ADMINISTRATIVA_PREVIA: "Autorización previa",
    Category.AUTORIZACION_CONSTRUCCION: "Autorización de construcción",
    Category.DECLARACION_UTILIDAD_PUBLICA: "Utilidad pública",
    Category.EVALUACION_AMBIENTAL: "Evaluación ambiental",
    Category.CONCURSO_CAPACIDAD: "Concurso de capacidad",
    Category.OTRO_ENERGIA: "Otro del sector",
    Category.NO_RELEVANTE: "No relevante",
}
TECHNOLOGY_LABELS: dict[str, str] = {
    Technology.FOTOVOLTAICA: "Fotovoltaica",
    Technology.EOLICA: "Eólica",
    Technology.ALMACENAMIENTO: "Almacenamiento",
    Technology.HIBRIDA: "Híbrida",
    Technology.HIDROGENO: "Hidrógeno",
    Technology.LINEA_SUBESTACION: "Línea o subestación",
}
