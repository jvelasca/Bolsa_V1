"""Genera hashes.sha256 (formato sha256sum, rutas relativas) para una campaña.

Uso: python build_hashes.py <campaign_dir> [<campaign_dir> ...]
Excluye únicamente `hashes.sha256` del propio directorio.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 128), b""):
            h.update(chunk)
    return h.hexdigest()


def build(campaign: Path) -> int:
    campaign = campaign.resolve()
    entries: list[tuple[str, str]] = []
    for path in sorted(campaign.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(campaign).as_posix()
        if rel == "hashes.sha256":
            continue
        entries.append((sha256_file(path), rel))
    lines = [f"{digest}  {rel}" for digest, rel in entries]
    (campaign / "hashes.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Uso: python build_hashes.py <campaign_dir> [...]", file=sys.stderr)
        return 2
    for raw in argv[1:]:
        campaign = Path(raw)
        if not campaign.is_dir():
            print(f"Directorio no encontrado: {campaign}", file=sys.stderr)
            return 2
        count = build(campaign)
        print(f"{campaign.as_posix()}: {count} entradas en hashes.sha256")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
