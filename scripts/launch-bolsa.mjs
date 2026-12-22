/**
 * Abre el lanzador Qt. No inicia APP ni BD.
 * Crea apps/launcher/.venv e instala PySide6 la primera vez.
 */
import { spawn, spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = fileURLToPath(new URL("..", import.meta.url));
const LAUNCHER = join(ROOT, "apps", "launcher");
const VENV = join(LAUNCHER, ".venv");
const WIN = process.platform === "win32";
const VENV_PY = join(VENV, WIN ? "Scripts\\python.exe" : "bin/python");
const REQUIREMENTS = join(LAUNCHER, "requirements.txt");

function basePython() {
  const candidates = WIN ? ["py", "python", "python3"] : ["python3", "python"];
  for (const cmd of candidates) {
    const probe = spawnSync(cmd, cmd === "py" ? ["-3", "--version"] : ["--version"], {
      encoding: "utf8",
      shell: false,
    });
    if (probe.status === 0) return cmd;
  }
  return null;
}

function ensureVenv() {
  if (existsSync(VENV_PY)) return true;
  const py = basePython();
  if (!py) {
    console.error("[launcher] No se encontró Python. Instala Python 3.12+.");
    return false;
  }
  const args = py === "py" ? ["-3", "-m", "venv", VENV] : ["-m", "venv", VENV];
  const created = spawnSync(py, args, { cwd: ROOT, stdio: "inherit", shell: false });
  return created.status === 0 && existsSync(VENV_PY);
}

function ensureDeps() {
  const check = spawnSync(VENV_PY, ["-c", "import PySide6"], { encoding: "utf8" });
  if (check.status === 0) return true;
  console.log("[launcher] Instalando PySide6 en apps/launcher/.venv …");
  const pip = spawnSync(VENV_PY, ["-m", "pip", "install", "-r", REQUIREMENTS], {
    cwd: LAUNCHER,
    stdio: "inherit",
  });
  return pip.status === 0;
}

if (!ensureVenv() || !ensureDeps()) {
  process.exit(1);
}

const child = spawn(VENV_PY, ["-m", "bolsa_launcher"], {
  cwd: LAUNCHER,
  stdio: "inherit",
  env: {
    ...process.env,
    PYTHONPATH: LAUNCHER,
  },
});

child.on("exit", (code) => process.exit(code ?? 0));
