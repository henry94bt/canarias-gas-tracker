# Diagnóstico del acceso a la API

Hecho el 22 de diciembre de 2026.

## Conclusión

El tracker lleva parado desde el 3 de diciembre porque **el servicio cambió de dirección**, no porque el Ministerio bloquee a GitHub. La dirección antigua devuelve 503 a todo el mundo, también desde una conexión doméstica de Canarias. La nueva funciona:

| | Dirección |
|---|---|
| Antigua, parada | `https://sedeaplicaciones.minetur.gob.es/ServiciosRESTCarburantes/PreciosCarburantes` |
| Nueva | `https://energia.serviciosmin.gob.es/ServiciosRESTCarburantes/PreciosCarburantes` |

**Pero la dirección nueva no acepta conexiones desde GitHub.** Se comprobó al subir la rama (problema 3). Por eso la descarga diaria sale de un [equipo propio](descarga-local.md).

Hay además un problema anterior y más leve: cortes de conexión sueltos.

## Problema 1: 503 permanente desde el 3 de diciembre

**Causa confirmada:** el servicio antiguo está parado.

- 20 ejecuciones seguidas fallidas, del 3 al 22 de diciembre. En los cuatro registros leídos de ese periodo hay 503 en todos los intentos, salvo dos cortes TLS el día 3.
- El flujo de `hbtdata` (`datos-gasolina.yml`), que usa la misma dirección, dejó de actualizar el mismo día: su último dato es del 2 de diciembre.
- Desde una conexión doméstica española, el mismo 503. **Esto descarta que sea un bloqueo a las IP de Azure.**
- El 503 llega con la cabecera `Server: Microsoft-HTTPAPI/2.0`. Es la respuesta de Windows cuando la aplicación de detrás está parada; una aplicación viva responde como `Microsoft-IIS/10.0`.
- Falla igual `/EstacionesTerrestres/`, `/Listados/Provincias/` y `/help`: es el servicio entero, no un endpoint.
- DNS, TCP y TLS van bien (3-34 ms, 40-50 ms, 101-146 ms).
- En la dirección nueva: HTTP 200, 11.564 estaciones y los mismos campos.

**De dónde sale la dirección nueva.** Es del Ministerio (`serviciosmin.gob.es`, misma red 192.187.17.x). En la propia web antigua, el [aviso de redirección](https://sedeaplicaciones.minetur.gob.es/RispCarburantes/AvisoRedir.htm) de la aplicación hermana dice «La web ha sido cambiada de sitio» y manda a `energia.serviciosmin.gob.es`. No encontramos un anuncio específico para el servicio REST.

## Problema 2: cortes sueltos antes de diciembre

**Causa sin confirmar.** De abril a noviembre fallaron 28 de 250 ejecuciones (11 %).

- En las 8 más recientes de esas, los cuatro intentos acabaron en `Connection reset by peer`, repartidos en 30 minutos y siempre desde la misma máquina.
- Otras ejecuciones se recuperaron solas al segundo, tercer o cuarto intento, tras errores `SSL: UNEXPECTED_EOF_WHILE_READING`.

Encaja con un cortafuegos que rechaza ciertas IP compartidas de centros de datos, y en el foro de datos.gob.es hay quien cuenta algo parecido desde Google Cloud. Pero también encaja con saturación. Desde aquí no se puede distinguir, así que queda como hipótesis. Los registros de los fallos más antiguos ya no se pueden leer.

| Posible causa | Problema 1 | Problema 2 |
|---|---|---|
| Bloqueo de IP | Descartado | Posible, sin probar |
| Límite de peticiones | Descartado: una petición aislada también falla | Poco probable: una petición al día y ningún 429 |
| DNS | Descartado | Descartado |
| Tiempo de espera agotado | Descartado: responde en 0,2 s | No visto en los registros |
| TLS | Descartado | La conexión se corta durante el saludo TLS o después |
| Cambio de esquema o de lectura | Descartado | Descartado |

## Problema 3: la dirección nueva no responde a GitHub

Dos pruebas el 22 de diciembre de 2026, en ejecuciones y regiones distintas, y una de contraste:

| Desde | Hora UTC | DNS | TCP | Resultado |
|---|---|---|---|---|
| GitHub, Azure `westus2` | 22:11 | 28 ms | agota 10 s | `fallo_tcp` |
| GitHub, Azure `northcentralus` | 22:12 | 19 ms | agota 10 s | `fallo_tcp` |
| Conexión doméstica en Canarias | entre las dos | 33 ms | 32 ms | HTTP 200 |

El nombre se resuelve y el servidor está en marcha, pero la conexión no llega a abrirse. **Lo más probable es un filtro por origen** en el cortafuegos: por centro de datos o por país, no se puede saber desde aquí. No es un límite de peticiones, porque no llega a haber ninguna. Son dos muestras: basta para no contar con GitHub, no para afirmar cuál es la regla.

## Otros fallos encontrados en el código anterior

- **Se perdían unas 68 gasolineras al día.** El histórico quitaba «duplicados» por rótulo y municipio, y hay muchas REPSOL o DISA en el mismo municipio.
- **Güímar no salía en el mapa.** Faltaba en la lista de municipios de Tenerife.
- **La web no avisaba de que los datos eran viejos.** Seguía enseñando los del 2 de diciembre sin más.
- La variación (▲▼) comparaba por rótulo y municipio, así que podía mezclar dos gasolineras distintas.
- El cliente se hacía pasar por Chrome. Ya no.

## Decisión

| | GitHub + dirección nueva | Runner en casa | Pedir autorización | Otros canales oficiales |
|---|---|---|---|---|
| Condiciones de uso | Cumple: datos reutilizables citando la fuente | Cumple | Cumple | Cumple |
| Resuelve el problema 1 | Sí | Con la dirección nueva, sí | No | Sí |
| Resuelve el problema 3 | **No** | **Sí** | Si la conceden | No: mismo servidor |
| Fiabilidad | Nula mientras siga el filtro | Depende de que el equipo esté encendido | — | Buena |
| Coste | 0 € | Luz y mantenimiento | 0 € y espera | 0 € |
| Seguridad | Máquina limpia en cada ejecución | Riesgo alto en un repositorio público | — | — |
| Depende de tu equipo | No | Sí | No | No |

Elegido: **descargar en un equipo propio con una [tarea programada](descarga-local.md)** y dejar a GitHub la web, las alertas y la comprobación de cada tarde. Frente al runner propio, no permite que GitHub ejecute código en ese equipo. No se usan proxies ni cambios de IP para saltarse el filtro.

En cualquiera de los casos:

1. **Reintentos moderados.** Cuatro intentos, con 20, 40 y 80 segundos de espera, y solo si el fallo es pasajero. Se respeta `Retry-After`. Un 403 no se reintenta y una respuesta cortada, solo una vez.
2. **Segunda pasada a las 13:30**, que solo vuelve a pedir el día si falta, y reintenta los huecos de la última semana.
3. **Histórico oficial.** La misma API da los precios de cualquier día pasado (`EstacionesTerrestresHist`). Si un día falla, al siguiente se pide ese día. Un corte suelto deja de ser una pérdida de datos.

Sin activar quedan el [runner propio](runner-autoalojado.md) y la [solicitud al Ministerio](solicitud-ministerio.md).

## Condiciones de uso

El [aviso legal del MITECO](https://www.miteco.gob.es/es/atencion-al-ciudadano/aviso-legal.html) remite a la Ley 37/2007 de reutilización. En resumen: citar la fuente, no alterar los datos ni su fecha y no dar a entender que el Ministerio respalda el proyecto. No fija un límite de peticiones. Aquí se hace una al día.

La ficha del conjunto de datos en datos.gob.es daba 404 el día de la revisión, así que no se pudo comprobar si añade condiciones.

## Repetir las pruebas

```
python -m gastracker diagnostico
python -m gastracker diagnostico --base https://sedeaplicaciones.minetur.gob.es/ServiciosRESTCarburantes/PreciosCarburantes
```

Desde GitHub: pestaña Actions, «Diagnóstico de la API».
