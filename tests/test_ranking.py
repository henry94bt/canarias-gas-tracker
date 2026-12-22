import pytest
from PIL import Image

from gastracker import analisis, proceso, ranking
from gastracker.almacen import Almacen
from gastracker.errores import ErrorDatos

from .conftest import HOY, estacion, respuesta

G95 = "Precio Gasolina 95 E5"
MUNICIPIOS = [("5233", "35"), ("5691", "38"), ("5237", "35"), ("5236", "35"), ("5697", "38")]


def lote():
    filas = []
    for i, (m, p) in enumerate(MUNICIPIOS):
        precios = {G95: f"1,{400 - i * 10}"}
        filas.append(estacion(f"a{i}", IDMunicipio=m, IDProvincia=p, **precios))
        filas.append(estacion(f"b{i}", IDMunicipio=m, IDProvincia=p, **{G95: "1,450"}))
    return filas


def test_genera_png_cuadrado(cfg, tmp_path):
    proceso.incorporar(cfg, respuesta(lote()))
    for modo in ("islas", "general"):
        ruta = ranking.generar(cfg, tmp_path, "g95", modo)
        with Image.open(ruta) as img:
            assert img.format == "PNG" and img.size == (1080, 1080)
        assert HOY.isoformat() in ruta.name


def test_orden(cfg):
    proceso.incorporar(cfg, respuesta(lote()))
    df = Almacen(cfg).leer()
    general = analisis.mas_baratas(df, "g95", None, 7)
    assert list(general["precio"]) == sorted(general["precio"]) and len(general) == 7
    islas = analisis.mas_barata_por_isla(df, "g95")
    assert list(islas["id_estacion"]) == ["a4", "a3", "a2", "a1", "a0"]
    assert set(islas["empatadas"]) == {0}
    assert set(analisis.mas_baratas(df, "g95", "Tenerife", 7)["id_estacion"]) == {"a1", "b1"}


def test_datos_incompletos(cfg, tmp_path):
    with pytest.raises(ErrorDatos):
        ranking.generar(cfg, tmp_path)
    malos = [
        estacion("sin", **{G95: ""}),
        estacion("coop", **{G95: "1,000", "Tipo Venta": "R"}),
        estacion("isla", IDMunicipio="0", **{G95: "1,001"}),
        estacion("bien"),
    ]
    proceso.incorporar(cfg, respuesta(malos))
    df = Almacen(cfg).leer()
    assert list(analisis.mas_baratas(df, "g95", None, 7)["id_estacion"]) == ["bien"]
    with pytest.raises(ErrorDatos, match="no se dibuja"):
        ranking.generar(cfg, tmp_path, "g95", "general")
    assert not list(tmp_path.glob("*.png"))


def test_los_empates_se_dicen(cfg):
    dos = [estacion(i, **{G95: "1,300"}) for i in ("1", "2", "3")]
    proceso.incorporar(cfg, respuesta(dos))
    (f,) = analisis.mas_barata_por_isla(Almacen(cfg).leer(), "g95").itertuples()
    assert f.empatadas == 2
    assert ranking._textos(f, "islas")[1].endswith("y 2 más a ese precio")


def test_nombres_largos_caben(cfg, tmp_path):
    largos = [{**e, "Rótulo": "ESTACIÓN DE SERVICIO " * 6} for e in lote()]
    proceso.incorporar(cfg, respuesta(largos))
    assert ranking.generar(cfg, tmp_path, "g95", "general").exists()
