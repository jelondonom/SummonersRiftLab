"""E2E completo (W3-07): publish -> cargador -> API en Docker -> web.

    uv run python tests/e2e/run.py

Necesita Docker, pnpm (con `pnpm install` hecho en apps/web) y un navegador de Playwright.
Usa el proyecto de compose `srl-qa-e2e`, con imagen, volúmenes y puertos propios: no toca el
stack de desarrollo. Al terminar borra ese proyecto, volúmenes incluidos, y antes de empezar
comprueba que no lo haya levantado otra carpeta.
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web"
PATCH_ID = "1624"
PROJECT = "srl-qa-e2e"
POSTGRES_PORT = os.environ.get("SRL_E2E_POSTGRES_PORT", "5455")
API_PORT = os.environ.get("SRL_E2E_API_PORT", "8010")
API_URL = f"http://127.0.0.1:{API_PORT}"
COMPOSE = (
    *("docker", "compose", "-p", PROJECT),
    *("-f", "infra/docker-compose.yml", "-f", "tests/e2e/compose.yml"),
)


def _run(*command: str, env: dict[str, str], cwd: Path = ROOT) -> None:
    print("\n$", " ".join(command), flush=True)
    subprocess.run(command, cwd=cwd, env=env, check=True)  # noqa: S603


def _compose_env(data_dir: Path) -> dict[str, str]:
    """Todo fijado aquí: ni el entorno ni un `infra/.env` cambian lo que se prueba."""
    return os.environ | {
        "POSTGRES_USER": "srl",
        "POSTGRES_PASSWORD": "srl",
        "POSTGRES_DB": "srl",
        "POSTGRES_PORT": POSTGRES_PORT,
        "DB_READER_USER": "srl_api",
        "DB_READER_PASSWORD": "srl_api",
        "API_PORT": API_PORT,
        "SRL_API_ENV": "local",
        "SRL_API_LOG_LEVEL": "INFO",
        "SRL_API_ALLOWED_HOSTS": "localhost,127.0.0.1",
        "SRL_DATA_DIR": data_dir.as_posix(),
    }


def _refuse_foreign_stack() -> None:
    """Otra copia del repo con el mismo proyecto: `up` la pisaría y `down -v` borraría sus datos."""
    label = '{{.Label "com.docker.compose.project.working_dir"}}'
    project = f"label=com.docker.compose.project={PROJECT}"
    command = ["docker", "ps", "-a", "--filter", project, "--format", label]
    found = subprocess.run(  # noqa: S603
        command, capture_output=True, text=True, encoding="utf-8", check=True
    ).stdout.splitlines()
    others = sorted({folder for folder in found if Path(folder) != ROOT / "infra"})
    if others:
        raise SystemExit(f"el proyecto {PROJECT} está en uso desde {others}: no se toca")


def _start_api(env: dict[str, str], rate_limit: int) -> None:
    env = env | {"SRL_API_RATE_LIMIT": str(rate_limit)}
    _run(*COMPOSE, "up", "-d", "--wait", "api", env=env)


def _wait_ready() -> None:
    for _ in range(30):
        try:
            with urllib.request.urlopen(f"{API_URL}/ready", timeout=3):  # noqa: S310
                return
        except OSError:
            time.sleep(1)
    raise RuntimeError("la API no quedó lista tras cargar la publicación")


def _rejected_in_production(env: dict[str, str]) -> None:
    """Sin `SRL_API_ENV=local`, datos sintéticos no entran."""
    result = subprocess.run(  # noqa: S603
        [
            *COMPOSE,
            "run",
            "--rm",
            "-e",
            "SRL_API_ENV=production",
            "load",
            f"/published/{_folder()}",
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode == 0 or "sint" not in result.stderr:
        raise RuntimeError(f"el cargador no rechazó datos sintéticos en producción:{result.stderr}")
    print("cargador en producción: rechaza los datos sintéticos")


def _folder() -> str:
    return f"patch_id={PATCH_ID}"


def main() -> None:
    parser = argparse.ArgumentParser(description="E2E contra la API real.")
    parser.add_argument("--data", type=Path, help="carpeta ya publicada (no se vuelve a generar)")
    parser.add_argument("--keep", action="store_true", help="deja el stack levantado")
    options = parser.parse_args()
    pnpm = shutil.which("pnpm")
    if pnpm is None:
        raise SystemExit("falta pnpm (corepack enable)")
    _refuse_foreign_stack()

    with tempfile.TemporaryDirectory() as temporary:
        data_dir = (options.data or Path(temporary)).resolve()
        env = _compose_env(data_dir)
        if options.data is None:
            publish = (sys.executable, "-m", "srl_ml.publish", str(data_dir), "--sample", "2400")
            _run(*publish, env=env)
        tests_env = env | {
            "SRL_E2E_API_URL": API_URL,
            "SRL_E2E_PUBLISHED": str(data_dir / "published" / _folder()),
            "SRL_E2E_READER_URL": f"postgresql://srl_api:srl_api@127.0.0.1:{POSTGRES_PORT}/srl",
            # Los specs viven fuera de apps/web y usan su Playwright.
            "NODE_PATH": str(WEB / "node_modules"),
        }
        try:
            _run(*COMPOSE, "build", "api", env=env)
            # Sin límite: la comprobación de la API pide cada documento publicado.
            _start_api(env, rate_limit=0)
            _run(*COMPOSE, "run", "--rm", "load", f"/published/{_folder()}", env=env)
            _rejected_in_production(env)
            _wait_ready()
            pytest = (sys.executable, "-m", "pytest", "tests/e2e", "--no-cov", "-q", "-rs")
            _run(*pytest, env=tests_env)
            # La web se prueba con el límite de producción.
            _start_api(env, rate_limit=120)
            # Next guarda respuestas en disco: que no herede las de una ejecución anterior.
            shutil.rmtree(WEB / ".next" / "cache" / "fetch-cache", ignore_errors=True)
            config = "../../tests/e2e/playwright.config.ts"
            _run(pnpm, "exec", "playwright", "test", "-c", config, env=tests_env, cwd=WEB)
        except (subprocess.CalledProcessError, RuntimeError):
            subprocess.run(  # noqa: S603
                [*COMPOSE, "logs", "--tail=80", "api"], cwd=ROOT, env=env, check=False
            )
            raise
        finally:
            if not options.keep:
                _run(*COMPOSE, "--profile", "tools", "down", "-v", "--remove-orphans", env=env)


if __name__ == "__main__":
    main()
