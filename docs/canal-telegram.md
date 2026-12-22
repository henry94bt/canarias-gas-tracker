# Canal público de Telegram

Un mensaje al día con la gasolinera más barata de cada isla, la media de Canarias frente a la semana pasada y las bajadas fuertes. Es aparte de tus [alertas personales](telegram.md): usa el mismo bot, pero ahí nunca salen tus favoritas ni los avisos de fallo.

## Activarlo

1. Crea el bot con [@BotFather](https://t.me/BotFather) (`/newbot`), si no lo tienes ya. Guarda el token.
2. En Telegram, crea un canal **público** y elige su enlace, por ejemplo `t.me/gasolinacanarias`.
3. En el canal: Administradores > Añadir administrador > tu bot. Deja solo el permiso de **publicar mensajes**.
4. En GitHub, Settings > Secrets and variables > Actions:
   - pestaña **Secrets**: `TELEGRAM_BOT_TOKEN`, con el token;
   - pestaña **Variables**: `TELEGRAM_CANAL`, con el nombre y su arroba, por ejemplo `@gasolinacanarias`.

El primer mensaje sale la próxima vez que lleguen precios. **Para pararlo**, borra la variable `TELEGRAM_CANAL`.

## Ver el mensaje sin publicarlo

```
python -m gastracker canal --simular
```

## Reglas

- Uno al día como mucho, solo con precios descargados ese mismo día y validados. Si no hay, no publica.
- Sale cuando llegan los datos: por la mañana o, si el PC estaba apagado, al encenderlo. Entre las 21:00 y las 8:00 llega sin sonido.
- Una bajada sale si es de 5 céntimos o más desde ayer y el precio no supera el normal de su isla. Cinco como mucho. Se cambia en `[canal]`, en `config/gastracker.toml`.

## Si falla

`HTTP 403` o `HTTP 400` casi siempre significa que el bot no es administrador del canal o que el nombre está mal escrito. El fallo no afecta a los datos, y se reintenta en la siguiente ejecución del día.
