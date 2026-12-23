from datetime import datetime

import pytest

from gastracker import canal, proceso, territorial
from gastracker.almacen import Almacen
from gastracker.config import CANARIAS
from gastracker.errores import ErrorConfiguracion, ErrorDatos, ErrorEnvio

from .conftest import HOY, dias_atras, estacion, respuesta
from .test_alertas import G95, TOKEN, telegram

DIESEL = "Precio Gasoleo A"
MANANA = datetime(HOY.year, HOY.month, HOY.day, 9, tzinfo=CANARIAS)


@pytest.fixture(autouse=True)
def hoy(monkeypatch):
    monkeypatch.setattr(canal, "hoy_en_canarias", lambda: HOY)


def dia(cfg, atras, *estaciones, origen="actual"):
    proceso.incorporar(cfg, respuesta(list(estaciones), dias_atras(atras), origen))


def g95(ide, precio, **mas):
    return estacion(ide, **{G95: precio, DIESEL: ""}, **mas)


def test_mensaje_con_la_mas_barata_y_empates(cfg):
    dia(cfg, 0, g95("1", "1,300"), g95("2", "1,300"), g95("3", "1,400"))
    texto = canal.redactar(cfg, HOY)
    assert "martes 22 de diciembre de 2026" in texto
    assert "Gran Canaria: <b>1,300 €</b> SHELL AGAETE (Agaete) y 1 más" in texto
    assert "Diésel" not in texto and "Tenerife" not in texto  # sin datos, no se nombran
    assert "MITECO" in texto and cfg.canal["web"] in texto


def test_bajadas_solo_si_son_fuertes_y_el_precio_queda_bien(cfg):
    dia(cfg, 1, g95("1", "1,400"), g95("2", "1,340"), g95("3", "1,700"), g95("4", "1,350"))
    dia(cfg, 0, g95("1", "1,330"), g95("2", "1,300"), g95("3", "1,600"), g95("4", "1,350"))
    bajadas = canal.redactar(cfg, HOY).split("Bajan 5 céntimos")[1]
    assert "de 1,400 € a <b>1,330 €</b>" in bajadas
    assert "1,300" not in bajadas  # solo baja 4 céntimos
    assert "1,600" not in bajadas  # baja 10, pero sigue siendo cara


def test_no_llama_bajada_desde_ayer_a_una_mas_antigua(cfg):
    dia(cfg, 3, g95("1", "1,400"))
    dia(cfg, 0, g95("1", "1,300"))
    assert "desde ayer" not in canal.redactar(cfg, HOY)


def test_tendencia_solo_con_las_dos_fechas(cfg, monkeypatch):
    monkeypatch.setattr(territorial, "MINIMO_ESTACIONES", 1)
    dia(cfg, 6, g95("1", "1,400"))
    dia(cfg, 0, g95("1", "1,388"))
    assert "hace una semana" not in canal.redactar(cfg, HOY)
    dia(cfg, 7, g95("1", "1,400"))
    assert "1,2 céntimos menos que hace una semana" in canal.redactar(cfg, HOY)


def test_publica_una_sola_vez_al_dia(cfg):
    dia(cfg, 0, g95("1", "1,300"))
    t, s = telegram()
    assert canal.publicar(cfg, t, MANANA) is True
    assert canal.publicar(cfg, t, MANANA) is False
    (enviado,) = s.enviados
    assert enviado["parse_mode"] == "HTML" and "disable_notification" not in enviado


def test_de_noche_llega_sin_sonido(cfg):
    dia(cfg, 0, g95("1", "1,300"))
    t, s = telegram()
    canal.publicar(cfg, t, MANANA.replace(hour=23))
    assert s.enviados[0]["disable_notification"] is True


def test_si_falla_el_envio_se_reintenta_luego(cfg):
    dia(cfg, 0, g95("1", "1,300"))
    t, _ = telegram(403)
    with pytest.raises(ErrorEnvio):
        canal.publicar(cfg, t, MANANA)
    assert canal.publicar(cfg, telegram()[0], MANANA) is True


def test_no_publica_sin_datos_de_hoy_ni_con_dudosos(cfg):
    t, s = telegram()
    dia(cfg, 1, g95("1", "1,400"))
    assert canal.publicar(cfg, t, MANANA) is False
    dia(cfg, 0, g95("1", "0,900"))  # caída del 36 %: en revisión
    assert canal.publicar(cfg, t, MANANA) is False
    assert s.enviados == []


def test_no_publica_lo_recuperado_del_historico(cfg):
    dia(cfg, 0, g95("1", "1,300"), origen="historico_oficial")
    assert canal.publicar(cfg, telegram()[0], MANANA) is False


def test_los_nombres_no_rompen_el_html(cfg):
    dia(cfg, 0, g95("1", "1,300", **{"Rótulo": "A&B <OIL>"}))
    assert "A&amp;B &lt;OIL&gt;" in canal.redactar(cfg, HOY)


def test_configuracion(cfg, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN)
    assert canal.del_entorno() is None  # sin canal no se publica, aunque haya bot
    assert canal.publicar(cfg, None) is False
    for malo in ("https://t.me/gasolina", "gasolina", "42"):
        monkeypatch.setenv("TELEGRAM_CANAL", malo)
        with pytest.raises(ErrorConfiguracion):
            canal.del_entorno()
    monkeypatch.setenv("TELEGRAM_CANAL", "@gasolinacanarias")
    assert canal.del_entorno() is not None
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN")
    with pytest.raises(ErrorConfiguracion):
        canal.del_entorno()


def test_estado_danado(cfg):
    dia(cfg, 0, g95("1", "1,300"))
    cfg.estado_canal.parent.mkdir(parents=True, exist_ok=True)
    cfg.estado_canal.write_text("{", encoding="utf-8")
    with pytest.raises(ErrorDatos):
        canal.publicar(cfg, telegram()[0], MANANA)
    assert Almacen(cfg).dias() == [HOY]
