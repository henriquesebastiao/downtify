---
icon: lucide/share-2
---

# slskd y Navidrome

Dos integraciones opcionales para bibliotecas autoalojadas:

- **[slskd](https://github.com/slskd/slskd)** — descarga canciones de la red Soulseek a través de tu propio servidor slskd, como una fuente de audio extra junto a YouTube Music y YouTube.
- **[Navidrome](https://www.navidrome.org/)** — refleja en Navidrome las playlists que descargas, para que aparezcan en cualquier cliente Subsonic.

Ambas vienen desactivadas por defecto y se configuran en **Ajustes**.

## Fuentes de audio y orden de alternativas

**Ajustes → Fuentes de audio** es una lista ordenada. Toca una fuente para añadirla o quitarla; con más de una seleccionada, usa las flechas para reordenarlas. Cada canción prueba las fuentes en ese orden y se detiene en la primera que da audio:

| Fuente | Qué hace |
|--------|-------------|
| **YouTube Music** | La predeterminada. Busca en YouTube Music y recurre a YouTube estándar cuando no hay coincidencia aceptable — consulta [Cómo funciona](../how-it-works.md#fallback-to-standard-youtube). |
| **YouTube** | Busca solo en YouTube estándar. |
| **SoundCloud** | Desactivada por defecto. Busca en SoundCloud y descarga la canción exacta de un enlace de SoundCloud pegado — [SoundCloud](soundcloud.md). |
| **slskd** | Busca en Soulseek a través de slskd y descarga el archivo que mejor coincida. |

Activar slskd lo pone primero en la lista. Si slskd acaba siendo la única fuente, YouTube Music y YouTube se siguen probando después de él, así que una canción que slskd no encuentra se descarga igualmente. La cola de descargas muestra qué fuente sirvió cada canción.

## slskd

### Configuración

1. Ejecuta slskd y crea una clave de API para Downtify (consulta la documentación de slskd).
2. Monta la carpeta de descargas de slskd en el contenedor de Downtify — la misma carpeta del host en la que escribe slskd. Consulta [Docker Compose → Con slskd](../getting-started/docker-compose.md#with-slskd-soulseek).
3. En **Ajustes → slskd (Soulseek)**, activa slskd y rellena:
    - **URL de slskd** — p. ej. `http://slskd:5030` cuando ambos contenedores comparten una red de Docker.
    - **Clave de API**.
    - **Carpeta de descargas** — la ruta *dentro del contenedor de Downtify* donde está montada esa carpeta (por defecto `/slskd`), no la ruta del host.

Guardar se rechaza con un mensaje de error si slskd está activado sin URL o clave de API.

### Probar la conexión

Pulsa **Probar conexión** bajo los campos para comprobarlos antes de guardar — usa lo que está escrito en el formulario, guardado o no, y no cambia nada. Informa de:

| Resultado | Qué significa |
|--------|---------------|
| **Conectado a slskd 0.21.4.** | La dirección es correcta y la clave de API fue aceptada |
| **slskd ha iniciado sesión en Soulseek.** / **no ha iniciado sesión** | Si el propio slskd está conectado a la red Soulseek. Si no lo está, las búsquedas no encuentran nada hasta que lo esté — un aviso, ya que los ajustes en sí son correctos |
| **Downtify puede leer `/slskd`.** / **no puede leer** | Si la carpeta de descargas de arriba existe dentro de *este* contenedor y es legible. La causa habitual de un aviso es una carpeta que no está montada — consulta [Configuración](#setup) |
| **slskd rechazó la clave de API.** | El servidor respondió, pero no a esta clave |
| **No se puede alcanzar … / no respondió a tiempo.** | Dirección o puerto erróneos, el servidor está caído o no es alcanzable desde el contenedor de Downtify |
| **No parece slskd.** | Algo respondió, pero no slskd — a menudo un puerto erróneo, o una ruta base que falta en la dirección |
| **El certificado HTTPS no es de confianza.** | Usa `http://` en tu propia red, o un certificado de una autoridad de confianza; Downtify no omite la comprobación de certificados |

Editar cualquier campo borra el último resultado, ya que ya no describe lo que hay en el formulario. El botón sigue desactivado hasta que se rellenan la dirección y la clave.

### Cómo se asocia una canción

Downtify busca en slskd con el título y el artista de la canción y ordena los resultados según lo bien que el nombre de archivo y la duración coinciden con la canción. Cuáles de los archivos coincidentes puede elegir, y en qué orden, lo define la [escalera de calidad](#the-quality-ladder). En cada paso prueba hasta **Intentos de candidatos** archivos (5 por defecto), uno tras otro. Cuando termina una transferencia, Downtify comprueba las etiquetas y la duración del archivo con la canción antes de conservarlo. Un archivo cuyo nombre o carpeta nombra otra versión de la canción —un mix, edit, dub, VIP, mashup, demo, session o versión acústica como `(Josh Harris Mix)` o `(Radio Edit)`— se omite, salvo que el propio título, álbum o artista de la canción tenga esa palabra; `(Original Mix)`, `(Album Version)`, las remasterizaciones y las carpetas de ediciones como `Hot Fuss (Deluxe Version)` se conservan.

Si no aparece nada aceptable, la transferencia no termina dentro del límite de tiempo de su paso, o se queda en cola en el otro usuario sin avanzar durante más del **Tiempo de espera en cola**, Downtify pasa a la siguiente fuente de audio.

Cuando varias personas comparten archivos igual de buenos de una canción, se pide primero a la que tiene la subida más rápida.

### Álbumes enteros de una vez

Cuando slskd es tu primera fuente de audio y un [artista vigilado](playlist-monitor.md) tiene un lanzamiento con tres o más canciones por descargar, Downtify busca en Soulseek una sola vez el álbum entero. Elige la carpeta que tiene la mayor parte (al menos la mitad de las canciones que faltan, en las franjas de la búsqueda normal) y toma las canciones de ahí. Así hacen falta muchas menos búsquedas, y el álbum viene de una persona en lugar de una docena.

Cada archivo se comprueba como cualquier otro. Una canción que esa carpeta no tiene, o que no llega, viene de otro archivo encontrado o se busca por separado.

### La escalera de calidad

**Ajustes → Descargas y archivos → Calidad de slskd** decide qué archivos de Soulseek puede elegir slskd. Los archivos se clasifican en niveles según cómo suenan. Cada número significa «suena como un MP3 a este bitrate», y los demás formatos se convierten con una tabla integrada, así que todo se edita en términos de MP3. El grupo se muestra siempre y se aplica en cuanto activas slskd.

| Nivel | Suena como MP3 | Ejemplos |
|-------|----------------|----------|
| **Sin pérdida** | — | FLAC, WAV, AIFF, APE, WavPack y ALAC (un `.m4a` por encima de 500 kbps) |
| **Alta** | 300 kbps o más | MP3 320, AAC 320 |
| **Media** | 240–299 kbps | MP3 256, AAC 256, MP3 V0 (promedia unos 245) |
| **Baja** | 180–239 kbps | MP3 192–224, AAC 192 |
| **Pobre** | 96–179 kbps | MP3 96–160 |
| **Basura** | menos de 96 kbps | Todo lo inferior |
| **Desconocida** | sin bitrate informado | Archivos cuyo usuario no comparte el bitrate |

Un archivo de bitrate variable (VBR) supera el bitrate mínimo de un nivel al 85 % de este, por eso un MP3 V0 cuenta como Media. MP3, M4A/AAC y OGG Vorbis cuentan 1:1; Opus cuenta 1,6 veces (Opus 160 suena como MP3 256). Pulsa **Editar por formato** para ver y cambiar el bitrate mínimo de cada nivel en los kbps propios de cada formato; una celda vacía sigue la lista de niveles.

La lista va del mejor nivel al peor:

- Marca un nivel para aceptarlo. Un nivel sin marcar no se usa nunca. **Sin pérdida**, **Basura** y **Desconocida** están desactivados por defecto.
- Dos líneas dividen la lista y puedes mover cada una con las flechas. Encima de **Buscar más a fondo antes de bajar de esta línea** está la **Búsqueda normal**: el nivel marcado más alto es el objetivo y el más bajo por encima de la línea es el mínimo.
- Entre las dos líneas está el **Último recurso**. Solo se prueba cuando la búsqueda normal no encontró nada y, si **Buscar más a fondo** está activado, tras buscar más a fondo: se vuelve a buscar con más formas de formular la búsqueda, y cada una de esas búsquedas dura más y acepta más respuestas.
- En **YouTube (siguiente fuente)** la canción pasa a la siguiente fuente del [orden de fuentes](#audio-sources-and-fallback-order). Los niveles por debajo de esta línea son la **Reserva**: se usan solo cuando las fuentes posteriores tampoco encuentran la canción. Una descarga de YouTube que falla tras encontrar coincidencia no vuelve a slskd.
- Si slskd es la única fuente, los niveles de reserva simplemente siguen al último recurso.

La lista **Formatos** contiene MP3, M4A, OGG, Opus y los formatos sin pérdida. Marca los que aceptas y ordénalos con las flechas (al menos uno queda marcado): dentro de cada nivel, los formatos se prueban en ese orden. Por defecto manda el nivel, así que se prueban todos los formatos del mejor nivel antes de pasar al siguiente. **Punto de partida** rellena toda la escalera: **Con pérdida (recomendado)** o **Sin pérdida primero** (Sin pérdida marcado, FLAC primero); pone **Personalizado** en cuanto cambias algo. **Probar primero el bitrate más alto** elige el bitrate más alto dentro de un nivel y un formato, en lugar del nombre de archivo más parecido.

La escalera por defecto es: Alta y Media, luego la línea **Buscar más a fondo**, luego Baja, luego la línea **YouTube**, luego Pobre, con los formatos MP3, M4A, OGG y Opus en ese orden. La canción se busca en Alta y Media. Si no aparece, slskd busca más a fondo y acepta Baja. Después la canción pasa a YouTube, y Pobre solo se usa si YouTube tampoco la encuentra.

Cada paso tiene su propio límite de tiempo, para que una búsqueda normal lenta no gaste el tiempo de los pasos siguientes:

| Paso | Límite de tiempo |
|------|------------------|
| **Búsqueda normal** | 10 minutos por defecto, desde que la canción recibe un hueco de descarga |
| **Buscar más a fondo + último recurso** | 5 minutos por defecto |
| **Niveles de reserva** | 3 minutos por defecto; usa los resultados ya encontrados, sin nueva búsqueda |

**Tiempo de espera en cola** e **Intentos de candidatos** están en el mismo grupo. Un usuario que ya tuvo la canción en cola en un paso anterior se omite en los siguientes.

::: info Dónde está YouTube en los niveles
La lista de niveles marca **Lo mejor de YouTube ≈ aquí**, entre Media y Baja.

- **Lo que descarga YouTube:** Opus a unos 130–160 kbps, que suena más o menos entre Media y Baja.
- **Tras convertirlo a «MP3 320»:** sigue sonando a Media o Baja, o un poco peor, y ocupa más espacio.
- **Así que:** un archivo de Soulseek de nivel Baja o inferior no suena mejor que el de YouTube. La razón para aceptarlo es que es mucho más probable que sea la canción correcta. Pon la línea de YouTube donde ese intercambio deje de compensarte.
:::

::: warning «Formatos a evitar» se aplica además
[Formatos a evitar](download-settings.md#formats-to-avoid) en **Ajustes → Descargas y archivos** se aplica a todas las descargas, también a las de slskd, además de la lista de formatos. Un formato marcado en la escalera pero incluido allí no se elige nunca, y su fila muestra **Está en Formatos a evitar: slskd lo omitirá**. Si todos los formatos marcados están evitados, slskd nunca puede elegir un archivo. Mira primero allí cuando una canción que debería estar en Soulseek no aparece. Los altavoces Sonos no pueden reproducir archivos Opus; si los usas, evita Opus allí. Un archivo `.ogg` que resulta contener Opus también se descarta cuando Opus está evitado.
:::

Cuando slskd encontró la canción pero solo en niveles que no marcaste, el panel [Por qué no se usó slskd](download-queue.md#why-slskd-wasnt-used) indica el nivel que vio (por ejemplo `found only Poor`), para que sepas qué casilla cambiar.

**Al actualizar.** Tus ajustes anteriores (prioridad de formatos, bitrates mínimos, prioridad estricta de formatos, **Permitir solo los formatos de la lista** y la regla de archivos sin bitrate) se convierten al actualizar, de modo que slskd acepta los mismos archivos que antes. Un bitrate máximo que tuvieras puesto decide si **Sin pérdida** queda desactivado. Lo que cambia es el orden de prueba: primero el mejor nivel de calidad. Si tenías la **Prioridad estricta de formatos** activada, todos los niveles del primer formato se siguen probando antes del siguiente formato (la lista muestra una nota) hasta que elijas un **Punto de partida**. Una instalación nueva empieza con la escalera por defecto.

### Cuando slskd está fuera de la red Soulseek

La página web de slskd puede estar en marcha mientras slskd está desconectado de la red Soulseek: el servidor de Soulseek está caído, o slskd se desconectó y no puede volver a iniciar sesión. Entonces slskd rechaza todas las búsquedas, y cada canción se bajaría de la siguiente fuente (YouTube Music, YouTube…) — en una cola larga o una tanda de [seguimientos de artistas](playlist-monitor.md) nuevos, miles de canciones.

Antes de buscar, Downtify pregunta a slskd si tiene sesión iniciada en Soulseek. Si no la tiene, la canción pasa directamente a la siguiente fuente, y el panel [Por qué no se usó slskd](download-queue.md#why-slskd-wasnt-used) la cuenta como **slskd estaba fuera de la red Soulseek**.

**Pausar las descargas cuando slskd no funciona** (Ajustes → Fuentes de audio → slskd, `25` por defecto) corta esa racha. Tras esa cantidad de canciones seguidas que slskd no pudo buscar (fuera de la red, inalcanzable o rechazando búsquedas), Downtify [pausa la cola de descargas](download-queue.md#pausing-and-resuming) y avisa a los canales de [notificación](notifications.md). Las canciones que slskd buscó pero no encontró no cuentan, y cualquier canción que slskd busque reinicia la cuenta.

Mientras la cola está pausada así, Downtify pregunta a slskd cada minuto y reanuda la cola cuando slskd vuelve a iniciar sesión, con un segundo mensaje. Si pulsas tú **Reanudar descargas** (o **Pausar descargas**), tomas el control: Downtify deja de esperar a slskd. Tras un reinicio la cola sigue pausada hasta que la reanudes. `0` lo desactiva.

### Limitar las búsquedas

El servidor de Soulseek puede bloquear durante unos 30 minutos una cuenta que busca demasiado. Una canción puede necesitar ocho búsquedas o más, así que muchos [artistas vigilados](playlist-monitor.md) nuevos a la vez pueden superar con creces lo que acepta el servidor.

**Búsquedas cada 220 segundos** (Ajustes → Fuentes de audio → slskd, `34` por defecto) es cuántas búsquedas inicia Downtify en ese tiempo, sumando todas las descargas, vigilancias y tareas de mantenimiento. Una canción por encima del límite muestra **waiting to search** hasta que le toca; no pasa a la siguiente fuente y la espera no cuenta para su límite de tiempo. Así, los lotes grandes tardan más. `0` desactiva el límite. Las búsquedas hechas en el propio slskd, o por otro programa que lo use, no se cuentan: baja el número si las hay.

### Dejar los archivos en su sitio

Con **Dejar los archivos de slskd en su sitio** activado (lo predeterminado), el archivo descargado se queda en la carpeta de slskd: Downtify escribe allí mismo los metadatos, la portada y la letra y lo registra en la biblioteca con una ruta `slskd/…`. La Biblioteca, el reproductor y los archivos M3U usan esa ruta, y se sirve a través de `/media/slskd/…`.

Desactívalo para copiar el archivo junto a tus otras descargas, siguiendo tu plantilla de nombre de archivo y los ajustes de [organización de archivos](file-organization.md).
La transferencia en sí queda en la carpeta de slskd; [Almacenamiento y uso](storage-usage.md#the-library-not-its-working-copies) cuenta esas copias aparte de la biblioteca, como *copias de trabajo de slskd*, para que veas cuánto espacio ocupan.

::: info
Los archivos de slskd conservan su formato original — no se transcodifican al formato elegido en Ajustes.
:::

## Navidrome

### Configuración

1. Asegúrate de que la carpeta de música de Navidrome incluya la carpeta de descargas de Downtify (y la carpeta de slskd, si dejas los archivos de slskd en su sitio). Navidrome solo puede añadir canciones a una playlist una vez las ha escaneado.
2. En **Ajustes → Navidrome**, activa Navidrome e introduce su URL, usuario y contraseña.
3. Opcionalmente, añade un usuario y una contraseña de **admin**. Downtify entonces le pide a Navidrome que escanee la biblioteca antes de asociar canciones nuevas, en lugar de esperar al escaneo programado del propio Navidrome.

### Probar la conexión

Pulsa **Probar conexión** bajo los campos para comprobarlos antes de guardar — usa lo que está escrito en el formulario, guardado o no, y no cambia nada. Informa de:

| Resultado | Qué significa |
|--------|---------------|
| **Conectado a navidrome 0.53.3.** | La dirección es correcta y el usuario y la contraseña fueron aceptados |
| **Esta cuenta puede iniciar escaneos de la biblioteca.** | La cuenta usada para los escaneos es admin. Es el usuario admin que rellenaste, o el normal cuando lo dejaste vacío |
| **Esta cuenta no puede iniciar escaneos de la biblioteca.** | Navidrome solo deja a los admins iniciar un escaneo, y no lo dice cuando Downtify lo intenta — las canciones nuevas simplemente aparecen tarde. Rellena un usuario y una contraseña de admin |
| **La cuenta de admin no es admin.** | El inicio de sesión de admin que introdujiste funciona, pero pertenece a un usuario normal |
| **Navidrome rechazó el usuario o la contraseña de admin.** | El inicio de sesión de la cuenta de escaneo es erróneo; el principal se informa por separado |
| **Navidrome oculta dónde están sus archivos.** | Navidrome responde con una ruta inventada (artista del álbum / álbum / número - título) salvo que *Report Real Path* esté activado para el reproductor de Downtify, así que las canciones solo se emparejan por título y algunas se quedan fuera de las listas sin avisar. En Navidrome abre **Players**, edita el que lleva el nombre de cliente de Downtify (`Downtify` por defecto) y activa **Report Real Path**. La comprobación mira las primeras canciones de la biblioteca, así que con una biblioteca vacía se omite |
| **Navidrome rechazó el usuario o la contraseña.** | El servidor respondió, pero no a este inicio de sesión |
| **No se puede alcanzar … / no respondió a tiempo.** | Dirección o puerto erróneos, el servidor está caído o no es alcanzable desde el contenedor de Downtify |
| **No parece Navidrome.** | Algo respondió, pero no la API Subsonic — a menudo un puerto erróneo, o una URL base que falta en la dirección |
| **El certificado HTTPS no es de confianza.** | Usa `http://` en tu propia red, o un certificado de una autoridad de confianza; Downtify no omite la comprobación de certificados |

Los derechos de escaneo solo se consultan — probar nunca inicia un escaneo. Editar cualquier campo borra el último resultado, y el botón sigue desactivado hasta que se rellenan la dirección, el usuario y la contraseña.

::: info No se devuelve nada a la página
La respuesta lleva solo lo que se encontró — una versión, una ruta, un estado — nunca tu contraseña ni la petición que hizo Downtify.
:::

### Sincronización de playlists

El reflejo lo configuran los admins (Ajustes → Navidrome); las cuentas normales no pueden crear espejos, aunque sus descargas se reflejan como las de cualquiera una vez activada la integración.

Con **Crear playlists en Navidrome** activado, Downtify crea (o actualiza) una playlist de Navidrome con el mismo nombre después de:

- terminar la descarga de una playlist de Spotify,
- que un barrido del [Monitor de playlists](playlist-monitor.md) añada canciones,
- borrar canciones de la Biblioteca, o [reparar las rutas de la biblioteca](library-catalog.md#fix-library-paths).

Las canciones se asocian a las de Navidrome primero por ruta, luego por etiquetas. **Hacer públicas las playlists de Navidrome** controla la visibilidad de la playlist en Navidrome.

::: warning Se borran los archivos cuyas etiquetas no coinciden con la playlist
Cuando se actualiza una playlist (tras borrados, **Reparar rutas de la biblioteca** o **Descargar las que faltan** en una playlist ya completa), un archivo de la biblioteca registrado para una canción de Spotify se **borra del disco** si su título/artista incrustados claramente no coinciden con esa canción — Downtify lo trata como una descarga equivocada. Tenlo en cuenta si editas etiquetas a mano.
:::

### Cuando falta una canción en una playlist de Navidrome

Los administradores pueden abrir **Detalles de la canción** desde el menú de una canción en la Biblioteca. Muestra lo que Downtify guardó sobre el archivo: dónde está en el servidor, sus etiquetas, su canción de Spotify, qué fuente la descargó, en cuántos seguimientos está y el ID de canción de Navidrome guardado. **Comprobar en Navidrome ahora** hace las mismas búsquedas que la sincronización de playlists y lista las canciones que ofreció Navidrome, con las comprobaciones que pasó cada una (ruta, título, artista, duración) y cómo se hizo la coincidencia, o por qué no la hubo. Si Navidrome no encontró nada, puede que aún no haya escaneado la carpeta; si todas las canciones fallan la comprobación de ruta, consulta *Navidrome oculta dónde están sus archivos* más arriba.

### Portada de la playlist

Nada que configurar: con [Guardar la portada de la playlist](playlist-cover-art.md) activado, Navidrome recoge el `.jpg` que Downtify escribe junto al M3U de la playlist como **imagen auxiliar (sidecar)** — su propia forma de resolver la imagen de las playlists — siempre que su carpeta de música cubra ese archivo. Downtify no hace ninguna llamada a la API para ello.

## Descargas de playlists

La página **Biblioteca** lista las playlists de Spotify que has descargado con Downtify en **Descargas de playlists**. Expándela para ver, de cada playlist, cuántas canciones están en tu biblioteca frente a la lista actual de canciones de Spotify. Desde ahí puedes:

- **Descargar las que faltan** — pone en cola solo las canciones que aún no están en tu biblioteca.
- **Reproducir** las canciones ya descargadas.
- Expandir una playlist para ver y descargar canciones que faltan una a una.
- **Eliminar** la playlist — consulta abajo.

### Eliminar una playlist

Eliminar una playlist (desde este panel, o con **Eliminar playlist** junto al filtro de playlists de la Biblioteca) borra del disco todas las canciones registradas en ella — **incluidas las canciones que otras playlists también contienen** — además de su archivo M3U y la [portada](playlist-cover-art.md) guardada a su lado, y deja de seguirla. Las demás playlists que compartían esas canciones tienen su M3U y su playlist de Navidrome reescritos en segundo plano.
