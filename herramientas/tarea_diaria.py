"""Descarga diaria desde un equipo propio. La lanza el Programador de tareas de Windows.

GitHub no puede conectar con la API (docs/diagnostico-api.md), así que los precios se bajan aquí y
se suben a main. Pensado para una copia del repositorio dedicada solo a esto; cómo se instala está
en docs/descarga-local.md. Usa solo la biblioteca estándar.
"""

import hashlib
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
REGISTRO = RAIZ.parent / "registro.log"
MARCA = Path(sys.prefix) / "requisitos.sha256"
SIN_VENTANA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Fallo(Exception):
    pass


def anotar(texto: str) -> None:
    if REGISTRO.exists() and REGISTRO.stat().st_size > 500_000:
        REGISTRO.replace(REGISTRO.with_suffix(".anterior.log"))
    with REGISTRO.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {texto}\n")


def correr(*orden: str, obligatorio: bool = True, minutos: int = 10) -> tuple[bool, str]:
    # Nada puede quedarse esperando a que alguien escriba: ni git ni su gestor de credenciales.
    entorno = os.environ | {
        "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never", "PYTHONIOENCODING": "utf-8",
    }  # fmt: skip
    try:
        r = subprocess.run(
            orden, cwd=RAIZ, env=entorno, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=minutos * 60, creationflags=SIN_VENTANA,
            stdin=subprocess.DEVNULL,
        )  # fmt: skip
        bien, salida = r.returncode == 0, (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired:
        bien, salida = False, f"agotó {minutos} minutos"
    anotar(f"{'ok   ' if bien else 'FALLO'} {Path(orden[0]).name} {' '.join(orden[1:])}")
    if not bien:
        anotar(salida[-1500:])
        if obligatorio:
            raise Fallo(" ".join(orden[1:]))
    return bien, salida


def bash() -> str | None:
    """El bash de Git. En Windows, `bash` a secas puede ser el de WSL."""
    if os.name != "nt":
        return shutil.which("bash")
    git = shutil.which("git")
    for base in Path(git).parents if git else ():
        if (base / "bin" / "bash.exe").exists():
            return str(base / "bin" / "bash.exe")
    return None


def poner_al_dia() -> None:
    """Trae main sin perder nada local: lo que estorbe queda en un stash o en una rama."""
    if correr("git", "branch", "--show-current")[1] != "main":
        raise Fallo("la copia no está en main")
    marca = f"{datetime.now():%Y%m%d-%H%M%S}"
    if correr("git", "status", "--porcelain", "--", "datos")[1]:
        correr("git", "stash", "push", "-u", "-m", f"a medias {marca}", "--", "datos")
    correr("git", "fetch", "origin", "main")
    if not correr("git", "rebase", "origin/main", obligatorio=False)[0]:
        correr("git", "rebase", "--abort", obligatorio=False)
        correr("git", "branch", f"rescate-{marca}")
        correr("git", "reset", "--keep", "origin/main")
    if correr("git", "rev-list", "--count", "origin/main..HEAD")[1] != "0":
        correr("git", "push", "origin", "main")  # quedó algo sin subir otro día


def instalar_requisitos(python: str) -> None:
    requisitos = RAIZ / "requirements.txt"
    huella = hashlib.sha256(requisitos.read_bytes()).hexdigest()
    if MARCA.exists() and MARCA.read_text() == huella:
        return
    correr(python, "-m", "pip", "install", "--quiet", "-r", str(requisitos))
    MARCA.write_text(huella)


def main() -> int:
    # Con pythonw no hay ventana ni salida; las órdenes hijas necesitan el python normal.
    python = str(Path(sys.executable).with_name("python.exe" if os.name == "nt" else "python"))
    gas = (python, "-m", "gastracker")
    subir = (bash() or "bash", "herramientas/subir.sh")
    anotar("--- empieza")
    try:
        poner_al_dia()
        instalar_requisitos(python)
        correr(*gas, "actualizar", "--si-falta", "--sin-recuperar")
        correr(*gas, "verificar", "--ultimo")
        correr(*subir, f"data: precios del {datetime.now():%Y-%m-%d}", "datos")
        # Con lo de hoy a salvo, los huecos. Si el histórico oficial falla, no estropea nada.
        if correr(*gas, "recuperar", obligatorio=False)[0]:
            correr(*subir, "data: huecos recuperados del histórico oficial", "datos")
    except Fallo as e:
        anotar(f"--- termina con fallo: {e}")
        return 1
    except Exception as e:  # noqa: BLE001 - sin ventana, lo que no se anote no lo ve nadie
        anotar(f"--- error inesperado: {e!r}")
        return 1
    anotar("--- termina bien")
    return 0


if __name__ == "__main__":
    sys.exit(main())
