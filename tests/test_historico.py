import zipfile
from datetime import timedelta

import pytest

from gastracker import analisis, proceso, web_datos
from gastracker.almacen import Almacen, bloqueo
from gastracker.errores import EjecucionEnCurso, ErrorAPI, ErrorDatos

from .conftest import HOY, dias_atras, estacion, respuesta

G95 = "Precio Gasolina 95 E5"


def meter(cfg, precio, dia, ide="7764", **mas):
    proceso.incorporar(cfg, respuesta([estacion(ide, **{G95: precio}, **mas)], dia))


class API:
    """Cliente de mentira: responde los días que se le digan y falla en el resto."""

    def __init__(self, *dias, actual=None):
        self.dias, self.pedidos, self._actual = set(dias), [], actual

    def actual(self):
        self.pedidos.append("actual")
        if self._actual is None:
            raise ErrorAPI("caída")
        return self._actual

    def historico(self, dia, solo_canarias=True):
        self.pedidos.append(dia)
        if dia not in self.dias:
            raise ErrorAPI("sin datos")
        return respuesta([estacion()], dia, "historico_oficial")


@pytest.fixture(autouse=True)
def hoy(monkeypatch):
    monkeypatch.setattr(proceso, "hoy_en_canarias", lambda: HOY)


def test_insercion_diaria_y_consultas(cfg):
    meter(cfg, "1,400", dias_atras(1))
    meter(cfg, "1,390", HOY)
    a = Almacen(cfg)
    assert a.dias() == [dias_atras(1), HOY]
    assert len(a.leer()) == 4
    assert list(a.leer(combustible="g95")["precio"]) == [1.40, 1.39]
    assert len(a.leer(estacion="7764", combustible="diesel")) == 2
    assert a.leer(estacion="nadie").empty
    assert a.verificar() == []


def test_repetir_no_duplica(cfg):
    for _ in range(3):
        proceso.actualizar(cfg, API(actual=respuesta([estacion()])))
    a = Almacen(cfg)
    assert len(a.leer()) == 2 and len(a.dias()) == 1
    lineas = cfg.territorial.read_text(encoding="utf-8").splitlines()
    assert len(lineas) == len(set(lineas))


def test_si_falta_no_hace_peticiones_de_mas(cfg):
    api = API(actual=respuesta([estacion()]))
    assert proceso.actualizar(cfg, api, si_falta=True) is True
    assert proceso.actualizar(cfg, api, si_falta=True) is False
    assert api.pedidos == ["actual"]


def test_los_dias_sin_informacion_siguen_vacios(cfg):
    """Tres días sin datos: ni filas, ni interpolación, ni copia del último precio."""
    meter(cfg, "1,400", dias_atras(4))
    meter(cfg, "1,300", HOY)
    s = analisis.serie(Almacen(cfg), "g95", "7764")
    assert list(s["fecha"]) == [dias_atras(4).isoformat(), HOY.isoformat()]
    assert proceso.huecos(cfg, dias_atras(4), HOY) == [dias_atras(n) for n in (3, 2, 1)]


def test_recupera_solo_los_huecos_que_existen_en_la_fuente(cfg):
    meter(cfg, "1,400", dias_atras(4))
    api = API(dias_atras(3), dias_atras(1))
    assert proceso.recuperar_recientes(cfg, api) == [dias_atras(3), dias_atras(1)]
    assert dias_atras(2) not in Almacen(cfg).dias()
    assert set(Almacen(cfg).leer(desde=dias_atras(3))["origen"]) == {"historico_oficial"}


def test_recuperar_no_pisa_lo_que_ya_hay(cfg):
    meter(cfg, "1,234", dias_atras(1))
    proceso.recuperar(cfg, API(dias_atras(1)), [dias_atras(1)], solo_canarias=True)
    assert 1.234 in set(Almacen(cfg).leer()["precio"])


def test_un_fallo_no_toca_lo_guardado(cfg):
    meter(cfg, "1,400", dias_atras(1))
    antes = Almacen(cfg).ruta(dias_atras(1)).read_bytes()
    with pytest.raises(ErrorAPI):
        proceso.actualizar(cfg, API())
    assert Almacen(cfg).ruta(dias_atras(1)).read_bytes() == antes
    assert Almacen(cfg).dias() == [dias_atras(1)]


def test_no_guarda_dias_vacios_ni_fechas_imposibles(cfg):
    with pytest.raises(ErrorDatos):
        proceso.incorporar(cfg, respuesta([]))
    with pytest.raises(ErrorDatos, match="no se guarda"):
        proceso.actualizar(cfg, API(actual=respuesta([estacion()], HOY - timedelta(days=9))))
    assert Almacen(cfg).dias() == []


def test_variacion_frente_al_ultimo_valido(cfg):
    meter(cfg, "1,400", dias_atras(5))
    meter(cfg, "1,370", HOY)
    a = Almacen(cfg)
    v = analisis.con_variacion(a, HOY, a.leer(desde=HOY)).set_index("combustible").loc["g95"]
    assert v.variacion == -0.03 and v.fecha_previa == dias_atras(5).isoformat()


def test_un_precio_dudoso_no_sirve_de_referencia(cfg):
    meter(cfg, "1,400", dias_atras(2))
    meter(cfg, "2,700", dias_atras(1))  # salto del 93 %: se marca «revisar»
    u = Almacen(cfg).ultimos_validos(HOY).set_index("combustible")
    assert u.loc["g95", "precio"] == 1.40


def test_un_salto_que_se_mantiene_se_da_por_bueno(cfg):
    """Caso real: la estación 15575 bajó de 1,568 a 1,169 y se quedó ahí."""
    for n, precio in ((3, "1,568"), (2, "1,169"), (1, "1,169"), (0, "1,179")):
        meter(cfg, precio, dias_atras(n))
    df = Almacen(cfg).leer(combustible="g95").sort_values("fecha")
    assert list(df["calidad"]) == ["ok", "revisar", "ok", "ok"]


def test_una_errata_de_un_dia_no_estropea_los_siguientes(cfg):
    for n, precio in ((2, "1,400"), (1, "2,222"), (0, "1,400")):
        meter(cfg, precio, dias_atras(n))
    df = Almacen(cfg).leer(combustible="g95").sort_values("fecha")
    assert list(df["calidad"]) == ["ok", "revisar", "ok"]


def test_reclasificar_corrige_un_historico_rellenado_a_saltos(cfg):
    meter(cfg, "1,568", dias_atras(3))
    meter(cfg, "1,179", HOY)  # se marca: aún no se conoce el día intermedio
    meter(cfg, "1,169", dias_atras(1))
    a = Almacen(cfg)
    precios = list(a.leer(combustible="g95").sort_values("fecha")["precio"])
    assert a.reclasificar() == 1
    df = a.leer(combustible="g95").sort_values("fecha")
    assert list(df["calidad"]) == ["ok", "revisar", "ok"] and list(df["precio"]) == precios
    assert [i["fecha"] for i in a.incidencias(HOY.year)] == [dias_atras(1).isoformat()]
    assert a.reclasificar() == 0


def test_bloqueo_impide_dos_ejecuciones(cfg):
    with bloqueo(cfg), pytest.raises(EjecucionEnCurso), bloqueo(cfg):
        pass
    with bloqueo(cfg):  # al salir se libera
        pass


def test_copia_y_restauracion(cfg, tmp_path):
    meter(cfg, "1,400", dias_atras(1))
    meter(cfg, "1,390", HOY)
    a = Almacen(cfg)
    copia = a.copiar(tmp_path / "copia.zip")
    perdido = a.ruta(HOY)
    original = perdido.read_bytes()
    perdido.unlink()
    restaurados, omitidos = a.restaurar(copia)
    assert restaurados == 1 and omitidos >= 2
    assert perdido.read_bytes() == original and a.verificar() == []


def test_copia_danada_no_toca_el_disco(cfg, tmp_path):
    meter(cfg, "1,400", HOY)
    a = Almacen(cfg)
    buena, mala = a.copiar(tmp_path / "a.zip"), tmp_path / "b.zip"
    with zipfile.ZipFile(buena) as z, zipfile.ZipFile(mala, "w") as m:
        for n in z.namelist():
            m.writestr(n, b"roto" if n.endswith(".parquet") else z.read(n))
    with pytest.raises(ErrorDatos, match="dañada"):
        a.restaurar(mala, sobrescribir=True)
    assert a.verificar() == []


def test_copia_con_ruta_maliciosa(cfg, tmp_path):
    mala = tmp_path / "m.zip"
    with zipfile.ZipFile(mala, "w") as z:
        z.writestr("MANIFIESTO.json", '{"../fuera.txt": "x"}')
        z.writestr("../fuera.txt", "x")
    with pytest.raises(ErrorDatos, match="no permitida"):
        Almacen(cfg).restaurar(mala)


def test_verificar_detecta_un_archivo_roto(cfg):
    meter(cfg, "1,400", HOY)
    Almacen(cfg).ruta(HOY).write_bytes(b"no soy parquet")
    assert len(Almacen(cfg).verificar()) == 1


def test_datos_de_la_web(cfg):
    meter(cfg, "1,400", dias_atras(3))
    meter(cfg, "1,390", HOY)
    d = web_datos.precios(cfg, Almacen(cfg))
    (e,) = d["estaciones"]
    assert d["fecha"] == HOY.isoformat() and d["fuente_actualizada"]
    assert e["precios"] == {"diesel": 1.639, "g95": 1.39}
    assert e["antes"] == {"g95": [1.4, dias_atras(3).isoformat()]}
    web_datos.generar(cfg)
    assert (cfg.salida_web / "precios.json").exists()


def test_la_web_no_publica_como_bueno_un_precio_dudoso(cfg):
    meter(cfg, "1,400", dias_atras(1))
    meter(cfg, "2,700", HOY)
    (e,) = web_datos.precios(cfg, Almacen(cfg))["estaciones"]
    assert "g95" not in e["precios"] and e["revisar"] == ["g95"]
