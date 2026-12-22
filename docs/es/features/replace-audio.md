---
icon: lucide/replace
---

# Reemplazar audio

Downtify elige automáticamente el audio de cada canción, y a veces elige el equivocado: otra canción con el mismo nombre, una versión en directo, un remix o una subida con una intro larga. **Reemplazar audio** te deja elegir la versión correcta a mano. La canción conserva su lugar en todas partes — sus playlists, archivos M3U, «me gusta» y apps vinculadas — y solo cambia el audio.

Solo los administradores pueden reemplazar audio (consulta [Usuarios e inicio de sesión](users.md#admins-and-users)).

## Reemplazar el audio de una canción

1. En la **Biblioteca**, abre el menú de la canción (clic derecho, o el botón **⋯**) y elige **Reemplazar audio…**.
2. Downtify busca «Artista - Título» en **YouTube Music** y en **YouTube** y lista lo que encuentra. Cambia la búsqueda, o pega un enlace de YouTube o YouTube Music a un vídeo o canción, para obtener exactamente la subida que quieres.
3. Elige una versión. Cada una muestra de dónde viene y cuánto dura, junto a la duración de tu archivo. Una versión a menos de 3 segundos de la duración de tu archivo aparece resaltada. El botón ↗ la abre en YouTube, para que puedas escucharla antes de elegir.
4. Pulsa **Reemplazar audio**. El reemplazo se ejecuta como una descarga: muestra su progreso en el diálogo y en la **Cola**, y el diálogo indica cuándo ha terminado.

Si falla (el vídeo no está disponible, o YouTube pide iniciar sesión — consulta [Cookies de YouTube](youtube-cookies.md)), tu archivo queda exactamente como estaba. **Reintentar** en la Cola prueba el mismo vídeo otra vez, y pegar otro enlace allí reemplaza con ese.

## Elegir un archivo de Soulseek

Con [slskd](slskd-navidrome.md) configurado, el diálogo tiene un selector **YouTube / Soulseek**. Elige **Soulseek** y Downtify busca la canción en la red; puede tardar un minuto o dos.

1. Se muestran todos los archivos de audio encontrados (hasta 60), no solo los que Downtify descargaría por su cuenta. Primero van los que tienen un nombre que encaja con la canción, marcados como **Buena coincidencia**; después, los que se pueden enviar ya, y después, los de mejor calidad.
2. Cada uno muestra su nombre y carpeta, formato y bitrate, duración, tamaño, quién lo comparte y cuántos esperan en su cola. Una duración a menos de 3 segundos de la de tu archivo aparece resaltada; si tu archivo es la versión equivocada, busca la duración de la correcta.
3. Cambia la búsqueda para probar otras palabras (con menos palabras se encuentra más), elige un archivo y pulsa **Reemplazar audio**.

Downtify descarga exactamente ese archivo con slskd y lo usa como un archivo tuyo (más abajo): tal cual si está en el formato de la canción, convertido si no. No se comprueban sus etiquetas, porque lo has elegido tú. Si quien lo comparte no acepta la descarga, o no llega a tiempo, tu archivo queda como estaba: elige otro.

## Usar un archivo de tu dispositivo

Si la versión correcta no está en YouTube (un rip de CD, una descarga de Soulseek, un archivo que alguien te envió), usa tu propio archivo:

1. En el diálogo, en **O usa un archivo de tu dispositivo**, pulsa **Elegir un archivo…** y elige el archivo de audio.
2. Pulsa **Reemplazar audio**. El archivo se sube, se comprueba que sea audio legible y recibe las etiquetas del archivo anterior.

Un archivo en el formato propio de la pista (un `.mp3` para un `.mp3`) se usa exactamente como está. Otro formato (`.mp3`, `.flac`, `.m4a`, `.ogg`, `.opus`, `.wav`, `.aiff`, `.aac` o `.webm`) se convierte al formato de la pista con la tasa de bits elegida en [Ajustes de descarga](download-settings.md), así que usa el mismo formato cuando lo tengas. También funciona en el modo solo biblioteca, porque no se descarga nada de internet.

## Las descargas no tocan un archivo reemplazado

Con **Descargar de nuevo si el archivo existe** activado, una descarga posterior de la misma canción (de otra playlist monitorizada, del seguimiento de un artista o de la descarga de una playlist) sobrescribiría tu reemplazo con lo que encuentre la búsqueda automática. Por eso Downtify recuerda cada archivo cuyo audio reemplazaste, de cualquiera de las dos formas, y esa descarga lo cuenta como ya descargado. [Mejorar biblioteca](library-upgrade.md) tampoco cambia su audio; su portada, letras y etiquetas se pueden seguir mejorando.

El diálogo indica cuándo el audio de una pista se reemplazó a mano. **Dejar que las descargas lo reemplacen** lo quita para ese archivo.

## Qué permanece igual

- **El archivo.** El audio nuevo se escribe en la misma ruta, en el mismo formato: un `.mp3` sigue siendo MP3 (con la tasa de bits elegida en [Ajustes de descarga](download-settings.md)), un `.flac` sigue siendo FLAC, y así sucesivamente. Así, toda playlist, archivo M3U, canción favorita, entrada de Navidrome y app vinculada que apunta al archivo sigue apuntando a él.
- **Las etiquetas.** Título, artistas, álbum, número de pista, año, carátula, letra incrustada y todas las demás etiquetas se copian del archivo antiguo al audio nuevo tal cual. El archivo auxiliar `.lrc` no se toca. La letra sincronizada se ajustó al audio antiguo: si la versión nueva empieza en otro punto, puede desfasarse.
- **La fecha.** El archivo conserva su fecha de modificación, así que no salta al principio de «Añadido recientemente».

Solo se pueden reemplazar archivos `.mp3`, `.flac`, `.m4a`, `.ogg` y `.opus` — los formatos que escribe Downtify.

## Cómo funciona

El vídeo elegido se descarga junto al archivo con un nombre temporal que la biblioteca ignora (`<nombre>.downtify-upgrade.<ext>`), se convierte al formato del archivo, se comprueba que sea audio legible, se le dan las etiquetas del archivo antiguo y solo entonces se mueve sobre el antiguo. La API está en la [referencia de la API](../api-reference.md#get-apilibraryreplacecandidates).
