import json

import pytest

from gastracker import proceso, territorial
from gastracker.islas import ISLAS, isla_de, municipio_natural
from gastracker.validacion import a_numero, marca_de, normalizar

from .conftest import RAIZ, estacion, respuesta

G95 = "Precio Gasolina 95 E5"


def reglas(incidencias):
    return {i["regla"] for i in incidencias}


@pytest.mark.parametrize(
    "texto,valor", [("1,429", 1.429), (" 1,5 ", 1.5), ("1.429", 1.429), ("", None), (None, None)]
)
def test_coma_decimal_y_nulos(texto, valor):
    assert a_numero(texto) == valor


@pytest.mark.parametrize("texto", ["abc", "nan", "inf", "1,4,2"])
def test_numeros_ilegibles(texto):
    with pytest.raises(ValueError):
        a_numero(texto)


def test_normaliza_una_estacion(cfg):
    df, incidencias = normalizar(respuesta([estacion()]), cfg)
    assert not incidencias
    assert list(df["combustible"]) == ["diesel", "g95"] and list(df["precio"]) == [1.639, 1.429]
    f = df.iloc[0]
    assert (f.isla, f.localidad, f.marca, f.latitud) == (
        "Gran Canaria",
        "AGAETE",
        "Shell",
        28.101861,
    )


@pytest.mark.parametrize(
    "precio,regla",
    [
        ("-1,429", "precio_no_positivo"),
        ("0,000", "precio_no_positivo"),
        ("14,29", "precio_fuera_de_rango"),
        ("0,143", "precio_fuera_de_rango"),
        ("gratis", "precio_ilegible"),
    ],
)
def test_precios_imposibles_se_descartan_y_se_anotan(cfg, precio, regla):
    df, incidencias = normalizar(respuesta([estacion(**{G95: precio})]), cfg)
    assert list(df["combustible"]) == ["diesel"]
    assert regla in reglas(incidencias)


def test_sin_precio_no_hay_fila(cfg):
    df, _ = normalizar(respuesta([estacion(**{G95: ""})]), cfg)
    assert list(df["combustible"]) == ["diesel"]
    df, inc = normalizar(respuesta([estacion(**{G95: "", "Precio Gasoleo A": ""})]), cfg)
    assert df.empty and "sin_precios" in reglas(inc)


def test_estacion_duplicada(cfg):
    df, inc = normalizar(respuesta([estacion(), estacion(**{G95: "1,111"})]), cfg)
    assert len(df) == 2 and 1.111 not in set(df["precio"])
    assert "estacion_duplicada" in reglas(inc)


def test_mismo_rotulo_y_municipio_son_estaciones_distintas(cfg):
    df, _ = normalizar(respuesta([estacion("1"), estacion("2")]), cfg)
    assert df["id_estacion"].nunique() == 2


@pytest.mark.parametrize(
    "lat,lon", [("", ""), ("0", "0"), ("40,4", "-3,7"), ("-15,7", "28,1"), ("x", "y")]
)
def test_coordenadas_invalidas_no_van_al_mapa_pero_el_precio_se_guarda(cfg, lat, lon):
    df, inc = normalizar(respuesta([estacion(Latitud=lat, **{"Longitud (WGS84)": lon})]), cfg)
    assert len(df) == 2 and df["latitud"].isna().all() and df["longitud"].isna().all()
    assert "coordenadas_invalidas" in reglas(inc)


def test_columna_nueva_o_ausente(cfg):
    e = estacion(**{"Precio Gasolina Lunar": ""})
    del e["Precio Gases licuados del petróleo"]
    _, inc = normalizar(respuesta([e]), cfg)
    assert {"columna_nueva", "columna_ausente"} <= reglas(inc)


def test_anomalias_se_marcan_pero_no_se_borran(cfg):
    lote = [estacion(str(i)) for i in range(30)] + [estacion("99", **{G95: "2,500"})]
    df, inc = normalizar(
        respuesta(lote), cfg, {("5", "g95"): (1.10, 1.10), ("6", "g95"): (1.42, 1.42)}
    )
    marcadas = df[df["calidad"] == "revisar"]
    assert set(zip(marcadas["id_estacion"], marcadas["combustible"], strict=True)) == {
        ("99", "g95"),
        ("5", "g95"),
    }
    assert {"lejos_de_la_mediana", "salto_brusco"} == reglas(inc)


def test_ignora_las_que_no_son_de_canarias(cfg):
    df, _ = normalizar(respuesta([estacion(), estacion("9", IDProvincia="28", IDCCAA="13")]), cfg)
    assert set(df["id_estacion"]) == {"7764"}


def test_los_88_municipios_tienen_isla():
    cuenta = dict.fromkeys(ISLAS, 0)
    for provincia in ("35", "38"):
        archivo = RAIZ / "tests" / "datos" / f"mun{provincia}.json"
        for m in json.loads(archivo.read_text(encoding="utf-8-sig")):
            cuenta[isla_de(m["IDMunicipio"], provincia)] += 1
    assert cuenta == {
        "Tenerife": 31, "Gran Canaria": 21, "Lanzarote": 7, "Fuerteventura": 6, "La Palma": 14,
        "La Gomera": 6, "El Hierro": 3,
    }  # fmt: skip
    assert isla_de("5710", "38") == "Tenerife"  # Güímar: antes se quedaba fuera del mapa
    assert isla_de("4354", "28") is None


@pytest.mark.parametrize(
    "rotulo,marca",
    [("DISA  EL CHARCO", "Disa"), ("BP KM 13 - 1", "BP"), ("TGAS-TU TRÉBOL", "TGAS"),
     ("MERCASOSA", "Otra"), ("SUBPRODUCTOS", "Otra")],
)  # fmt: skip
def test_marca(rotulo, marca):
    assert marca_de(rotulo) == marca


@pytest.mark.parametrize(
    "crudo,natural",
    [("Palmas de Gran Canaria (Las)", "Las Palmas de Gran Canaria"), ("Telde", "Telde"),
     ("Pinar de El Hierro, El", "El Pinar de El Hierro"), ("Oliva (La)", "La Oliva")],
)  # fmt: skip
def test_municipio_natural(crudo, natural):
    assert municipio_natural(crudo) == natural


def test_territorios(cfg, monkeypatch):
    monkeypatch.setattr(territorial, "MINIMO_ESTACIONES", 1)
    lote = [
        estacion("1", **{G95: "1,300"}),
        estacion("2", **{G95: "1,500"}),
        estacion("3", IDCCAA="13", IDProvincia="28", **{G95: "1,600"}),
        estacion("4", IDCCAA="04", IDProvincia="07", **{G95: "9,999"}),  # Baleares no es península
        estacion(
            "5", IDCCAA="13", IDProvincia="28", **{G95: "1,000", "Tipo Venta": "R"}
        ),  # venta restringida
        estacion("6", IDCCAA="13", IDProvincia="28", **{G95: "99,9"}),  # absurdo
    ]
    lote.append(estacion("7", **{G95: "1,000", "Tipo Venta": "R"}))
    proceso.incorporar(cfg, respuesta(lote))
    proceso.incorporar(cfg, respuesta(lote), sustituir=True)  # idempotente
    (c,) = territorial.comparar(territorial.leer(cfg), "g95")
    assert (c["canarias"], c["peninsula"]) == (1.4, 1.6)
    assert c["diferencia"] == -0.2 and c["porcentaje"] == -12.5


def test_no_compara_dias_sin_los_dos_territorios():
    filas = [
        {"fecha": "2026-12-01", "territorio": "canarias", "combustible": "g95", "media": "1.4"}
    ]
    assert territorial.comparar(filas, "g95") == []
