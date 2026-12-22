"""Cliente de la API de carburantes del Ministerio.

Hace una petición cada vez, reintenta solo los fallos pasajeros y comprueba que la respuesta
esté completa antes de entregarla. No intenta esquivar ningún bloqueo: si la API dice que no,
se registra y se para.
"""

from __future__ import annotations

import json
import random
import time
from dataclasses import dataclass
from datetime import date, datetime

import requests

from . import registro
from .config import CANARIAS, MADRID, Config
from .errores import ErrorAPI, ErrorEsquema, ErrorRespuestaCortada, ErrorSinServicio

CCAA_CANARIAS = "05"
CAMPOS = {
    "IDEESS", "Rótulo", "Dirección", "Municipio", "IDMunicipio", "Localidad", "Provincia",
    "IDProvincia", "IDCCAA", "Latitud", "Longitud (WGS84)", "Tipo Venta",
    "Precio Gasolina 95 E5", "Precio Gasoleo A",
}  # fmt: skip
_PASAJEROS = {408, 425, 429, 500, 502, 503, 504}


@dataclass(frozen=True)
class Respuesta:
    fecha: date  # día al que corresponden los precios
    fuente_actualizada: datetime | None  # hora que declara la fuente (None en el histórico)
    consultado_en: datetime
    origen: str  # "actual" o "historico_oficial"
    estaciones: list[dict]


class ClienteAPI:
    def __init__(self, cfg: Config, sesion: requests.Session | None = None, dormir=time.sleep):
        self._cfg = cfg.api
        self._sesion = sesion or requests.Session()
        self._sesion.headers.update(
            {"User-Agent": self._cfg["agente"], "Accept": "application/json"}
        )
        self._dormir = dormir
        self._primera = True

    def actual(self) -> Respuesta:
        """Precios en vigor de toda España, en una sola petición."""
        datos = self._pedir("/EstacionesTerrestres/", self._cfg["minimo_nacional"])
        try:
            fuente = datetime.strptime(datos["Fecha"], "%d/%m/%Y %H:%M:%S").replace(tzinfo=MADRID)
        except (KeyError, TypeError, ValueError) as e:
            raise ErrorEsquema(f"Fecha de la fuente ilegible: {datos.get('Fecha')!r}") from e
        dia = fuente.astimezone(CANARIAS).date()
        return Respuesta(dia, fuente, _ahora(), "actual", datos["ListaEESSPrecio"])

    def historico(self, dia: date, solo_canarias: bool = True) -> Respuesta:
        """Precios que el Ministerio publicó para un día pasado."""
        fecha = dia.strftime("%d-%m-%Y")
        if solo_canarias:
            ruta = f"/EstacionesTerrestresHist/FiltroCCAA/{fecha}/{CCAA_CANARIAS}"
            minimo = self._cfg["minimo_canarias"]
        else:
            ruta = f"/EstacionesTerrestresHist/{fecha}"
            minimo = self._cfg["minimo_nacional"]
        datos = self._pedir(ruta, minimo)
        if not str(datos.get("Fecha", "")).startswith(dia.strftime("%d/%m/%Y")):
            raise ErrorEsquema(f"Se pidió el {fecha} y llegó {datos.get('Fecha')!r}")
        return Respuesta(dia, None, _ahora(), "historico_oficial", datos["ListaEESSPrecio"])

    def _pedir(self, ruta: str, minimo: int) -> dict:
        if not self._primera:
            self._dormir(self._cfg["pausa_entre_peticiones"])
        self._primera = False

        intentos = self._cfg["intentos"]
        cortadas = 0
        motivo = "respuesta incompleta"
        for intento in range(1, intentos + 1):
            inicio = time.monotonic()
            espera_pedida = None
            try:
                r = self._sesion.get(
                    self._cfg["base"] + ruta,
                    timeout=(self._cfg["timeout_conexion"], self._cfg["timeout_lectura"]),
                )
                if r.status_code == 200:
                    try:
                        datos = _validar(r.content, minimo)
                    except ErrorRespuestaCortada as e:
                        if cortadas:
                            raise
                        cortadas += 1
                        registro.aviso("api_respuesta_cortada", ruta=ruta, motivo=str(e))
                        self._dormir(self._espera(1, None))
                        continue
                    registro.info(
                        "api_ok", ruta=ruta, intento=intento, bytes=len(r.content),
                        segundos=round(time.monotonic() - inicio, 2),
                        estaciones=len(datos["ListaEESSPrecio"]),
                    )  # fmt: skip
                    return datos
                motivo = f"HTTP {r.status_code}"
                if r.status_code not in _PASAJEROS:
                    raise ErrorAPI(f"{motivo} en {ruta}: {_mensaje(r)}")
                espera_pedida = r.headers.get("Retry-After")
                clase = "http"
            except requests.Timeout as e:
                clase, motivo = "timeout", str(e)
            except requests.exceptions.SSLError as e:
                clase, motivo = "tls", str(e)
            except requests.RequestException as e:
                clase = "dns" if "NameResolution" in str(e) else "conexion"
                motivo = str(e)
            registro.aviso(
                "api_fallo", ruta=ruta, intento=intento, de=intentos, clase=clase,
                motivo=motivo[:300], segundos=round(time.monotonic() - inicio, 2),
            )  # fmt: skip
            if intento < intentos:
                self._dormir(self._espera(intento, espera_pedida))
        raise ErrorSinServicio(
            f"Sin respuesta válida de {ruta} tras {intentos} intentos ({motivo[:200]})"
        )

    def _espera(self, intento: int, pedida: str | None) -> float:
        maximo = self._cfg["espera_maxima"]
        if pedida and pedida.isdigit():
            return min(float(pedida), maximo)
        base = self._cfg["espera_base"] * 2 ** (intento - 1)
        return min(base + random.uniform(0, base * 0.2), maximo)


def _ahora() -> datetime:
    return datetime.now(CANARIAS).replace(microsecond=0)


def _mensaje(r: requests.Response) -> str:
    try:
        return str(json.loads(r.content)["ResultadoConsulta"])[:200]
    except (ValueError, KeyError, TypeError):
        return "sin detalle"


def _validar(contenido: bytes, minimo: int) -> dict:
    try:
        datos = json.loads(contenido.decode("utf-8-sig"))
    except ValueError as e:
        raise ErrorRespuestaCortada("La respuesta no es JSON válido") from e
    if not isinstance(datos, dict) or not isinstance(datos.get("ListaEESSPrecio"), list):
        raise ErrorEsquema("Falta ListaEESSPrecio en la respuesta")
    if datos.get("ResultadoConsulta") != "OK":
        raise ErrorEsquema(f"La API respondió: {datos.get('ResultadoConsulta')!r}")
    estaciones = datos["ListaEESSPrecio"]
    if len(estaciones) < minimo:
        raise ErrorRespuestaCortada(
            f"Respuesta parcial: {len(estaciones)} estaciones, mínimo {minimo}"
        )
    faltan = CAMPOS - set(estaciones[0])
    if faltan:
        raise ErrorEsquema(f"Cambió el esquema de la API; faltan: {', '.join(sorted(faltan))}")
    return datos
