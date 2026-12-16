---
icon: lucide/youtube
---

# Mejorar descargas de YouTube

YouTube y YouTube Music dan audio de unos **128–160 kbps**. Downtify lo guarda en el formato que elegiste, como MP3 320, pero la etiqueta no puede devolver lo que la fuente no tenía: el archivo dice 320 kbps y el sonido sigue en unos 128. Las copias reales de 320 kbps vienen de Soulseek (slskd).

**Mejorar descargas de YouTube** encuentra esas canciones y reemplaza cada una por una copia real de Soulseek, **automáticamente**: no hay nada que revisar. Cada archivo reemplazado va a la [papelera de música](music-trash.md), así que puedes deshacerlo. Cuando Soulseek no tiene una copia lo bastante buena o segura, la canción simplemente se queda como copia de YouTube, y la página dice por qué.

Solo los administradores pueden usarlo (consulta [Usuarios e inicio de sesión](users.md#admins-and-users)). Necesita [slskd](slskd-navidrome.md) y la [papelera de música](music-trash.md).

## Abrirlo

Ábrelo desde **Mantenimiento → Mejorar descargas de YouTube**.

Abrir la sección no lee ni escribe nada. No se reemplaza nada hasta que pulses **Iniciar** (o actives **Seguir cada noche**).

## Qué encuentra

- **Canciones que Downtify descargó de YouTube o YouTube Music.** Downtify recuerda de dónde vino cada descarga.
- **Canciones con pérdida más antiguas sin fuente conocida** (descargadas antes de que Downtify lo anotara). Cada una se revisa **una vez**, escuchando dónde se cortan sus frecuencias altas y cómo se hizo: una conversión de YouTube, o un corte hacia los 16 kHz, delata un origen de baja calidad diga lo que diga la etiqueta. Hace falta FFmpeg en el servidor; sin él, solo se mejoran las canciones cuya fuente de YouTube se conoce.

Las canciones de Soulseek, Deemix o de una carpeta de música no se tocan, ni tampoco los archivos sin pérdida (FLAC). Una canción cuyo sonido ya es bueno aparece en **Ya están bien** y no se vuelve a revisar.

## Cómo se mejora una canción

Para cada canción, Downtify busca en Soulseek igual que el [Informe de bitrate bajo](low-bitrate-report.md), y solo toma una copia **mejor que la calidad real de la canción** (unos 128 kbps en las canciones de YouTube): primero un MP3 a 320 kbps, luego 256 kbps o más, luego otros formatos con pérdida a 256 kbps o más. Las copias sin pérdida no se usan, y un formato de **Formatos a evitar** ([Ajustes de descarga](download-settings.md)) nunca.

Cuando la coincidencia es clara, Downtify descarga la copia y la comprueba: audio legible, la canción correcta, más o menos la misma duración, realmente mejor que tu canción, y **su propio sonido no debe delatarla también como de baja calidad**. Una copia que pasa reemplaza la canción igual que **Reemplazar** en el Informe de bitrate bajo: mismas etiquetas, portada y letras, cada lista, me gusta y valoración pasa a ella, y el archivo antiguo va a la papelera de música del administrador que pulsó **Iniciar**.

Una copia cuyo sonido no se puede juzgar ni en un sentido ni en otro también se toma: ya pasó todas las demás comprobaciones. Cuando solo hay coincidencias imprecisas (por ejemplo, un nombre de archivo sin artista, que podría ser otra versión), no se descarga nada y la canción se queda como copia de YouTube, en **Solo coincidencias débiles**.

Downtify trata a slskd con cuidado: una canción a la vez, medio minuto entre dos canciones y ninguna mejora mientras tus propias descargas están en curso o esperando en la [cola de descargas](download-queue.md). Una cola de descargas en pausa también lo detiene, aunque esté vacía: la página dice entonces **En espera: tu cola de descargas está en pausa**, con un botón a la cola. Con los [Espacios para mantenimiento](download-settings.md#slots-for-maintenance) activados, trabaja en esa cantidad de canciones a la vez en espacios propios y deja de esperar a tus descargas (una cola en pausa la sigue deteniendo).

En el [Modo de enfoque](maintenance.md#focus-mode) tus propias descargas esperan y la mejora recibe todos los espacios de descarga. Primero termina la canción en la que está. Nunca trabaja en más canciones a la vez de las que slskd acepta: 8 por cada tipo de espacio ([Descargas simultáneas](download-settings.md#parallel-downloads) y [Espacios para mantenimiento](download-settings.md#slots-for-maintenance)), es decir, 16 como máximo.

## Ejecutarlo

- **Iniciar** empieza una ejecución en segundo plano. Puedes salir de la página; la ejecución sigue y se retoma sola tras un reinicio.
- **Detener** se detiene al momento: la canción que aún se descarga se cancela y espera a la próxima ejecución (una copia ya descargada se coloca igualmente).
- **Seguir cada noche** trabaja en hasta 200 de las canciones que quedan, cada noche a las 3:00 (hora del servidor). Está desactivado por defecto.

Mientras una ejecución avanza, la página muestra la canción en curso (o **Esperando a que terminen tus descargas**) y, la primera vez, cuántas canciones sin fuente conocida se han revisado. Los contadores muestran cuántas canciones se **Encontraron** y cuántas están **En espera**, **Mejoradas** y **Se quedan como copia de YouTube**.

La página **Cola** también muestra la ejecución: **Mejorando descargas de YouTube**, cuántas canciones quedan, la canción en curso y un enlace a esta página. Cuando no está en marcha pero **Seguir cada noche** está activado, una línea discreta dice que se ejecuta cada noche a las 3:00.

Si slskd deja de responder o se desconecta de la red de Soulseek, la ejecución se detiene y lo dice; la canción en curso se vuelve a intentar la próxima vez. No se ejecuta nada en [Modo solo biblioteca](library-only.md).

## Canciones que se quedan como copia de YouTube

**Se quedan como copia de YouTube** agrupa por motivo las canciones para las que Soulseek no tenía una copia buena o segura. Se quedan exactamente como estaban. Cada motivo dice qué puede ayudar y **Mostrar canciones** las lista. Estas canciones nunca se reintentan solas, ni en la siguiente ejecución, ni por la noche, ni cuando cambian los ajustes: pulsa **Reintentar** en un grupo, o **Reintentar todo**, cuando quieras buscar otra vez.

| Motivo                                   | Qué puede ayudar                                                                                                                                                                                   |
| ---------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Nadie la compartía**                   | Reintentar más tarde; un **Tiempo de espera total** más largo da más tiempo a las búsquedas                                                                                                        |
| **Ninguna copia coincidía**              | Revisar las etiquetas de la canción; ningún ajuste cambia esto; las otras versiones (mix, edit, en vivo, remix…) se omiten a propósito, para que una versión equivocada nunca reemplace tu canción |
| **Solo coincidencias débiles**           | Reintentar más tarde: puede aparecer una copia mejor nombrada                                                                                                                                      |
| **Coincidencia no suficiente**           | Reintentar más tarde; ningún ajuste cambia esto                                                                                                                                                    |
| **Ninguna copia lo bastante buena**      | Menos **Formatos a evitar**                                                                                                                                                                        |
| **Ninguna copia mejor que la tuya**      | Nada: **Reintentar todo** lo omite                                                                                                                                                                 |
| **La búsqueda no funcionó**              | Reintentar; un **Tiempo de espera total** más largo                                                                                                                                                |
| **Sin título ni artista**                | Añadirlos al archivo; **Reintentar todo** lo omite                                                                                                                                                 |
| **La descarga no terminó**               | Reintentar más tarde; un **Tiempo de espera total** o **Tiempo de espera en cola** más largo                                                                                                       |
| **La copia también era de baja calidad** | Reintentar: otra copia puede ser real                                                                                                                                                              |

**Tiempo de espera total** y **Tiempo de espera en cola** están en **Ajustes → Fuentes de audio → Ajuste fino de calidad y coincidencia**; **Formatos a evitar**, en **Ajustes → Descargas y archivos**. Para los demás motivos (canción o duración equivocada en la copia, la papelera de música rechaza la canción, un archivo que no se pudo escribir) la página dice qué hacer.

## Deshacer una mejora

**Mejoradas recientemente** lista las últimas canciones reemplazadas. Abre la **Papelera** (**Abrir la papelera**) y restaura el archivo antiguo; vuelve junto a la copia nueva. Borra la copia nueva de la Biblioteca si no la quieres.

## API

| Método | Ruta                                   | Descripción                                                                       |
| ------ | -------------------------------------- | --------------------------------------------------------------------------------- |
| `GET`  | `/api/library/youtube-upgrade`         | Contadores, motivos, si hay una ejecución, el interruptor nocturno                |
| `GET`  | `/api/library/youtube-upgrade/files`   | Las canciones en un estado (`?status=failed`, `upgraded`, …)                      |
| `POST` | `/api/library/youtube-upgrade/start`   | Iniciar una ejecución (`409` si slskd o la papelera de música están desactivados) |
| `POST` | `/api/library/youtube-upgrade/stop`    | Detenerse ya (la canción en descarga espera)                                      |
| `POST` | `/api/library/youtube-upgrade/retry`   | Reintentar canciones fallidas (`{"reasons": [...]}` para algunos motivos)         |
| `PUT`  | `/api/library/youtube-upgrade/nightly` | Activar o desactivar **Seguir cada noche** (`{"on": true}`)                       |
