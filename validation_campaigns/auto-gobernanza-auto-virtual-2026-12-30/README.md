# Campaña `auto-gobernanza-auto-virtual-2026-12-30` — auditoría independiente del recorte AUTO virtual

- **Fecha:** 2026-12-30 (UTC).
- **Naturaleza:** auditoría independiente del PASS comunicado del recorte de gobernanza AUTO virtual. Verifica código, endpoints, tests y runtime sin activar AUTO, workers ni fills. No modifica código de aplicación, `.env`, P0, Gate 0, Ola 1 ni campañas históricas.
- **Árbol:** `HEAD=442c6dabe5c6f0d9961d45f14e8174d88ac99dca`, rama `feat/adr-059-2-demo-empirica`; cambios locales sin commit ni push.
- **Dictamen:** **PASS con reservas**. El armado de PAPER-VENTANA no equivale a ejecución.

## Resultado en una línea

PAPER-VENTANA está en AUTO armado y no es la cuenta Activa; la demo EUR sigue SEMI y Activa; worker AUTO, `PAPER_D_EXECUTE` y kill switch están off; las sondas fail-closed no crearon fills; la ficha muestra `AUTO armado · ejecución off`. Hay reservas de copy, de razón de gate (`not_active` en vivo) y de 47 eventos residuales del 28/12.

Este PASS no autoriza AUTO, PAPER, workers, execute HTTP, P0, Gate 0, Ola 1, Ruta B ni Ola 2.

## Contenido

- `dictamen.md`: dictamen independiente completo.
- `checks/REQ-AUTO-GOBERNANZA-VIRTUAL.json`: ficha estructurada de controles, evidencia, reservas y gobernanza.
- `artifacts/`: snapshots de runtime, sondas, UI y conteos posteriores.
- `logs/`: tests focalizados de Python, web y shared.
- `manifest.json`: manifiesto de la campaña.
- `hashes.sha256`: SHA-256 de todos los archivos de la campaña excepto el propio archivo.

## Gobernanza (sin cambios)

| Elemento | Estado |
| --- | --- |
| Recorte AUTO virtual | **PASS con reservas** |
| `activationAllowed` | `false` |
| AUTO/PAPER execute | OFF |
| Gate 0 PIT | `BLOCKED` |
| Ruta B / Ola 2 | NO AUTORIZADAS |
| P0 certificado | `false` |
| Commit / push | No realizados |
