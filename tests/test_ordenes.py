"""La línea de órdenes y el script que sube los datos."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from gastracker import __main__ as cli
from gastracker import proceso

from .conftest import HOY, RAIZ, dias_atras, estacion, respuesta


@pytest.fixture(autouse=True)
def entorno(monkeypatch, cfg):
    monkeypatch.setattr(proceso, "hoy_en_canarias", lambda: HOY)
    monkeypatch.setattr(cli, "cargar", lambda: cfg)


def test_ranking_de_una_isla_no_se_ignora(cfg, monkeypatch):
    pedidos = []
    monkeypatch.setattr(cli.ranking, "generar", lambda *a: pedidos.append(a[3:5]))
    assert cli.main(["ranking", "--isla", "Tenerife", "--combustible", "g95"]) == 0
    assert cli.main(["ranking", "--combustible", "g95"]) == 0
    assert pedidos == [("general", "Tenerife"), ("islas", None)]
    assert cli.main(["ranking", "--isla", "Tenerife", "--modo", "islas"]) == 1


def test_recuperar_valida_sus_opciones():
    with pytest.raises(SystemExit):
        cli.main(["recuperar", "--desde", "2026-12-01", "--cada", "0"])
    assert cli.main(["recuperar", "--peninsula"]) == 1


def test_recuperar_sin_fechas_pide_los_huecos_recientes(cfg, monkeypatch, capsys):
    class API:
        def __init__(self, cfg):
            pass

        def historico(self, dia, solo_canarias):
            return respuesta([estacion()], dia, "historico_oficial")

    monkeypatch.setattr(cli, "ClienteAPI", API)
    proceso.incorporar(cfg, respuesta([estacion()], dias_atras(3)))
    assert cli.main(["recuperar"]) == 0
    assert "recuperados: 2" in capsys.readouterr().out
    assert (cfg.salida_web / "precios.json").exists()


def test_el_workflow_sube_lo_de_hoy_antes_de_recuperar():
    archivo = RAIZ / ".github" / "workflows" / "actualizar_precios.yml"
    trabajo = yaml.safe_load(archivo.read_text(encoding="utf-8"))["jobs"]["actualizar"]
    ordenes = [p.get("run", "") for p in trabajo["steps"]]

    def paso(texto):
        return next(i for i, o in enumerate(ordenes) if texto in o)

    assert "--sin-recuperar" in ordenes[paso("gastracker actualizar")]
    orden = ["gastracker actualizar", "verificar --ultimo", "data: precios", "gastracker recuperar",
             "huecos recuperados", "gastracker alertas"]  # fmt: skip
    assert [paso(t) for t in orden] == sorted(paso(t) for t in orden)
    assert trabajo["steps"][paso("gastracker recuperar")]["continue-on-error"] is True


def _bash() -> str | None:
    if os.name != "nt":
        return shutil.which("bash")
    git = shutil.which("git")  # en Windows, `bash` a secas puede ser el de WSL
    for base in Path(git).parents if git else ():
        if (base / "bin" / "bash.exe").exists():
            return str(base / "bin" / "bash.exe")
    return None


@pytest.mark.skipif(not _bash(), reason="hace falta bash")
def test_subir_se_recoloca_si_alguien_subio_antes(tmp_path):
    def git(*a, en=tmp_path):
        r = subprocess.run(["git", *a], cwd=en, capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, r.stderr
        return r.stdout

    git("init", "--bare", "-b", "main", "remoto")
    for clon in ("a", "b"):
        git("clone", "remoto", clon)
        git("config", "user.name", "x", en=tmp_path / clon)
        git("config", "user.email", "x@example.com", en=tmp_path / clon)
        if clon == "a":
            git("commit", "--allow-empty", "-m", "inicio", en=tmp_path / clon)
            git("push", "origin", "HEAD:main", en=tmp_path / clon)

    def subir(clon, nombre):
        (tmp_path / clon / nombre).write_text(clon)
        guion = (RAIZ / "herramientas" / "subir.sh").as_posix()
        return subprocess.run(
            [_bash(), guion, f"data: {nombre}", nombre], cwd=tmp_path / clon, capture_output=True
        ).returncode

    git("checkout", "-B", "main", "origin/main", en=tmp_path / "a")
    assert subir("a", "uno.txt") == 0
    assert subir("b", "dos.txt") == 0  # b no conocía el commit de a
    assert subir("b", "dos.txt") == 0  # sin cambios, no hace nada
    asuntos = git("log", "--format=%s", "main", en=tmp_path / "remoto").split("\n")
    assert asuntos[:3] == ["data: dos.txt", "data: uno.txt", "inicio"]
