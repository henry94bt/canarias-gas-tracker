import json
from datetime import date

import pytest
import requests

from gastracker.api import ClienteAPI
from gastracker.errores import ErrorAPI, ErrorEsquema

from .conftest import estacion


class Falsa:
    """Sesión de mentira: devuelve por orden lo que se le da."""

    def __init__(self, *respuestas):
        self.respuestas, self.urls, self.headers = list(respuestas), [], {}

    def get(self, url, timeout):
        assert timeout[0] and timeout[1]
        self.urls.append(url)
        r = self.respuestas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def http(codigo=200, cuerpo=None, cabeceras=None):
    r = requests.Response()
    r.status_code = codigo
    r._content = cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo).encode()
    r.headers.update(cabeceras or {})
    return r


def cuerpo(estaciones=None, fecha="22/12/2026 22:12:02", resultado="OK"):
    lista = [estacion()] if estaciones is None else estaciones
    return {"Fecha": fecha, "ListaEESSPrecio": lista, "Nota": "", "ResultadoConsulta": resultado}


def cliente(cfg, *respuestas):
    esperas = []
    sesion = Falsa(*respuestas)
    return ClienteAPI(cfg, sesion, esperas.append), sesion, esperas


def test_respuesta_correcta(cfg):
    api, sesion, esperas = cliente(cfg, http(cuerpo=cuerpo()))
    r = api.actual()
    assert r.fecha == date(2026, 12, 22) and r.origen == "actual"
    assert r.fuente_actualizada.isoformat() == "2026-12-22T22:12:02+01:00"
    assert len(sesion.urls) == 1 and not esperas
    assert "serviciosmin.gob.es" in sesion.urls[0]


def test_la_fecha_es_la_de_canarias_y_no_la_peninsular(cfg):
    api, *_ = cliente(cfg, http(cuerpo=cuerpo(fecha="23/12/2026 0:30:00")))
    assert api.actual().fecha == date(2026, 12, 22)


def test_reintenta_con_espera_creciente(cfg):
    api, sesion, esperas = cliente(cfg, http(503), http(503), http(cuerpo=cuerpo()))
    assert api.actual().estaciones
    assert len(sesion.urls) == 3
    assert 1 <= esperas[0] <= 1.2 and 2 <= esperas[1] <= 2.4


def test_respeta_retry_after(cfg):
    api, _, esperas = cliente(cfg, http(429, {}, {"Retry-After": "7"}), http(cuerpo=cuerpo()))
    api.actual()
    assert esperas == [7]


@pytest.mark.parametrize(
    "fallo",
    [
        requests.ConnectTimeout("lento"),
        requests.ReadTimeout("lento"),
        requests.ConnectionError("reset"),
        requests.exceptions.SSLError("EOF"),
        http(503),
    ],
)
def test_se_rinde_tras_los_intentos(cfg, fallo):
    api, sesion, esperas = cliente(cfg, *[fallo] * 4)
    with pytest.raises(ErrorAPI, match="4 intentos"):
        api.actual()
    assert len(sesion.urls) == 4 and len(esperas) == 3


@pytest.mark.parametrize("codigo", [400, 401, 403, 404])
def test_no_insiste_si_la_api_dice_que_no(cfg, codigo):
    api, sesion, _ = cliente(cfg, http(codigo, {"ResultadoConsulta": "no"}))
    with pytest.raises(ErrorAPI, match=str(codigo)):
        api.actual()
    assert len(sesion.urls) == 1


@pytest.mark.parametrize(
    "malo",
    [
        b"[]",
        {},
        cuerpo(resultado="Error"),
        cuerpo(estaciones=[{"IDEESS": "1"}]),
        cuerpo(fecha="ayer"),
        cuerpo(fecha=None),
    ],
)
def test_respuestas_vacias_o_con_otra_estructura(cfg, malo):
    api, sesion, _ = cliente(cfg, http(cuerpo=malo))
    with pytest.raises(ErrorEsquema):
        api.actual()
    assert len(sesion.urls) == 1


@pytest.mark.parametrize("cortada", [b"<html>Service</html>", b"", cuerpo(estaciones=[])])
def test_una_respuesta_cortada_merece_otro_intento_y_solo_uno(cfg, cortada):
    api, sesion, esperas = cliente(cfg, http(cuerpo=cortada), http(cuerpo=cuerpo()))
    assert api.actual().estaciones and len(esperas) == 1
    api, sesion, _ = cliente(cfg, *[http(cuerpo=cortada)] * 3)
    with pytest.raises(ErrorEsquema):
        api.actual()
    assert len(sesion.urls) == 2


def test_respuesta_parcial(cfg):
    cfg.api["minimo_nacional"] = 8000
    api, *_ = cliente(cfg, *[http(cuerpo=cuerpo())] * 2)
    with pytest.raises(ErrorEsquema, match="parcial"):
        api.actual()


def test_historico_comprueba_que_llega_el_dia_pedido(cfg):
    api, sesion, _ = cliente(cfg, http(cuerpo=cuerpo(fecha="03/12/2026 0:00:00")))
    r = api.historico(date(2026, 12, 3))
    assert r.origen == "historico_oficial" and r.fuente_actualizada is None
    assert sesion.urls[0].endswith("/EstacionesTerrestresHist/FiltroCCAA/03-12-2026/05")
    api, *_ = cliente(cfg, http(cuerpo=cuerpo(fecha="04/12/2026 0:00:00")))
    with pytest.raises(ErrorEsquema):
        api.historico(date(2026, 12, 3))
