"""La línea de órdenes y el script que sube los datos."""

import runpy
import subprocess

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


tarea = runpy.run_path(str(RAIZ / "herramientas" / "tarea_diaria.py"))
BASH = tarea["bash"]()


@pytest.mark.skipif(not BASH, reason="hace falta bash")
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
            [BASH, guion, f"data: {nombre}", nombre], cwd=tmp_path / clon, capture_output=True
        ).returncode

    git("checkout", "-B", "main", "origin/main", en=tmp_path / "a")
    assert subir("a", "uno.txt") == 0
    assert subir("b", "dos.txt") == 0  # b no conocía el commit de a
    assert subir("b", "dos.txt") == 0  # sin cambios, no hace nada
    asuntos = git("log", "--format=%s", "main", en=tmp_path / "remoto").split("\n")
    assert asuntos[:3] == ["data: dos.txt", "data: uno.txt", "inicio"]


@pytest.mark.parametrize("caso", ["limpio", "a_medias", "sin_subir", "choque"])
def test_la_tarea_se_pone_al_dia_sin_perder_nada(tmp_path, monkeypatch, caso):
    def git(*a, en="copia"):
        r = subprocess.run(
            ["git", "-c", "user.name=x", "-c", "user.email=x@example.com", *a],
            cwd=tmp_path / en, capture_output=True, text=True, encoding="utf-8",
        )  # fmt: skip
        assert r.returncode == 0, r.stderr
        return r.stdout.strip()

    def escribir(en, texto, subir=False, confirmar=True):
        archivo = tmp_path / en / "datos" / "d.csv"
        archivo.parent.mkdir(exist_ok=True)
        archivo.write_text(texto)
        if confirmar:
            git("add", ".", en=en)
            git("commit", "-m", texto, en=en)
        if subir:
            git("push", "origin", "HEAD:main", en=en)

    git("init", "--bare", "-b", "main", "remoto", en=".")
    git("clone", "remoto", "otro", en=".")
    git("checkout", "-B", "main", en="otro")
    escribir("otro", "inicio", subir=True)
    git("clone", "remoto", "copia", en=".")
    for clave, valor in (("user.name", "x"), ("user.email", "x@example.com")):
        git("config", clave, valor)
    if caso in ("limpio", "a_medias", "choque"):
        escribir("otro", "nuevo", subir=True)
    if caso != "limpio":
        escribir("copia", "local", confirmar=caso != "a_medias")

    globales = tarea["poner_al_dia"].__globals__
    monkeypatch.setitem(globales, "RAIZ", tmp_path / "copia")
    monkeypatch.setitem(globales, "REGISTRO", tmp_path / "registro.log")
    tarea["poner_al_dia"]()

    contenido = (tmp_path / "copia" / "datos" / "d.csv").read_text()
    assert contenido == ("local" if caso == "sin_subir" else "nuevo")
    assert git("rev-parse", "HEAD") == git("rev-parse", "main", en="remoto")
    assert git("status", "--porcelain") == ""
    if caso == "a_medias":
        assert git("show", "stash@{0}:datos/d.csv") == "local"
    if caso == "choque":
        rescate = git("branch", "--list", "rescate-*", "--format=%(refname:short)")
        assert git("show", f"{rescate}:datos/d.csv") == "local"
