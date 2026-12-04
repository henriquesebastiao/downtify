---
icon: lucide/youtube
---

# Mejorar descargas de YouTube

YouTube y YouTube Music dan audio de unos **128–160 kbps**. Downtify lo guarda en el formato que elegiste, como MP3 320, pero la etiqueta no puede devolver lo que la fuente no tenía: el archivo dice 320 kbps y el sonido sigue en unos 128. Las copias reales de 320 kbps vienen de Soulseek (slskd).

**Mejorar descargas de YouTube** encuentra esas canciones y reemplaza cada una por una copia real de Soulseek, **automáticamente**. Cada archivo reemplazado va a la [papelera de música](music-trash.md), así que puedes deshacerlo. Cuando una canción no se puede mejorar, la página dice por qué y qué puede ayudar.

Solo los administradores pueden usarlo (consulta [Usuarios e inicio de sesión](users.md#admins-and-users)). Necesita [slskd](slskd-navidrome.md) y la [papelera de música](music-trash.md).

## Abrirlo

En la **Biblioteca**, abre **Mejorar biblioteca** y pulsa **Abrir** en **Mejorar descargas de YouTube**.

Abrir la página no lee ni escribe nada. No se reemplaza nada hasta que pulses **Iniciar** (o actives **Seguir cada noche**).

## Qué encuentra

- **Canciones que Downtify descargó de YouTube o YouTube Music.** Downtify recuerda de dónde vino cada descarga.
- **Canciones con pérdida más antiguas sin fuente conocida** (descargadas antes de que Downtify lo anotara). Cada una se revisa **una vez**, escuchando dónde se cortan sus frecuencias altas y cómo se hizo: una conversión de YouTube, o un corte hacia los 16 kHz, delata un origen de baja calidad diga lo que diga la etiqueta. Hace falta FFmpeg en el servidor; sin él, solo se mejoran las canciones cuya fuente de YouTube se conoce.

Las canciones de Soulseek, Deemix o de una carpeta de música no se tocan, ni tampoco los archivos sin pérdida (FLAC). Una canción cuyo sonido ya es bueno aparece en **Ya están bien** y no se vuelve a revisar.

## Cómo se mejora una canción

Para cada canción, Downtify busca en Soulseek igual que el [Informe de bitrate bajo](low-bitrate-report.md), y solo toma una copia **mejor que la calidad real de la canción** (unos 128 kbps en las canciones de YouTube): primero un MP3 a 320 kbps, luego 256 kbps o más, luego otros formatos con pérdida a 256 kbps o más. Las copias sin pérdida no se usan, y un formato de **Formatos a evitar** ([Ajustes de descarga](download-settings.md)) nunca.

Cuando la coincidencia es clara, Downtify descarga la copia y la comprueba: audio legible, la canción correcta, más o menos la misma duración, realmente mejor que tu canción, y **su propio sonido no debe delatarla también como de baja calidad**. Una copia que pasa reemplaza la canción igual que **Reemplazar** en el Informe de bitrate bajo: mismas etiquetas, portada y letras, cada lista, me gusta y valoración pasa a ella, y el archivo antiguo va a la papelera de música del administrador que pulsó **Iniciar**.

Cuando Downtify no está seguro (una coincidencia que puede ser otra versión, o una copia cuyo sonido no se puede comprobar con seguridad), la canción espera en **Para revisar**.

Las canciones se procesan de una en una, con una pausa corta entre ellas, para que las descargas conserven sus huecos.

## Ejecutarlo

- **Iniciar** empieza una ejecución en segundo plano. Puedes salir de la página; la ejecución sigue y se retoma sola tras un reinicio.
- **Detener** se detiene después de la canción en curso.
- **Seguir cada noche** trabaja en hasta 200 de las canciones que quedan, cada noche a las 3:00 (hora del servidor). Está desactivado por defecto.

Durante una ejecución, la página muestra la canción en curso y, la primera vez, cuántas canciones sin fuente conocida se han revisado. Los contadores muestran cuántas canciones se han **Encontrado**, y cuántas están **En espera**, **Mejoradas**, **No se pudieron mejorar** y **Para revisar**.

Si slskd deja de responder o se desconecta de la red de Soulseek, la ejecución se detiene y lo dice; la canción en curso se vuelve a intentar la próxima vez. No se ejecuta nada en [Modo solo biblioteca](library-only.md).

## Cuando una canción no se puede mejorar

**No se pudieron mejorar** agrupa las canciones por motivo. Cada motivo dice qué puede ayudar, a menudo un ajuste de slskd, y **Mostrar canciones** las lista. Una canción que falló no se vuelve a intentar en cada ejecución: pulsa **Reintentar** en un grupo, o **Reintentar todo**. Guardar los ajustes de slskd también permite volver a intentar estas canciones en la próxima ejecución; nada empieza solo.

| Motivo                                   | Qué puede ayudar                                                                             |
| ---------------------------------------- | -------------------------------------------------------------------------------------------- |
| **Nadie la compartía**                   | Reintentar más tarde; un **Tiempo de espera total** más largo da más tiempo a las búsquedas  |
| **Ninguna copia coincidía**              | Revisar las etiquetas de la canción; ningún ajuste cambia esto                               |
| **Coincidencia no suficiente**           | Reintentar más tarde; ningún ajuste cambia esto                                              |
| **Ninguna copia lo bastante buena**      | Menos **Formatos a evitar**                                                                  |
| **Ninguna copia mejor que la tuya**      | Nada: **Reintentar todo** lo omite                                                           |
| **La búsqueda no funcionó**              | Reintentar; un **Tiempo de espera total** más largo                                          |
| **Sin título ni artista**                | Añadirlos al archivo; **Reintentar todo** lo omite                                           |
| **La descarga no terminó**               | Reintentar más tarde; un **Tiempo de espera total** o **Tiempo de espera en cola** más largo |
| **La copia también era de baja calidad** | Reintentar: otra copia puede ser real                                                        |
| **Rechazaste la copia**                  | **Reintentar** en el grupo; **Reintentar todo** lo omite                                     |

**Tiempo de espera total** y **Tiempo de espera en cola** están en **Ajustes → Fuentes de audio → Ajuste fino de calidad y coincidencia**; **Formatos a evitar**, en **Ajustes → Descargas y archivos**. Para los demás motivos (canción o duración equivocada en la copia, la papelera de música rechaza la canción, un archivo que no se pudo escribir) la página dice qué hacer.

## Para revisar

Cada canción en **Para revisar** muestra por qué Downtify no estaba seguro y la copia encontrada: calidad, tamaño, el usuario que la comparte y cuánto coincide. **Aceptar** descarga la copia si hace falta, la comprueba y reemplaza la canción (una copia cuyo sonido muestra baja calidad se rechaza igualmente). **Rechazar** deja tu archivo como está, y la canción pasa a **No se pudieron mejorar** como **Rechazaste la copia**.

## Deshacer una mejora

**Mejoradas recientemente** lista las últimas canciones reemplazadas. Abre la **Papelera** (**Abrir la papelera**) y restaura el archivo antiguo; vuelve junto a la copia nueva. Borra la copia nueva de la Biblioteca si no la quieres.

## API

| Método | Ruta                                         | Descripción                                                                       |
| ------ | -------------------------------------------- | --------------------------------------------------------------------------------- |
| `GET`  | `/api/library/youtube-upgrade`               | Contadores, motivos, si hay una ejecución, el interruptor nocturno                |
| `GET`  | `/api/library/youtube-upgrade/files`         | Las canciones en un estado (`?status=failed`, `review`, …)                        |
| `POST` | `/api/library/youtube-upgrade/start`         | Iniciar una ejecución (`409` si slskd o la papelera de música están desactivados) |
| `POST` | `/api/library/youtube-upgrade/stop`          | Detenerse tras la canción en curso                                                |
| `POST` | `/api/library/youtube-upgrade/retry`         | Reintentar canciones fallidas (`{"reasons": [...]}` para algunos motivos)         |
| `POST` | `/api/library/youtube-upgrade/review/accept` | Aceptar la copia de una canción (`{"file": ...}`)                                 |
| `POST` | `/api/library/youtube-upgrade/review/reject` | Rechazar la copia de una canción (`{"file": ...}`)                                |
| `PUT`  | `/api/library/youtube-upgrade/nightly`       | Activar o desactivar **Seguir cada noche** (`{"on": true}`)                       |
