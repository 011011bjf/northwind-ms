"""Detecta copias desviadas de los módulos que los servicios comparten por copia.

El Principio I prohíbe importar código de un servicio en otro, así que `cache`, `errors`,
`security`, `db`, `concurrency`, `health`, el analizador de `seed` y los archivos de contenedor
existen en cada servicio como copias. Este chequeo compara las copias, ignorando el nombre del
servicio, y falla si una se desvía de las demás: un arreglo aplicado en un servicio y olvidado en
otro queda a la vista en lugar de pasar inadvertido.

Uso (desde la raíz del repositorio):  python tools/check_shared_modules.py
Código de salida: 0 si no hay desviaciones, 1 si las hay, 2 si no se encuentra ningún servicio.
Solo usa la biblioteca estándar.
"""

import difflib
import re
import sys
from pathlib import Path

SERVICES = ("catalog", "customers", "orders")

# Archivos que deben ser iguales en todos los servicios que los tienen.
SHARED_FILES = (
    "app/cache.py",
    "app/errors.py",
    "app/security.py",
    "app/db.py",
    "app/concurrency.py",
    "app/routers/health.py",
    "alembic/env.py",
    "alembic.ini",
    "alembic/script.py.mako",
    "Dockerfile",
    ".dockerignore",
)

# Diferencias legítimas: bloques que un servicio añade y los demás no tienen.
# Se eliminan antes de comparar. Hay que justificar cada entrada.
ALLOWED_EXTRAS: dict[str, tuple[re.Pattern[str], ...]] = {
    # `orders` es el único servicio que depende de otros, y devuelve su propio 503.
    "app/errors.py": (re.compile(r"def dependency_unavailable\(.*?\n\n\n", re.DOTALL),),
}

SEED_FILE = "app/seed.py"
SEED_START = "def _skip_whitespace"
SEED_END = re.compile(r"\n\n\ndef (?!_skip_whitespace|_read_string|_read_scalar|_read_values)")

_SERVICE_NAMES = re.compile(r"catalog|customers|orders", re.IGNORECASE)
_REQUIREMENT_IDS = re.compile(r"\bFR-\d+\b")


def normalize(text: str) -> str:
    """Quita lo que legítimamente cambia entre servicios: su nombre y las referencias FR-nnn."""
    text = text.replace("\r\n", "\n")
    text = _SERVICE_NAMES.sub("__SERVICE__", text)
    text = _REQUIREMENT_IDS.sub("FR-N", text)
    return "\n".join(line.rstrip() for line in text.split("\n")).strip() + "\n"


def strip_allowed_extras(relative: str, text: str) -> str:
    for pattern in ALLOWED_EXTRAS.get(relative, ()):
        text = pattern.sub("", text)
    return text


def seed_parser_block(text: str) -> str | None:
    """Las funciones auxiliares del analizador de INSERT de `seed.py`; None si no las tiene."""
    start = text.find(SEED_START)
    if start == -1:
        return None
    end = SEED_END.search(text, start)
    return text[start : end.start()] if end else text[start:]


def collect(root: Path) -> dict[str, dict[str, str]]:
    """archivo relativo -> {servicio: contenido normalizado}."""
    found: dict[str, dict[str, str]] = {}
    for service in SERVICES:
        base = root / "services" / service
        if not base.is_dir():
            continue
        for relative in SHARED_FILES:
            path = base / relative
            if path.is_file():
                text = strip_allowed_extras(relative, path.read_text(encoding="utf-8"))
                found.setdefault(relative, {})[service] = normalize(text)
        seed = base / SEED_FILE
        if seed.is_file():
            block = seed_parser_block(seed.read_text(encoding="utf-8"))
            if block is not None:
                found.setdefault(f"{SEED_FILE} (analizador de INSERT)", {})[service] = normalize(block)
    return found


def find_drift(copies: dict[str, dict[str, str]]) -> list[str]:
    """Una descripción por cada archivo cuyas copias no coinciden."""
    problems: list[str] = []
    for relative, by_service in sorted(copies.items()):
        names = list(by_service)
        reference = names[0]
        for other in names[1:]:
            if by_service[other] == by_service[reference]:
                continue
            diff = difflib.unified_diff(
                by_service[reference].splitlines(),
                by_service[other].splitlines(),
                fromfile=f"{reference}/{relative}",
                tofile=f"{other}/{relative}",
                lineterm="",
                n=1,
            )
            problems.append("\n".join(diff))
    return problems


def main(root: Path | None = None) -> int:
    root = root or Path(__file__).resolve().parents[1]
    copies = collect(root)
    if not copies:
        print("No se encontró ningún servicio en services/", file=sys.stderr)
        return 2
    problems = find_drift(copies)
    if problems:
        print(f"Copias desviadas en {len(problems)} comparación(es):\n")
        print("\n\n".join(problems))
        print(
            "\nSi la diferencia es intencionada, regístrala en ALLOWED_EXTRAS con su motivo; "
            "si no, aplica el mismo cambio en todos los servicios."
        )
        return 1
    compared = sum(len(v) for v in copies.values())
    print(f"OK: {len(copies)} módulos compartidos, {compared} copias idénticas (salvo diferencias registradas).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
