# Plan C: escribir al Ministerio

**No se ha enviado.** Tiene sentido hacerlo: la dirección nueva no acepta conexiones desde GitHub ([detalle](diagnostico-api.md)).

No encontramos un procedimiento para autorizar IP. El correo que el propio Ministerio da en los comentarios de datos.gob.es para problemas con este servicio es **bzn-datos@miteco.es**. También está el [canal general de atención](https://www.miteco.gob.es/es/ministerio/servicios/informacion/informacion-y-atencion-al-ciudadano). Que respondan no significa que den acceso.

Borrador, con lo que hay que rellenar entre corchetes:

> **Asunto:** Conexiones rechazadas en el servicio REST de precios de carburantes
>
> Buenos días:
>
> Mantengo Canarias Gas Tracker, un proyecto abierto y sin ánimo de lucro que muestra los precios de carburantes en Canarias citando al Ministerio como fuente: https://github.com/henry94bt/canarias-gas-tracker
>
> Consulto el servicio `energia.serviciosmin.gob.es/ServiciosRESTCarburantes` una vez al día, con una sola petición a `/EstacionesTerrestres/`. Si falla, hago como mucho tres reintentos espaciados y una segunda pasada a mediodía. Alguna vez pido un día suelto a `EstacionesTerrestresHist`.
>
> Al menos desde el 22 de diciembre de 2026, las peticiones que salen de GitHub Actions (centros de datos de Microsoft Azure) no llegan a abrir la conexión TCP (agotan 10 segundos), y desde una conexión doméstica funcionan. Adjunto fechas, horas UTC e IP de origen.
>
> ¿Podrían confirmarme si hay una restricción por origen, si existe un límite de peticiones y si hay otra vía recomendada para la descarga automática?
>
> Gracias. Un saludo,
> [nombre y contacto]

Adjunta la salida de `python -m gastracker diagnostico` desde los dos sitios.
