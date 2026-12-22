"""La lógica de rutas vive en web/js/nucleo.js y se prueba con Node."""

import math
import shutil

import pytest

from .conftest import node

if not shutil.which("node"):
    pytest.skip("hace falta Node para probar la web", allow_module_level=True)

LINEA = [[28.0, -15.5], [28.0, -15.4], [28.1, -15.4]]


def gasolinera(ide, lat, lon, g95=1.4, isla="Gran Canaria", publica=True):
    precios = {} if g95 is None else {"g95": g95}
    return {"id": ide, "nombre": ide, "lat": lat, "lon": lon, "isla": isla, "publica": publica,
            "precios": precios}  # fmt: skip


def tabla(ida, vuelta, directa=20_000):
    """Matriz como la de OSRM: origen, destino y candidatas."""
    n = len(ida) + 2
    d = [[0] * n for _ in range(n)]
    d[0][1] = directa
    for i, (a, b) in enumerate(zip(ida, vuelta, strict=True)):
        d[0][i + 2], d[i + 2][1] = a, b
    return {"distances": d, "durations": [[None if x is None else x / 10 for x in f] for f in d]}


def evaluar(estaciones, t, **opciones):
    lista = [{"estacion": e, "separacion": 0} for e in estaciones]
    return node("evaluar", lista, t, "g95", {"litros": 40, "consumo": 6, **opciones})


def test_distancias():
    assert node("distanciaKm", [28.0, -15.0], [29.0, -15.0]) == pytest.approx(111.2, abs=0.1)
    esperado = 111.19 * 0.05 * math.cos(math.radians(28))
    assert node("distanciaALineaKm", [28.05, -15.45], LINEA) == pytest.approx(esperado, rel=0.01)
    assert node("distanciaALineaKm", [28.0, -15.45], LINEA) == pytest.approx(0, abs=0.01)


def test_solo_estaciones_proximas_y_con_precio():
    estaciones = [
        gasolinera("cerca", 28.01, -15.45),
        gasolinera("lejos", 28.4, -15.45),
        gasolinera("sin-precio", 28.01, -15.44, g95=None),
        gasolinera("cooperativa", 28.01, -15.43, publica=False),
        gasolinera("sin-coordenadas", None, None),
        gasolinera("otra-isla", 28.01, -15.42, isla="Tenerife"),
    ]
    r = node("candidatas", estaciones, LINEA, "g95", {"radioKm": 4, "isla": "Gran Canaria"})
    assert [c["estacion"]["id"] for c in r["candidatas"]] == ["cerca"]
    assert r["sinPrecio"] == 1


def test_si_sobran_entran_las_mas_baratas_y_las_mas_pegadas():
    muchas = [gasolinera(f"g{i}", 28.0 + i / 2000, -15.45, g95=2 - i / 100) for i in range(60)]
    r = node("candidatas", muchas, LINEA, "g95", {"maximo": 10})
    ids = {c["estacion"]["id"] for c in r["candidatas"]}
    assert len(ids) == 10 and r["recortadas"] == 50 and {"g59", "g0"} <= ids


def test_desvio_y_coste():
    (f,) = evaluar([gasolinera("a", 28, -15.4, 1.5)], tabla([12_000], [18_000]))
    assert f["desvioKm"] == pytest.approx(10)
    assert f["costeDesvio"] == pytest.approx(10 * 6 / 100 * 1.5)
    assert f["total"] == pytest.approx(40 * 1.5 + 0.9)


def test_la_mas_barata_no_gana_si_el_desvio_se_come_el_ahorro():
    filas = evaluar(
        [gasolinera("de-paso", 28, -15.4, 1.42), gasolinera("barata-lejos", 28, -15.4, 1.40)],
        tabla([10_000, 30_000], [10_000, 30_000]),
    )
    r = node("recomendar", filas, True)
    assert r["mejor"]["estacion"]["id"] == "de-paso" and r["ahorro"] == 0


def test_ahorro_neto_descuenta_el_desvio():
    filas = evaluar(
        [gasolinera("de-paso", 28, -15.4, 1.50), gasolinera("barata", 28, -15.4, 1.30)],
        tabla([10_000, 12_000], [10_000, 12_000]),
    )
    r = node("recomendar", filas, True)
    assert r["mejor"]["estacion"]["id"] == "barata"
    assert r["ahorro"] == pytest.approx(40 * 0.20 - 4 * 0.06 * 1.30)
    assert r["ahorro"] < 40 * 0.20


def test_desvio_nunca_negativo():
    (f,) = evaluar([gasolinera("a", 28, -15.4)], tabla([9_990], [10_000]))
    assert f["desvioKm"] == 0


def test_datos_insuficientes_no_recomienda():
    filas = evaluar([gasolinera("a", 28, -15.4)], tabla([10_000], [10_000]))
    assert node("recomendar", filas, False) is None  # precios que no son de hoy
    assert node("recomendar", [], True) is None
    assert evaluar([gasolinera("a", 28, -15.4)], tabla([None], [10_000])) == []


def test_autonomia_con_reserva():
    filas = evaluar(
        [gasolinera("cerca", 28, -15.4, 1.5), gasolinera("lejos", 28, -15.4, 1.3)],
        tabla([5_000, 19_000], [15_000, 1_000]),
        autonomiaKm=20,
    )
    assert {f["estacion"]["id"]: f["alcanzable"] for f in filas} == {"cerca": True, "lejos": False}
    assert node("recomendar", filas, True)["mejor"]["estacion"]["id"] == "cerca"


def test_isla_de_un_punto():
    estaciones = [gasolinera("a", 28.0, -15.4), gasolinera("b", 28.4, -16.5, isla="Tenerife")]
    assert node("islaDe", [28.01, -15.41], estaciones) == "Gran Canaria"
    assert node("islaDe", [40.4, -3.7], estaciones) is None


def test_un_precio_viejo_no_es_actual():
    viejo = {"fecha": "2020-01-01", "fuente_actualizada": None, "horas_vigencia": 36}
    assert node("vigencia", viejo)["vigente"] is False


def test_buscador_y_clasificacion():
    estaciones = [
        {**gasolinera("1", 28, -15, 1.5), "nombre": "OCÉANO", "localidad": "TACO",
         "municipio": "La Laguna", "direccion": ""},
        {**gasolinera("2", 28, -15, 1.3), "nombre": "DISA", "localidad": "", "municipio": "Güímar",
         "direccion": ""},
        {**gasolinera("3", 28, -15, None), "nombre": "BP", "localidad": "", "municipio": "Telde",
         "direccion": ""},
    ]  # fmt: skip
    assert [e["id"] for e in node("buscar", estaciones, "guimar")] == ["2"]
    assert [e["id"] for e in node("buscar", estaciones, "oceano laguna")] == ["1"]
    assert [e["id"] for e in node("clasificar", estaciones, "g95")] == ["2", "1"]
