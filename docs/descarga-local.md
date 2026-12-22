# Descarga diaria desde un equipo propio

GitHub no puede conectar con la API ([diagnóstico](diagnostico-api.md)), así que los precios se descargan en un PC con Windows y se suben a `main`. GitHub hace el resto: publica la web y envía las alertas.

## Cómo funciona

- Una tarea programada, `GasTracker`, se lanza a las 8:30 y a las 13:30. Si el PC estaba apagado, al encenderlo. La segunda no pide nada si la primera fue bien.
- Usa una copia del repositorio solo para esto, en `%LOCALAPPDATA%\GasTracker\repo`. No toca tu carpeta de trabajo.
- Sube con las credenciales de git que ya usa Windows. No guarda ninguna.
- Recupera del histórico oficial los días que falten de la última semana.
- Si algo choca, no se pierde: queda en un `git stash` o en una rama `rescate-…` de esa copia.

Cada tarde, a las 18:47 UTC, GitHub comprueba que llegó el día. Si falta, la ejecución falla y te llega un correo.

## Instalar

Hace falta Python 3.12 o posterior y Git para Windows, con permiso para subir al repositorio. En PowerShell, sin ser administrador:

```powershell
$base = "$env:LOCALAPPDATA\GasTracker"
New-Item -ItemType Directory -Force $base | Out-Null
git clone https://github.com/henry94bt/canarias-gas-tracker.git "$base\repo"
python -m venv "$base\venv"

$accion = New-ScheduledTaskAction -Execute "$base\venv\Scripts\pythonw.exe" -Argument 'herramientas\tarea_diaria.py' -WorkingDirectory "$base\repo"
$horas = (New-ScheduledTaskTrigger -Daily -At 8:30), (New-ScheduledTaskTrigger -Daily -At 13:30)
$opciones = New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 45)
Register-ScheduledTask -TaskName 'GasTracker' -Action $accion -Trigger $horas -Settings $opciones -Description 'Descarga los precios de carburantes y los sube a GitHub'
```

## Usar

```powershell
Start-ScheduledTask GasTracker                                # lanzarla ahora
Get-Content "$env:LOCALAPPDATA\GasTracker\registro.log" -Tail 20 -Encoding UTF8
Disable-ScheduledTask GasTracker                              # pausarla
```

Los cambios de código que llegan a `main` se aplican solos en la siguiente ejecución. Por eso conviene que solo tú puedas escribir en `main`.

Si pasa más de una semana sin ejecutarse, los días anteriores se piden a mano: `python -m gastracker recuperar --desde AAAA-MM-DD`.

## Quitar

```powershell
Unregister-ScheduledTask GasTracker
```

Y borra la carpeta `%LOCALAPPDATA%\GasTracker`.
