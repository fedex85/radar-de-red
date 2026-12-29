"""Convierte el resumen en asunto, texto y HTML.

El HTML usa tablas y estilos en línea porque muchos clientes de correo ignoran lo demás. Los datos
vienen de fuentes externas: todo se escapa y solo se enlaza a direcciones https.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from html import escape
from zoneinfo import ZoneInfo

from app.classification.taxonomy import CATEGORY_LABELS, TECHNOLOGY_LABELS
from app.digest.build import CapacityChange, DigestContent, ProjectNews

TIMEZONE = ZoneInfo("Europe/Madrid")
MAX_ROWS = 15  # por sección; el resto se resume en una línea
_MONTHS = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
_SOURCES = {"boe": "BOE", "bopa": "BOPA"}
_NOTE = (
    "Datos extraídos con IA a partir de boletines oficiales: el texto válido es el del boletín. "
    "La capacidad es orientativa y cada solicitud requiere un estudio del gestor."
)


@dataclass(frozen=True)
class RenderedDigest:
    subject: str
    text: str
    html: str


def _date(value: date) -> str:
    return f"{value.day} {_MONTHS[value.month - 1]} {value.year}"


def _number(value: float) -> str:
    return f"{value:,.1f}".removesuffix(".0").translate(str.maketrans(",.", ".,"))


def _plural(count: int, singular: str, plural: str) -> str:
    return f"{count} {singular if count == 1 else plural}"


def _project_lines(news: ProjectNews) -> tuple[str, str, str]:
    """Título, datos y trámite."""
    title = news.name + (f", {_number(news.megawatts)} MW" if news.megawatts else "")
    technology = TECHNOLOGY_LABELS.get(news.technology or "")
    facts = ". ".join(part for part in (technology, news.place, news.promoter) if part)
    source = _SOURCES.get(news.source, news.source.upper())
    step = f"{CATEGORY_LABELS.get(news.stage, news.stage)}, {source} del {_date(news.published_on)}"
    return title, facts, step


def _change_line(change: CapacityChange) -> str:
    if change.after_mw > 0:
        return f"{change.place}: {_number(change.after_mw)} MW disponibles (antes, ninguno)"
    return f"{change.place}: sin capacidad (antes, {_number(change.before_mw)} MW)"


def _subject(content: DigestContent) -> str:
    changes = len(content.released) + len(content.exhausted)
    parts = [
        _plural(len(content.new_projects), "proyecto nuevo", "proyectos nuevos")
        if content.new_projects
        else "",
        _plural(len(content.progress), "trámite", "trámites") if content.progress else "",
        _plural(changes, "cambio de capacidad", "cambios de capacidad") if changes else "",
    ]
    return "Radar de Red: " + (", ".join(part for part in parts if part) or "sin novedades")


def _html_project(news: ProjectNews) -> str:
    title, facts, step = (escape(part) for part in _project_lines(news))
    if news.url.startswith("https://"):
        step = f'<a href="{escape(news.url)}" style="color:#1a5fa8">{step}</a>'
    review = (
        '<br><span style="color:#8a5a00">Clasificación pendiente de revisión</span>'
        if news.needs_review
        else ""
    )
    return f'<strong style="font-size:16px">{title}</strong><br>{facts}<br>{step}{review}'


def _html_section(title: str, rows: Sequence[str], total: int) -> str:
    if not rows:
        return ""
    cells = "".join(
        '<tr><td style="padding:12px 0;border-bottom:1px solid #d5dfea;font-size:14px;'
        f'line-height:1.5;color:#1c2f45">{row}</td></tr>'
        for row in rows
    )
    more = (
        f'<tr><td style="padding:12px 0;font-size:14px;color:#51657c">Y {total - len(rows)} más '
        "en el panel.</td></tr>"
        if total > len(rows)
        else ""
    )
    return (
        f'<h2 style="margin:28px 0 4px;font-size:18px;color:#12355b">{escape(title)}</h2>'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0">'
        f"{cells}{more}</table>"
    )


def render_digest(content: DigestContent, *, panel_url: str | None = None) -> RenderedDigest:
    subject = _subject(content)
    since, until = (v.astimezone(TIMEZONE).date() for v in (content.since, content.until))
    period = _date(until) if since == until else f"Del {_date(since)} al {_date(until)}"

    projects = [
        ("Proyectos nuevos", content.new_projects),
        ("Trámites que avanzan", content.progress),
    ]
    changes = [
        ("Subestaciones que recuperan capacidad", content.released),
        ("Subestaciones que se quedan sin capacidad", content.exhausted),
    ]

    lines = [subject, period]
    html_sections = []
    for title, news in projects:
        if news:
            lines += ["", title.upper()]
            for item in news[:MAX_ROWS]:
                head, facts, step = _project_lines(item)
                lines += [f"- {head}", *(f"  {part}" for part in (facts, step, item.url) if part)]
            if len(news) > MAX_ROWS:
                lines.append(f"  Y {len(news) - MAX_ROWS} más en el panel.")
        html_sections.append(
            _html_section(title, [_html_project(item) for item in news[:MAX_ROWS]], len(news))
        )
    for title, items in changes:
        if items:
            lines += ["", title.upper(), *(f"- {_change_line(c)}" for c in items[:MAX_ROWS])]
            if len(items) > MAX_ROWS:
                lines.append(f"  Y {len(items) - MAX_ROWS} más en el panel.")
        html_sections.append(
            _html_section(title, [escape(_change_line(c)) for c in items[:MAX_ROWS]], len(items))
        )
    if content.is_empty:
        lines += ["", "No hay novedades en este periodo."]
        html_sections.append("<p>No hay novedades en este periodo.</p>")

    button = ""
    if panel_url and panel_url.startswith(("https://", "http://")):
        lines += ["", f"Abrir el panel: {panel_url}"]
        button = (
            f'<p style="margin:28px 0 0"><a href="{escape(panel_url)}" style="display:inline-block;'
            "padding:10px 18px;background:#12355b;color:#ffffff;text-decoration:none;"
            'border-radius:4px;font-size:15px">Abrir el panel</a></p>'
        )
    lines += ["", _NOTE]

    html = (
        f'<!doctype html><html lang="es"><head><meta charset="utf-8"><title>{escape(subject)}'
        '</title></head><body style="margin:0;background:#e9eff5;font-family:Arial,sans-serif">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
        '<td align="center" style="padding:24px 12px"><table role="presentation" width="600" '
        'cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;background:#ffffff">'
        '<tr><td style="padding:24px 28px;background:#12355b;color:#ffffff">'
        '<div style="font-size:26px;font-weight:bold">Radar de Red</div>'
        f'<div style="margin-top:4px;font-size:14px;color:#c9dbee">{escape(period)}</div></td></tr>'
        f'<tr><td style="padding:0 28px 28px">{"".join(html_sections)}{button}'
        f'<p style="margin:28px 0 0;font-size:12px;line-height:1.5;color:#51657c">{_NOTE}</p>'
        "</td></tr></table></td></tr></table></body></html>"
    )
    return RenderedDigest(subject, "\n".join(lines) + "\n", html)
