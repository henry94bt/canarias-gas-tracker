import json
import subprocess
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from gastracker import config
from gastracker.api import Respuesta
from gastracker.config import CANARIAS, COMBUSTIBLES, MADRID

RAIZ = Path(__file__).resolve().parent.parent
HOY = date(2026, 12, 22)


@pytest.fixture(autouse=True)
def sin_red(monkeypatch):
    """Ningún test puede salir a internet ni leer credenciales reales."""

    def prohibido(*a, **k):
        raise AssertionError("Un test intentó conectarse a la red")

    monkeypatch.setattr("socket.socket.connect", prohibido)
    for v in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "TELEGRAM_CANAL", "ALERTAS_CONFIG"):
        monkeypatch.delenv(v, raising=False)


@pytest.fixture
def cfg(tmp_path):
    base = config.cargar(raiz=tmp_path)
    base.api.update(minimo_nacional=1, minimo_canarias=1, espera_base=1)
    return base


def estacion(ide="7764", **cambios) -> dict:
    """Una estación con la forma exacta de la API."""
    e = {
        "C.P.": "35480", "Dirección": "CALLE LEON Y CASTILLO, 47", "Horario": "L-D: 24H",
        "Latitud": "28,101861", "Longitud (WGS84)": "-15,702083", "Localidad": "AGAETE     ",
        "Municipio": "Agaete", "IDMunicipio": "5233", "Provincia": "PALMAS (LAS)",
        "IDProvincia": "35", "IDCCAA": "05", "Rótulo": "SHELL AGAETE", "Tipo Venta": "P",
        "IDEESS": ide,
    }  # fmt: skip
    e.update(dict.fromkeys(COMBUSTIBLES, ""))
    e.update({"Precio Gasolina 95 E5": "1,429", "Precio Gasoleo A": "1,639"})
    e.update(cambios)
    return e


def respuesta(estaciones, dia=HOY, origen="actual") -> Respuesta:
    fuente = datetime(dia.year, dia.month, dia.day, 9, 0, tzinfo=MADRID)
    return Respuesta(
        dia, fuente if origen == "actual" else None,
        datetime(dia.year, dia.month, dia.day, 8, 0, tzinfo=CANARIAS), origen, estaciones,
    )  # fmt: skip


def dias_atras(n: int) -> date:
    return HOY - timedelta(days=n)


def node(funcion: str, *args):
    """Ejecuta una función de web/js/nucleo.js y devuelve su resultado."""
    modulo = (RAIZ / "web" / "js" / "nucleo.js").as_uri()
    codigo = (
        f"import * as n from {json.dumps(modulo)};"
        "let t='';for await(const c of process.stdin)t+=c;"
        f"const r=n[{json.dumps(funcion)}](...JSON.parse(t));"
        "process.stdout.write(JSON.stringify(r)??'null')"
    )
    r = subprocess.run(
        ["node", "--input-type=module", "-e", codigo],
        input=json.dumps(args), capture_output=True, text=True, encoding="utf-8", timeout=30,
    )  # fmt: skip
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)
