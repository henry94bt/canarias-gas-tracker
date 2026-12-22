# Alternativa: runner de GitHub en tu equipo

**No está activado.** La descarga diaria ya sale de un equipo propio con una [tarea programada](descarga-local.md). El runner queda como alternativa.

> **Riesgo.** El repositorio es público. GitHub [desaconseja](https://docs.github.com/es/actions/reference/security/secure-use) los runners propios en repositorios públicos: alguien puede mandar una pull request con un workflow que ejecute código en tu equipo.

## Lo que se usa en su lugar

Una [tarea programada](descarga-local.md): hace lo mismo sin abrir tu equipo a GitHub.

## Si aun así quieres el runner

**Antes**

1. Settings > Actions > General: exige aprobación para **todos** los colaboradores externos.
2. Crea en Windows un usuario sin permisos de administrador, solo para esto. Que no tenga acceso a tus documentos.
3. Usa el runner solo en este repositorio.

**Instalar**

1. Settings > Actions > Runners > New self-hosted runner > Windows. Sigue las órdenes de esa página: llevan la versión, la huella y un token que caduca en una hora.
2. Instálalo en `C:\actions-runner`, como servicio y con el usuario nuevo.
3. Instala Git para Windows y Python 3.12 para ese usuario.

**Activar:** Settings > Secrets and variables > Actions > Variables, crea `RUNNER` con el valor `self-hosted`. **Volver atrás:** borra la variable.

**Mantener:** el runner se actualiza solo. Mira de vez en cuando que siga «Idle» en Settings.

## Con el equipo apagado

La ejecución se queda en cola. Si pasan 24 horas sin runner, GitHub la cancela. No se pierden datos: cuando vuelva, se piden al histórico oficial los días que falten de la última semana. Para un hueco mayor:

```
python -m gastracker recuperar --desde 2026-12-01
```

## Quitarlo

`.\config.cmd remove` con el token que da Settings > Actions > Runners, y borra la carpeta y el usuario.
