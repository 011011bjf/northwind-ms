"""Regenera los archivos de bloqueo de dependencias de cada servicio.

Para cada servicio genera, con hashes y válidos en cualquier plataforma (Windows y Linux):
  requirements.txt      dependencias de ejecución   (lo usa el Dockerfile)
  requirements-dev.txt  ejecución + desarrollo      (lo usa el CI y el entorno local)

Uso (desde la raíz del repositorio; requiere `uv`):
    python tools/update_locks.py              # vuelve a resolver todas las versiones
    python tools/update_locks.py --upgrade    # actualiza a las últimas versiones permitidas

Después, revisa el diff, ejecuta los tests y haz commit de los archivos .txt.
"""

import subprocess
import sys
from pathlib import Path

SERVICES = ("catalog", "customers", "orders", "web")
COMMON = ["uv", "pip", "compile", "pyproject.toml", "--universal", "--generate-hashes", "--python-version", "3.12", "-q"]


def compile_lock(service_dir: Path, output: str, extra: list[str], upgrade: bool) -> None:
    command = [*COMMON, *extra, "-o", output]
    if upgrade:
        command.append("--upgrade")
    print("$", " ".join(command), f"  (en {service_dir.name})")
    subprocess.run(command, cwd=service_dir, check=True)


def main() -> int:
    upgrade = "--upgrade" in sys.argv[1:]
    root = Path(__file__).resolve().parents[1]
    for service in SERVICES:
        service_dir = root / "services" / service
        compile_lock(service_dir, "requirements.txt", [], upgrade)
        compile_lock(service_dir, "requirements-dev.txt", ["--extra", "dev"], upgrade)
    return 0


if __name__ == "__main__":
    sys.exit(main())
