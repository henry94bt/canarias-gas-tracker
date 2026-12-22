"""Cálculos de la página de comparativa (web/js/nucleo.js)."""

import json
import shutil

import pytest

from .conftest import RAIZ, node

if not shutil.which("node"):
    pytest.skip("hace falta Node para probar la web", allow_module_level=True)

SERIES = {
    "canarias": [["2026-11-20", 1.3, 9], ["2026-12-01", 1.4, 9], ["2026-12-08", 1.5, 9]],
    "peninsula": [["2026-11-20", 1.5, 9], ["2026-12-08", 1.6, 9], ["2026-12-09", 1.6, 9]],
}


def test_solo_compara_dias_con_los_dos_datos():
    pares = node("emparejar", SERIES)
    assert [p["fecha"] for p in pares] == ["2026-11-20", "2026-12-08"]
    assert pares[1]["dif"] == pytest.approx(-0.1) and pares[1]["pct"] == pytest.approx(-6.25)
    assert len(node("emparejar", SERIES, 7)) == 1
    assert node("emparejar", {"canarias": [], "peninsula": []}, 30) == []


def test_medias_por_mes():
    meses = node("porMeses", node("emparejar", SERIES))
    assert [(m["mes"], m["dias"]) for m in meses] == [("2026-11", 1), ("2026-12", 1)]
    assert meses[0]["dif"] == pytest.approx(-0.2)


def test_desglose_fiscal_cuadra():
    p = node("desglosar", 1.6036, {"especial": 0.179, "indirecto": 0.21})
    assert p["indirecto"] == pytest.approx(1.6036 * 0.21 / 1.21)
    assert p["sin"] + p["especial"] + p["indirecto"] == pytest.approx(1.6036)
    c = node("desglosar", 1.5611, {"especial": 0.222, "indirecto": 0})
    assert c["indirecto"] == 0 and c["sin"] == pytest.approx(1.3391)


def test_los_periodos_fiscales_no_se_solapan():
    periodos = json.loads((RAIZ / "web" / "fiscal.json").read_text(encoding="utf-8"))["periodos"]
    for p in periodos:
        assert p["desde"] <= p["hasta"] and p["norma"]
        iguales = [q for q in periodos if q is not p and q["combustible"] == p["combustible"]]
        assert all(q["hasta"] < p["desde"] or q["desde"] > p["hasta"] for q in iguales)
