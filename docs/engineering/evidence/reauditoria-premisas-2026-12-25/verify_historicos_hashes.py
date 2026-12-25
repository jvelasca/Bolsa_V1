"""Verificación independiente de SHA-256 de los 7 README históricos anexados.

Recalcula la huella de cada README afectado por los anexos de reauditoría y la
compara con el manifiesto de referencia pre-sello. Solo lectura: no modifica
ningún expediente histórico.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path

_README_PATHS = (
    "docs/engineering/evidence/inventario-premisas-restantes-post-085-2026-12-23/README.md",
    "docs/engineering/evidence/revision-premisas-ficha-adr058-2026-12-23/README.md",
    "docs/engineering/evidence/dictamen-inventario-premisas-restantes-2026-12-23/README.md",
    "docs/engineering/evidence/dictamen-inventario-premisas-actualizado-2026-12-23/README.md",
    "docs/engineering/evidence/dictamen-aprendizaje-ficha-adr058-2026-12-23/README.md",
    "docs/engineering/evidence/auditoria-multindicador-p2b-2026-12-23/README.md",
    "docs/engineering/evidence/auditoria-ficha-v2-2026-12-23/README.md",
)

_MANIFEST_RELATIVE = "docs/engineering/evidence/v2.88.253/inventario-pre-sello.sha256.txt"


def _read_manifest(path: Path) -> dict[str, str]:
    expected: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.strip().split()
        if len(parts) >= 2:
            expected[parts[1].replace("\\", "/")] = parts[0].lower()
    return expected


def verify(root: Path, manifest: Path) -> tuple[list[str], int]:
    expected = _read_manifest(manifest)
    lines = [
        "Verificación independiente de huellas SHA-256 — README históricos",
        f"Manifiesto de referencia: {manifest.relative_to(root).as_posix()}",
        "Algoritmo: SHA-256",
        "",
    ]
    differences = 0
    for relative in _README_PATHS:
        target = root / relative
        actual = sha256(target.read_bytes()).hexdigest().lower()
        wanted = expected.get(relative)
        if wanted == actual:
            lines.append(f"MATCH {relative}")
        else:
            differences += 1
            lines.append(
                f"DIFF {relative} expected={wanted} actual={actual}"
            )
    lines.append("")
    lines.append(f"differences={differences}")
    return lines, differences


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[4],
        help="Raíz del repositorio (por defecto, la deducida del script).",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help="Manifiesto SHA-256 de referencia.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Fichero opcional donde escribir el resultado.",
    )
    args = parser.parse_args()
    root = args.root.resolve()
    manifest = (
        args.manifest.resolve() if args.manifest is not None else root / _MANIFEST_RELATIVE
    )
    lines, differences = verify(root, manifest)
    text = "\n".join(lines) + "\n"
    print(text, end="")
    if args.output is not None:
        args.output.write_text(text, encoding="utf-8", newline="\n")
    return 1 if differences else 0


if __name__ == "__main__":
    raise SystemExit(main())
