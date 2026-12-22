# Alertas por Telegram

Avisan cuando una gasolinera favorita baja de precio. Sin configurar no pasa nada: el proceso sigue y lo anota en el registro.

## 1. Crear el bot

1. En Telegram, abre [@BotFather](https://t.me/BotFather) y manda `/newbot`.
2. Dale un nombre y un usuario que acabe en `bot`.
3. Te contesta con el token, algo como `123456789:AA...`. Quien lo tenga controla el bot: no lo pegues en ningún archivo del proyecto.

## 2. Obtener tu chat ID

1. Abre tu bot y mándale cualquier mensaje. Sin esto no puede escribirte.
2. En PowerShell:

```powershell
$env:TELEGRAM_BOT_TOKEN = 'tu token'
(Invoke-RestMethod "https://api.telegram.org/bot$env:TELEGRAM_BOT_TOKEN/getUpdates").result.message.chat.id
```

## 3. Elegir favoritas

```
python -m gastracker estaciones "agaete"
```

Copia `config/alertas.ejemplo.toml` como `config/alertas.toml` (git lo ignora) y pon los identificadores, los combustibles y la bajada mínima. Combustibles: `g95`, `g95plus`, `g98`, `diesel`, `dieselplus`, `dieselren`, `glp`.

## 4. Probar en local

```powershell
$env:TELEGRAM_CHAT_ID = 'tu chat id'
python -m gastracker probar-telegram
python -m gastracker alertas --simular
```

La última enseña las bajadas de hoy sin enviar nada.

## 5. Guardar los secretos en GitHub

Settings > Secrets and variables > Actions > New repository secret:

| Secreto | Contenido |
|---|---|
| `TELEGRAM_BOT_TOKEN` | El token de BotFather |
| `TELEGRAM_CHAT_ID` | Tu chat ID |
| `ALERTAS_CONFIG` | El contenido completo de tu `alertas.toml` |

Las favoritas van en un secreto porque el repositorio es público y dicen por dónde te mueves.

## Cómo decide

- Compara el precio de hoy con el último válido anterior, aunque sea de hace días (hasta 30). El mensaje dice de qué fecha es.
- Solo avisa con datos de hoy que pasaron las validaciones.
- Cada aviso se manda una vez. `datos/estado/alertas_enviadas.json` guarda huellas cifradas con tu token, no las estaciones. Si cambias de token, un aviso del mismo día podría repetirse.
- Si el envío falla, se reintenta en la siguiente ejecución del mismo día.
