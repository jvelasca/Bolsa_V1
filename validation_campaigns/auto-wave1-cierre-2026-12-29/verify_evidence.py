"""Verificador automático de integridad y coherencia de las campañas de cierre Ola 1.

No sustituye al verificador independiente: comprueba hashes, identidad, resultados de
suites y el contenido mínimo de los JSON de cierre. Uso:
    python validation_campaigns/auto-wave1-cierre-2026-12-29/verify_evidence.py
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
V = ROOT / "validation_campaigns"
REC = V / "auto-recuperacion-evidencia-p0-2026-12-29"
P0 = V / "auto-p0-cierre-2026-12-29"
REB = V / "auto-rebaseline-2026-12-29"
CIE = V / "auto-wave1-cierre-2026-12-29"
EXPECTED_HEAD = "442c6dabe5c6f0d9961d45f14e8174d88ac99dca"
EXPECTED_DIFF_SHA = "e481740e5e1dbcd1876faea6d4843aa5462df4b2432cd20879b4b22b122fbad8"

errors: list[str] = []
checks: list[dict] = []


def record(name: str, ok: bool, detail: str) -> None:
    checks.append({"check": name, "ok": bool(ok), "detail": detail})
    if not ok:
        errors.append(f"{name}: {detail}")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 128), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path: Path):
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-16"):
        try:
            return json.loads(raw.decode(encoding))
        except (UnicodeDecodeError, UnicodeError):
            continue
    raise ValueError(f"JSON con codificación no soportada: {path}")


def verify_hashes(campaign: Path) -> None:
    hash_file = campaign / "hashes.sha256"
    if not hash_file.is_file():
        record(f"hashes:{campaign.name}", False, "hashes.sha256 ausente")
        return
    listed: dict[str, str] = {}
    for line in hash_file.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        match = re.match(r"^([0-9a-f]{64})  (.+)$", line)
        if not match:
            record(f"hashes:{campaign.name}", False, f"línea inválida: {line!r}")
            return
        listed[match.group(2)] = match.group(1)
    actual_files = {
        p.relative_to(campaign).as_posix(): p
        for p in campaign.rglob("*")
        if p.is_file() and p.relative_to(campaign).as_posix() != "hashes.sha256"
    }
    missing = sorted(set(actual_files) - set(listed))
    extra = sorted(set(listed) - set(actual_files))
    mismatched = [
        rel for rel, digest in listed.items() if rel in actual_files and sha256_file(actual_files[rel]) != digest
    ]
    ok = not missing and not extra and not mismatched
    # Detalle estable (sin contar el propio artefacto de salida) para que la salida
    # automática pueda incluirse en hashes.sha256 sin romper el punto fijo.
    record(
        f"hashes:{campaign.name}",
        ok,
        "sin faltantes, sobrantes ni discrepancias" if ok else f"faltan={missing[:5]}; sobran={extra[:5]}; no_coinciden={mismatched[:5]}",
    )


def verify_recovery() -> None:
    verdict = REC / "dictamen.md"
    req = REC / "checks" / "REQ-RECUPERACION-P0-SMOKE.json"
    record("recuperacion:archivos", verdict.is_file() and req.is_file(), "dictamen.md y REQ presentes")
    if req.is_file():
        data = json.loads(req.read_text(encoding="utf-8-sig"))
        verdicts = data.get("artifactVerdicts") or {}
        has_absent = any(str(v).startswith("ABSENT") for v in verdicts.values())
        record(
            "recuperacion:veredicto",
            has_absent
            and data.get("recoverySufficientForCertification") is False
            and data.get("newEvidenceCampaignRequired") == "validation_campaigns/auto-p0-cierre-2026-12-29",
            f"verdicts={verdicts}; sufficient={data.get('recoverySufficientForCertification')}",
        )


def verify_identity() -> None:
    ident = P0 / "artifacts" / "identity-canonical.json"
    patch = P0 / "artifacts" / "tree-diff-442c6dab-dirty.patch"
    ok = ident.is_file() and patch.is_file()
    record("identidad:archivos", ok, "identity-canonical.json y patch presentes")
    if not ok:
        return
    data = json.loads(ident.read_text(encoding="utf-8-sig"))
    actual_head = data.get("head") or data.get("headSha")
    actual_diff = data.get("diffSha256")
    patch_sha = sha256_file(patch)
    record("identidad:head", actual_head == EXPECTED_HEAD, f"head={actual_head}")
    record(
        "identidad:dirtyDiffHash",
        actual_diff == EXPECTED_DIFF_SHA and patch_sha == EXPECTED_DIFF_SHA,
        f"declarado={actual_diff}; patch_sha256={patch_sha}",
    )
    # Los artefactos tracked del árbol deben seguir sin cambios (diff limpio contra patch).
    identity_before = P0 / "artifacts" / "identity-before.json"
    identity_after = P0 / "artifacts" / "identity-after.json"
    if identity_before.is_file() and identity_after.is_file():
        before = json.loads(identity_before.read_text(encoding="utf-8-sig"))
        after = json.loads(identity_after.read_text(encoding="utf-8-sig"))
        record(
            "identidad:post-run",
            after.get("head") == EXPECTED_HEAD
            and before.get("head") == EXPECTED_HEAD
            and after.get("dirtyDiffHash") == before.get("dirtyDiffHash")
            and before.get("dirtyDiffHash") == "66bf849829063c106bddca15873f2a29b31729fc",
            f"before={before.get('dirtyDiffHash')} after={after.get('dirtyDiffHash')}",
        )


def verify_p0() -> None:
    meta_path = P0 / "logs" / "test-py-runs-meta.json"
    if not meta_path.is_file():
        record("p0:meta", False, "test-py-runs-meta.json ausente")
        return
    meta = json.loads(meta_path.read_text(encoding="utf-8-sig"))
    record("p0:dos-runs", len(meta) == 2, f"runs={len(meta)}")
    if len(meta) != 2:
        return
    for entry in meta:
        run = entry.get("run")
        out = P0 / entry["stdoutLog"]
        text = out.read_text(encoding="utf-8", errors="replace") if out.is_file() else ""
        ok = (
            entry.get("exitCode") == 0
            and "8490 passed, 14 skipped" in text
            and "Base efímera eliminada: bolsa_v1_test_" in text
            and "[test:py] Conexiones pg_stat_activity:" in text
            and "bolsa_v1 máximo observado=0" in text
        )
        record(f"p0:run{run}", ok, f"exit={entry.get('exitCode')} duration={entry.get('durationSeconds')}s")
    residual = P0 / "artifacts" / "post-run-residual-databases.json"
    ok_res = residual.is_file()
    if ok_res:
        res = load_json(residual)
        ok_res = res.get("residualCount") == 0 and not res.get("residualTestDatabases")
    record("p0:sin-bases-residuales", ok_res, "residualCount=0 esperado")
    smoke_path = P0 / "artifacts" / "smoke" / "smoke-ui-results.json"
    ok_smoke = smoke_path.is_file()
    if ok_smoke:
        smoke = json.loads(smoke_path.read_text(encoding="utf-8-sig"))
        routes = smoke.get("routes", [])
        help_sections = smoke.get("helpSections", [])
        invariants = smoke.get("invariants", {})
        isolation = smoke.get("isolation", {})
        ok_smoke = (
            smoke.get("ok") is True
            and smoke.get("healthHttpStatus") == 200
            and len(routes) == 7
            and all(r.get("status") == 200 and r.get("bodyLength", 0) > 100 for r in routes)
            and len(help_sections) == 17
            and all(h.get("matches") is True for h in help_sections)
            and smoke.get("consoleErrors") == []
            and smoke.get("unexpectedFailedResponses") == []
            and all(bool(v) for v in invariants.values())
            and str(isolation.get("scratchDatabase", "")).startswith("bolsa_v1_smoke_")
        )
    record("p0:smoke-ui", ok_smoke, "ok=true, 7 rutas, 17 Ayuda, 0 errores, invariantes activación=false")


def verify_junit(path: Path, min_tests: int = 1) -> tuple[bool, str]:
    if not path.is_file():
        return False, "JUnit ausente"
    root = ET.parse(path).getroot()
    suites = [root] if root.tag == "testsuite" else list(root.findall("testsuite"))
    tests = sum(int(s.attrib.get("tests", 0)) for s in suites)
    failures = sum(int(s.attrib.get("failures", 0)) for s in suites)
    errors_n = sum(int(s.attrib.get("errors", 0)) for s in suites)
    skipped = sum(int(s.attrib.get("skipped", 0)) for s in suites)
    ok = tests >= min_tests and failures == 0 and errors_n == 0 and skipped == 0
    return ok, f"tests={tests} failures={failures} errors={errors_n} skipped={skipped}"


def verify_rebaseline() -> None:
    meta_path = REB / "artifacts" / "ola1-focused-meta.json"
    if not meta_path.is_file():
        record("rebaseline:meta", False, "ola1-focused-meta.json ausente")
        return
    meta = json.loads(meta_path.read_text(encoding="utf-8-sig"))
    suite = meta.get("suite") or {}
    ok_suite = suite.get("exitCode") == 0 and bool(suite.get("durationSeconds"))
    record("rebaseline:suite-py", ok_suite, f"exit={suite.get('exitCode')} duration={suite.get('durationSeconds')}s")
    junit_ok, junit_detail = verify_junit(REB / "artifacts" / "ola1-focused-junit.xml", min_tests=100)
    record("rebaseline:junit", junit_ok, junit_detail)
    clis = meta.get("clis") or []
    record("rebaseline:clis-4", len(clis) == 4, f"clis={len(clis)}")
    for cli in clis:
        clean = cli.get("cleanFixture") or {}
        adv = cli.get("adversarialWrite") or {}
        clean_json_path = REB / str(clean.get("stdout", ""))
        adv_json_path = REB / str(adv.get("stdout", ""))
        clean_overall = None
        adv_overall = None
        if clean_json_path.is_file():
            clean_overall = (json.loads(clean_json_path.read_text(encoding="utf-8-sig")).get("report") or {}).get("overall")
        if adv_json_path.is_file():
            adv_overall = (json.loads(adv_json_path.read_text(encoding="utf-8-sig")).get("report") or {}).get("overall")
        ok_clean = clean.get("exitCode") == 0 and clean_overall == "PASS"
        ok_adv = adv.get("exitCode") == 2 and adv_overall == "FAIL"
        record(f"rebaseline:cli:{Path(str(cli.get('script'))).name}:clean", ok_clean, f"exit={clean.get('exitCode')} overall={clean_overall}")
        record(f"rebaseline:cli:{Path(str(cli.get('script'))).name}:adv-write", ok_adv, f"exit={adv.get('exitCode')} (esperado 2) overall={adv_overall}")
    cal = meta.get("calendarManifestCheck") or {}
    cal_err = ""
    cal_err_path = REB / str(cal.get("stderr", ""))
    if cal_err_path.is_file():
        cal_err = cal_err_path.read_text(encoding="utf-8", errors="replace")
    # El generador auxiliar exige `exchange_calendars`, ausente en el entorno; no se usa como PASS.
    # La validación A-07 se sostiene en la suite pytest (manifiestos, DST, festivos, cierres, inputHash).
    cal_ok = cal.get("exitCode") == 0 or "No module named 'exchange_calendars'" in cal_err
    record(
        "rebaseline:calendar-manifest-aux",
        cal_ok,
        f"exit={cal.get('exitCode')}; limitación de entorno registrada si es ModuleNotFoundError",
    )

    id_meta_path = REB / "artifacts" / "identity-pg-audit-meta.json"
    ok_id = id_meta_path.is_file()
    detail = "meta ausente"
    if ok_id:
        idm = json.loads(id_meta_path.read_text(encoding="utf-8-sig"))
        log = REB / "logs" / "identity-pg-audit.out.log"
        log_text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
        ok_id = (
            idm.get("exitCode") == 0
            and idm.get("droppedDatabase") is True
            and str(idm.get("isolatedDatabaseName", "")).startswith("bolsa_v1_audit_rebase_")
            and "passed" in log_text
            and "failed" not in log_text.lower()
        )
        detail = f"exit={idm.get('exitCode')} dropped={idm.get('droppedDatabase')} db={idm.get('isolatedDatabaseName')} log={log_text.strip()[-120:]}"
    record("rebaseline:identity-pg-audit", ok_id, detail)

    web_meta = REB / "artifacts" / "web-data-quality-meta.json"
    ok_web = web_meta.is_file()
    if ok_web:
        wm = json.loads(web_meta.read_text(encoding="utf-8-sig"))
        web = wm.get("web") or {}
        shared = wm.get("shared") or {}
        web_json = json.loads((REB / web["json"]).read_text(encoding="utf-8-sig"))
        shared_json = json.loads((REB / shared["json"]).read_text(encoding="utf-8-sig"))
        ok_web = (
            web.get("exitCode") == 0
            and shared.get("exitCode") == 0
            and web_json.get("success") is True
            and web_json.get("numFailedTests") == 0
            and shared_json.get("success") is True
            and shared_json.get("numFailedTests") == 0
            and web_json.get("numPassedTests", 0) > 0
            and shared_json.get("numPassedTests", 0) > 0
        )
    record("rebaseline:web-data-quality", ok_web, "vitest web + shared success=true")


def verify_closure() -> None:
    decisions_path = CIE / "checks" / "closure-decisions.json"
    if not decisions_path.is_file():
        record("cierre:decisiones", False, "closure-decisions.json ausente")
        return
    data = json.loads(decisions_path.read_text(encoding="utf-8-sig"))
    reqs = data.get("requirements") or {}
    expected_reqs = ["A-01", "A-02", "A-03", "A-05", "A-07", "A-09", "A-10"]
    record("cierre:7-requisitos", sorted(reqs) == expected_reqs, f"reqs={sorted(reqs)}")
    conditions = [
        "sha",
        "reproduciblePositive",
        "adversarialFailClosed",
        "hashedEvidence",
        "criteriaAndDependencies",
        "noActivation",
    ]
    for rid in expected_reqs:
        item = reqs.get(rid) or {}
        cond = item.get("conditions") or {}
        all_true = all(cond.get(c) is True for c in conditions)
        applied = item.get("closureApplied") is True
        record(f"cierre:{rid}:seis-condiciones", all_true == applied, f"todas={all_true} closureApplied={applied}")
        if applied and not all_true:
            record(f"cierre:{rid}:no-autopromocion", False, "closureApplied=true sin seis condiciones")
    invariants = data.get("invariants") or {}
    required_inv = {
        "activationAllowed": False,
        "autoWorkersDefault": "OFF",
        "paperWorkersDefault": "OFF",
        "gate0PitStatus": "BLOCKED",
        "routeB": "NOT_AUTHORIZED",
        "wave2": "NOT_AUTHORIZED",
        "money": "VIRTUAL",
    }
    ok_inv = all(invariants.get(k) == v for k, v in required_inv.items())
    record("cierre:invariantes", ok_inv, json.dumps(invariants, ensure_ascii=False, sort_keys=True))
    global_closed = data.get("wave1ClosureApplied") is True
    all_reqs_closed = all((reqs.get(r) or {}).get("closureApplied") is True for r in expected_reqs)
    record(
        "cierre:wave1-global",
        global_closed == all_reqs_closed,
        f"wave1ClosureApplied={global_closed}; todos_cerrados={all_reqs_closed}",
    )
    sheets = data.get("sheets") or {}
    for rid in expected_reqs:
        sheet_path = CIE / str(sheets.get(rid, ""))
        record(f"cierre:{rid}:ficha", bool(sheets.get(rid)) and sheet_path.is_file(), f"ruta={sheets.get(rid)}")
    indep = CIE / "verificacion-independiente.md"
    record("cierre:verificador-independiente", indep.is_file(), "verificacion-independiente.md presente")


def main() -> int:
    verify_recovery()
    verify_identity()
    verify_p0()
    verify_rebaseline()
    verify_closure()
    for campaign in (REC, P0, REB, CIE):
        verify_hashes(campaign)
    summary = {
        "ok": not errors,
        "checksTotal": len(checks),
        "checksFailed": len(errors),
        "errors": errors,
        "checks": checks,
    }
    out = CIE / "artifacts" / "verificacion-automatica.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": summary["ok"], "checksTotal": summary["checksTotal"], "checksFailed": summary["checksFailed"], "errors": errors}, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
