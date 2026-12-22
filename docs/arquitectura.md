# Arquitectura

```mermaid
flowchart LR
  API[API del Ministerio] --> cliente[api.py]
  cliente --> valida[validacion.py]
  valida --> hist[(Parquet por día)]
  valida --> cal[incidencias de calidad]
  cliente --> terr[territorial.py] --> medias[(medias.csv)]
  hist --> web[web_datos.py]
  medias --> web
  web --> json[datos/web/*.json] --> pagina[Web en GitHub Pages]
  hist --> alertas[alertas.py] --> tg[Telegram]
  hist --> rank[ranking.py] --> png[PNG para revisar]
  osm[OSRM y Nominatim] --> pagina
```

| Módulo | Qué hace |
|---|---|
| `config.py`, `config/gastracker.toml` | Parámetros y catálogo de combustibles. Sin lógica |
| `errores.py` | Errores previstos; la CLI los convierte en código de salida 1 |
| `registro.py` | Logs en JSON, con los secretos tapados |
| `api.py` | Petición, reintentos y comprobación de que la respuesta está entera |
| `validacion.py`, `islas.py` | Tipos, reglas de calidad, isla y marca |
| `almacen.py` | Histórico, bloqueo, copias y restauración |
| `territorial.py` | Medias de Canarias y de la península |
| `analisis.py` | Consultas: variaciones, series y clasificación |
| `web_datos.py` | JSON para la web |
| `alertas.py`, `ranking.py` | Telegram e imagen semanal |
| `canal.py` | Mensaje diario del canal público |
| `diagnostico.py` | Prueba de acceso por capas |
| `proceso.py`, `__main__.py` | Orden de los pasos y línea de órdenes |
| `web/js/nucleo.js` | Cálculos de la web, incluidas las rutas. Sin DOM ni red |

## Decisiones

**Parquet por días y no SQLite.** El histórico vive en git. SQLite es un único archivo binario: cada día habría que subirlo entero, y con él todo lo anterior. Con un archivo por día solo se sube el nuevo (unos 55 KB, alrededor de 20 MB al año). Los anteriores no se tocan, así que tampoco se pueden estropear, y repetir un día sustituye su archivo sin duplicar nada.

**La clave es (fecha, IDEESS, combustible).** El `IDEESS` es el identificador oficial de la estación. El rótulo cambia y se repite.

**De la península solo se guardan medias.** Son 10.000 estaciones que no se consultan una a una.

**Las rutas se calculan en el navegador.** GitHub Pages no tiene servidor. Así, además, tu origen y tu destino no pasan por este proyecto: van directos a Nominatim y OSRM. La lógica está en un solo sitio (`nucleo.js`) y pytest la prueba a través de Node; no hay una segunda versión en Python.

**Leaflet directo en vez de Folium.** Folium genera código Leaflet, pero metía datos y página en un HTML de 800 KB que se reescribía a diario. Ahora la página es fija y solo cambian los JSON. El mapa conserva islas, grupos, colores por cuartiles, buscador, top 10 y variación.

**Librerías y tipografías dentro del repositorio.** Sin CDN: nada externo puede cambiar el código que se ejecuta en la web.

**Los precios raros se marcan, no se corrigen.** Fuera de rango: se descarta y se anota. Lejos de la mediana o con un salto brusco: se guarda con `calidad = revisar` y no entra en las listas, las medias, las alertas ni el ranking; en el mapa sale con aviso. Si el salto se repite en el siguiente dato, se da por bueno: una bajada real queda en revisión solo el primer día y la alerta llega con un día de retraso.

## Persistencia y riesgos

Las máquinas de GitHub se borran al acabar. Lo que no se suba al repositorio en esa ejecución se pierde. Por eso:

- los datos de hoy se suben antes de enviar alertas o recuperar huecos;
- `concurrency` impide dos ejecuciones a la vez y un archivo de bloqueo hace lo mismo en local;
- cada archivo se escribe aparte y se renombra, así que no queda a medias;
- si la subida choca con otro cambio, se recoloca encima y se reintenta. Nunca se fuerza;
- la copia semanal (artefacto, 90 días) lleva la huella de cada archivo.

Recuperar datos: `git checkout <commit> -- datos`, `python -m gastracker restaurar copia-datos.zip` (con `--sobrescribir` también vuelven atrás las medias y las incidencias; antes guarda una copia en `salida/`) o volver a pedir los días al histórico oficial con `recuperar`.
