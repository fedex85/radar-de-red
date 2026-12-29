"""Lector de robots.txt según RFC 9309, con comodines.

`urllib.robotparser` no entiende `*` ni `$` y corta el grupo en las líneas en blanco, así que daba
por permitidas URL que el sitio prohíbe (el BOPA usa las dos cosas).
"""

import re
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit


@dataclass(frozen=True)
class _Rule:
    allow: bool
    length: int
    pattern: re.Pattern[str]


def _compile(path: str) -> re.Pattern[str]:
    anchored = path.endswith("$")
    parts = unquote(path.removesuffix("$")).split("*")
    return re.compile(".*".join(re.escape(part) for part in parts) + (r"\Z" if anchored else ""))


class RobotsRules:
    def __init__(self, text: str, user_agent: str) -> None:
        self._rules = self._select(text, user_agent.split("/")[0].strip().lower())

    @staticmethod
    def _select(text: str, agent: str) -> list[_Rule]:
        groups: dict[str, list[_Rule]] = {}
        current: list[str] = []
        reading_agents = False
        for line in text.lstrip("\ufeff").splitlines():
            field, separator, value = line.split("#", 1)[0].partition(":")
            field, value = field.strip().lower(), value.strip()
            if not separator:
                continue
            if field == "user-agent":
                current = [*current, value.lower()] if reading_agents else [value.lower()]
                reading_agents = True
                for name in current:
                    groups.setdefault(name, [])
            elif field in {"allow", "disallow"}:
                reading_agents = False
                if value:  # "Disallow:" vacío no prohíbe nada
                    rule = _Rule(field == "allow", len(value), _compile(value))
                    for name in current:
                        groups[name].append(rule)
        return groups.get(agent, groups.get("*", []))

    def is_allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        target = unquote((parts.path or "/") + (f"?{parts.query}" if parts.query else ""))
        # Gana la regla más larga; a igualdad, la que permite.
        matches = [(r.length, r.allow) for r in self._rules if r.pattern.match(target)]
        return max(matches)[1] if matches else True
