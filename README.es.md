# ⛽ Canarias Gas Tracker

Precio de los carburantes en todas las gasolineras de Canarias, con datos oficiales y actualización diaria. Mapa, buscador de la gasolinera que más compensa en tu ruta, comparativa con la península, histórico, alertas por Telegram e imagen semanal para redes.

**Web:** https://henry94bt.github.io/canarias-gas-tracker/ · **Canal de Telegram:** https://t.me/gasolinacanarias

![Mapa con los precios de las gasolineras de Canarias](docs/capturas/mapa.png)

## Para qué sirve

El Ministerio publica los precios, pero en bruto. Aquí se convierten en respuestas: dónde está la más barata, si compensa desviarse para llegar a ella, cuánto ha cambiado y qué diferencia hay con la península. Todo con coste cero y sin servidor.

### ¿Dónde reposto en mi ruta?

Pones origen, destino, litros y consumo. Calcula el desvío real por carretera hasta cada gasolinera y suma lo que gastas en él. Si no compensa desviarse, lo dice.

![Gasolineras en una ruta, ordenadas por coste total](docs/capturas/ruta.png)

### Canarias y península

Precio medio, diferencia, evolución y explicación de los impuestos con enlaces al BOE y al BOC.

![Comparativa de precios entre Canarias y la península](docs/capturas/comparativa.png)

### Ranking semanal

Imagen de 1080 × 1080 lista para revisar. **No se publica sola en ningún sitio.**

<img src="docs/capturas/ranking.png" width="420" alt="Ranking con la gasolina más barata de cada isla">

## Instalación

Python 3.12 o posterior. Node solo hace falta para los tests de la web.

```powershell
git clone https://github.com/henry94bt/canarias-gas-tracker.git
cd canarias-gas-tracker
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

En Linux o macOS, activa con `source .venv/bin/activate`.

```
python -m gastracker actualizar     # descarga los precios de hoy
python -m http.server               # abre http://localhost:8000
```

La web necesita un servidor, aunque sea ese: abriendo `index.html` con doble clic no carga los datos.

### Órdenes

| Orden | Qué hace |
|---|---|
| `actualizar [--si-falta]` | Descarga hoy, recupera huecos de la última semana y rehace los datos de la web |
| `recuperar [--desde AAAA-MM-DD] [--hasta] [--peninsula] [--cada N]` | Pide días pasados al histórico oficial. Sin fechas, los huecos de la última semana |
| `consulta --combustible g95 [--estacion ID]` | Serie diaria en CSV |
| `estaciones "texto"` | Busca una estación y su identificador |
| `ranking [--modo islas\|general] [--isla] [--combustible]` | Imagen en `salida/` |
| `alertas [--simular]`, `probar-telegram` | Avisos de bajadas |
| `canal [--simular]` | Mensaje diario del canal público de Telegram |
| `verificar`, `copia ZIP`, `restaurar ZIP` | Integridad y copias |
| `reclasificar` | Reaplica las reglas de anomalía a todo el histórico, por si cambias los umbrales |
| `diagnostico` | Prueba el acceso a la API |

Todas van detrás de `python -m gastracker`.

## Configuración

Los parámetros están en [`config/gastracker.toml`](config/gastracker.toml): reintentos, rangos de precio, umbrales de anomalía. Los secretos van en el entorno, y todos son opcionales:

| Variable | Para qué |
|---|---|
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Alertas y aviso de fallos |
| `ALERTAS_CONFIG` | Favoritas, en vez de `config/alertas.toml` |

Paso a paso: [docs/telegram.md](docs/telegram.md). Para el canal público hace falta además la variable `TELEGRAM_CANAL`: [docs/canal-telegram.md](docs/canal-telegram.md).

## GitHub Actions

| Workflow | Cuándo | Qué hace |
|---|---|---|
| Actualizar precios | Al llegar datos nuevos y a las 18:47 UTC | Envía las alertas. Por la tarde comprueba que está el día y, si falta, intenta pedirlo |
| Ranking y copia semanal | Lunes, 15:30 UTC | Deja las imágenes y una copia de `datos/` como artefactos (90 días) |
| Tests | Cada cambio | Ruff y pytest |
| Diagnóstico de la API | A mano | Prueba el acceso desde GitHub |

GitHub puede retrasar horas las ejecuciones programadas. Si algo falla, manda un correo al dueño, y también un Telegram si está configurado.

**La descarga sale de un equipo propio.** La API no acepta conexiones desde GitHub ([diagnóstico](docs/diagnostico-api.md)), así que una tarea programada de Windows baja los precios cada mañana y los sube: [docs/descarga-local.md](docs/descarga-local.md). La alternativa del runner está en [docs/runner-autoalojado.md](docs/runner-autoalojado.md).

**GitHub Pages:** Settings > Pages > Deploy from a branch, `main`, carpeta raíz. Se publica al subir cambios.

## Cómo está hecho

```
API del Ministerio → validación → Parquet por día → JSON → web estática
                                        ├→ alertas de Telegram
                                        └→ imagen semanal
```

```
├── index.html, comparativa.html   Páginas (fijas; leen los JSON)
├── web/                           Estilos, JavaScript, tipografías y librerías
├── gastracker/                    Paquete de Python
├── config/                        Parámetros
├── datos/
│   ├── historico/AAAA/*.parquet   Un archivo por día
│   ├── territorial/medias.csv     Medias de Canarias y península
│   ├── calidad/*.csv              Incidencias detectadas
│   └── web/*.json                 Lo que lee la web
├── tests/
├── docs/
├── herramientas/                  Descarga diaria, subida de datos y capturas
└── historico_precios.csv          Histórico antiguo, conservado tal cual
```

Diagrama de módulos y motivos de cada decisión: [docs/arquitectura.md](docs/arquitectura.md).

### Esquema del histórico

Una fila por día, estación y combustible. Clave: `fecha`, `id_estacion`, `combustible`.

| Campo | Contenido |
|---|---|
| `fecha` | Día, en hora canaria |
| `id_estacion` | Identificador oficial (IDEESS) |
| `combustible` | `g95`, `g95plus`, `g98`, `diesel`, `dieselplus`, `dieselren`, `glp` |
| `precio` | €/l, numérico |
| `calidad` | `ok` o `revisar` |
| `nombre`, `marca` | Rótulo oficial y marca deducida del rótulo |
| `direccion`, `codigo_postal`, `localidad`, `municipio`, `id_municipio`, `isla`, `provincia` | Ubicación |
| `latitud`, `longitud` | Vacías si no son válidas |
| `horario`, `tipo_venta` | `P` es venta al público |
| `fuente_actualizada` | Hora que declara la fuente. Vacía en días recuperados |
| `consultado_en` | Cuándo se descargó |
| `origen` | `actual` o `historico_oficial` |

```python
import pandas as pd

pd.read_parquet("datos/historico/2026")
```

## Tests

```
ruff check . && ruff format --check .
pytest -n auto
```

Usan respuestas simuladas y no se conectan a internet: si alguno lo intenta, falla.

## Tratamiento del histórico

- **No se inventa nada.** Un día sin datos no existe: ni se interpola ni se copia el anterior.
- Los días recuperados salen del histórico oficial del Ministerio y llevan `origen = historico_oficial`.
- Los precios imposibles se descartan y los sospechosos se marcan. Todo queda anotado en `datos/calidad`.
- El histórico antiguo no se borra ni se mezcla con el nuevo.

## Limitaciones

- La fuente no dice cuándo cambió su precio cada gasolinera. La fecha que se muestra es la de la consulta.
- El dato diario es una foto de la hora a la que se descarga. El del histórico oficial puede ser de otra hora. Comparado con el CSV antiguo (173 días y 67.061 precios de gasolina 95), coincide el 92,5 % y la diferencia media es de 0,2 céntimos.
- De la península hay un dato por semana hasta el 22 de diciembre de 2026.
- Las medias no ponderan por litros vendidos ni cuentan descuentos de fidelización.
- Rutas y direcciones dependen de servidores gratuitos de OpenStreetMap, sin garantía y con un límite de una petición por segundo.
- El desglose de impuestos solo sale en las fechas con tipos revisados (`web/fiscal.json`). Hay que actualizarlo cuando cambie la norma; la próxima vez, el 31 de diciembre de 2026.

## Datos y licencias

Precios: [Geoportal de gasolineras](https://geoportalgasolineras.es/), Ministerio para la Transición Ecológica y el Reto Demográfico, que no participa en este proyecto ni lo respalda. Mapas y rutas: © colaboradores de [OpenStreetMap](https://www.openstreetmap.org/copyright), con [OSRM](https://project-osrm.org/) y [Nominatim](https://nominatim.org/). Leaflet y Leaflet.markercluster, licencias BSD-2 y MIT. Tipografía Barlow, licencia OFL.
