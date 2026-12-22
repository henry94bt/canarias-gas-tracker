"""Isla de cada municipio canario, por el código de municipio que usa la API.

Antes se deducía buscando trozos de texto en el nombre. Con los códigos no hay ambigüedad
(«San Bartolomé» frente a «San Bartolomé de Tirajana», por ejemplo).
"""

from __future__ import annotations

import re

ISLAS = [
    "Tenerife", "Gran Canaria", "Lanzarote", "Fuerteventura", "La Palma", "La Gomera", "El Hierro",
]  # fmt: skip

_CODIGOS = {
    "Fuerteventura": [5236, 5240, 5247, 5248, 5250, 5262],
    "Lanzarote": [5237, 5243, 5251, 5256, 5260, 5261, 5266],
    "Gran Canaria": [
        5233, 5234, 5235, 5238, 5239, 5241, 5242, 5244, 5245, 5246, 5249, 5252, 5253, 5254, 5255,
        5257, 5258, 5259, 5263, 5264, 5265,
    ],
    "La Palma": [
        5697, 5698, 5699, 5704, 5706, 5713, 5716, 5718, 5719, 5722, 5727, 5735, 5737, 5743,
    ],
    "La Gomera": [5692, 5693, 5711, 5726, 5738, 5739],
    "El Hierro": [5703, 5740, 8112],
}  # fmt: skip
_ISLA = {str(c): isla for isla, codigos in _CODIGOS.items() for c in codigos}


def isla_de(id_municipio: str, id_provincia: str) -> str | None:
    """Devuelve la isla, o None si el código no es de Canarias o es desconocido."""
    if id_municipio in _ISLA:
        return _ISLA[id_municipio]
    # El resto de la provincia 38 con código conocido (5691-5743) es Tenerife.
    if id_provincia == "38" and id_municipio.isdigit() and 5691 <= int(id_municipio) <= 5743:
        return "Tenerife"
    return None


def municipio_natural(nombre: str) -> str:
    """«Palmas de Gran Canaria (Las)» o «Pinar de El Hierro, El» -> con el artículo delante."""
    m = re.fullmatch(r"(.+?)(?: \((\w+)\)|, (El|La|Los|Las))", nombre)
    return f"{m[2] or m[3]} {m[1]}" if m else nombre
