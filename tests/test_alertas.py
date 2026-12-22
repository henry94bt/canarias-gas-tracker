import json

import pytest
import requests

from gastracker import alertas, proceso, registro
from gastracker.almacen import Almacen
from gastracker.errores import ErrorConfiguracion, ErrorEnvio

from .conftest import HOY, dias_atras, estacion, respuesta

G95 = "Precio Gasolina 95 E5"
TOKEN = "123456789:AAFakeFakeFakeFakeFakeFakeFakeFake00"
CONFIG = 'umbral = 0.02\n[[favorita]]\nestacion = "7764"\ncombustibles = ["g95", "diesel"]\n'


class Sesion:
    def __init__(self, *resultados):
        self.resultados, self.enviados = list(resultados), []

    def post(self, url, json, timeout):
        self.enviados.append(json)
        r = self.resultados.pop(0) if self.resultados else 200
        if isinstance(r, Exception):
            raise r
        respuesta_http = requests.Response()
        respuesta_http.status_code = r
        return respuesta_http


@pytest.fixture(autouse=True)
def entorno(monkeypatch):
    monkeypatch.setattr(alertas, "hoy_en_canarias", lambda: HOY)
    monkeypatch.setenv("ALERTAS_CONFIG", CONFIG)


def historia(cfg, *precios, origen="actual"):
    """Un precio por día; el último es el de hoy. None = día sin datos."""
    for n, p in zip(range(len(precios) - 1, -1, -1), precios, strict=True):
        if p:
            proceso.incorporar(cfg, respuesta([estacion(**{G95: p})], dias_atras(n), origen))


def telegram(*resultados):
    s = Sesion(*resultados)
    return alertas.Telegram(TOKEN, "42", s), s


def test_avisa_de_una_bajada_con_todos_los_datos(cfg):
    historia(cfg, "1,429", "1,399")
    t, s = telegram()
    assert alertas.avisar(cfg, t) == 1
    texto = s.enviados[0]["text"]
    for dato in ("SHELL AGAETE", "Agaete", "1,429", "1,399", "0,030", "22/12/2026", "21/12/2026"):
        assert dato in texto


@pytest.mark.parametrize("ahora,avisos", [("1,410", 0), ("1,409", 1), ("1,429", 0), ("1,500", 0)])
def test_umbral(cfg, ahora, avisos):
    historia(cfg, "1,429", ahora)
    assert alertas.avisar(cfg, telegram()[0]) == avisos


def test_compara_con_el_ultimo_valido_aunque_falten_dias(cfg):
    historia(cfg, "1,429", None, None, "1,399")
    t, s = telegram()
    assert alertas.avisar(cfg, t) == 1
    assert "19/12/2026" in s.enviados[0]["text"]


def test_no_repite_avisos(cfg):
    historia(cfg, "1,429", "1,399")
    t, s = telegram()
    assert [alertas.avisar(cfg, t), alertas.avisar(cfg, t)] == [1, 0]
    assert len(s.enviados) == 1


def test_no_avisa_con_datos_dudosos_antiguos_o_recuperados(cfg):
    historia(cfg, "1,429", "0,900")  # caída del 37 %: queda en «revisar»
    assert alertas.avisar(cfg, telegram()[0]) == 0


def test_no_avisa_si_hoy_no_hay_datos(cfg):
    historia(cfg, "1,429", "1,399", None)
    assert alertas.avisar(cfg, telegram()[0]) == 0


def test_no_avisa_con_datos_del_historico(cfg):
    historia(cfg, "1,429", "1,399", origen="historico_oficial")
    assert alertas.avisar(cfg, telegram()[0]) == 0


@pytest.mark.parametrize("fallo", [401, 429, 500, requests.ConnectionError(f"/bot{TOKEN}/x")])
def test_error_de_envio_no_filtra_el_token_y_se_reintenta_luego(cfg, fallo):
    historia(cfg, "1,429", "1,399")
    t, _ = telegram(fallo)
    with pytest.raises(ErrorEnvio) as e:
        alertas.avisar(cfg, t)
    assert TOKEN not in str(e.value) and e.value.__cause__ is None
    assert alertas.avisar(cfg, telegram()[0]) == 1  # no quedó anotada como enviada


def test_sin_configurar_no_falla(cfg, monkeypatch):
    historia(cfg, "1,429", "1,399")
    assert alertas.Telegram.del_entorno() is None
    assert alertas.avisar(cfg, None) == 0
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN)
    assert alertas.Telegram.del_entorno() is None  # falta el chat


@pytest.mark.parametrize(
    "texto",
    ["esto no es toml =", "[[favorita]]\ncombustibles=['g95']",
     "[[favorita]]\nestacion='1'\ncombustibles=['queroseno']",
     "[[favorita]]\nestacion='1'\numbral=-1"],
)  # fmt: skip
def test_configuracion_mala(monkeypatch, texto):
    monkeypatch.setenv("ALERTAS_CONFIG", texto)
    with pytest.raises(ErrorConfiguracion):
        alertas.cargar_favoritas()


def test_el_estado_no_revela_las_favoritas(cfg):
    historia(cfg, "1,429", "1,399")
    alertas.avisar(cfg, telegram()[0])
    estado = cfg.estado_alertas.read_text()
    assert "7764" not in estado and TOKEN not in estado
    assert list(json.loads(estado).values()) == [HOY.isoformat()]


def test_simular_no_envia_ni_anota(cfg, capsys):
    historia(cfg, "1,429", "1,399")
    assert alertas.avisar(cfg, None, simular=True) == 1
    assert "SHELL AGAETE" in capsys.readouterr().out
    assert not cfg.estado_alertas.exists()


def test_mensajes_largos_se_parten():
    b = alertas.Bajada("1", "g95", "X" * 100, "Telde", 1.5, "2026-12-21", 1.4, "2026-12-22")
    grupos = alertas._agrupar([b] * 60)
    assert len(grupos) > 1 and sum(map(len, grupos)) == 60
    assert all(len("\n\n".join(x.texto() for x in g)) <= 4096 for g in grupos)


def test_los_logs_tapan_secretos(monkeypatch):
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "987654321")
    assert registro.ocultar(f"bot{TOKEN} chat 987654321") == "bot*** chat ***"


def test_detectar_sin_historico(cfg):
    assert alertas.detectar(Almacen(cfg), alertas.cargar_favoritas(), HOY) == []
