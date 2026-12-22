---
icon: lucide/eye
---

# Monitor de playlists

El Monitor de playlists vigila tus playlists favoritas de Spotify, de Deezer (las públicas) y de YouTube Music — y los artistas que sigues — y descarga automáticamente las canciones y los lanzamientos nuevos según aparecen, sin que tengas que hacer nada.

Hay dos tipos de vigilancia, cada uno en su pestaña de la página Monitor (**Playlists** y **Artistas**, en `/monitor/playlists` y `/monitor/artists`):

| Vigilancia | Pega | Descarga |
|-------|-------|-----------|
| **Playlist** | La URL de una playlist de Spotify, de una playlist pública de Deezer o de YouTube Music | Todas las canciones de la playlist, y luego cualquiera añadida más tarde |
| **Artista** | La URL de un **artista** de Spotify, o de un artista de YouTube Music | Toda la discografía del artista, y luego cada lanzamiento nuevo |

Cada vigilancia muestra bajo su nombre el enlace que sigue, y una insignia **Spotify**, **Deezer** o **YouTube Music** con el servicio desde el que se añadió.

Consulta [Vigilancia de artistas](#artist-watch) para ver cómo funcionan.

Las vigilancias pertenecen a quien las creó: cada cuenta sigue sus propias playlists y artistas (la misma URL vigilada dos veces se barre dos veces), y un barrido atribuye sus descargas al dueño de la vigilancia. Un admin ve todas.

## Cómo funciona

Downtify mantiene una tarea en segundo plano que se ejecuta cada 60 segundos. En cada barrido comprueba si cada vigilancia activa debe inspeccionarse ya (según su intervalo configurado). Cuando le toca a una *playlist*, Downtify:

1. Obtiene la lista completa de canciones de Spotify, Deezer o YouTube Music
2. La compara con el conjunto de canciones ya descargadas
3. Descarga las canciones nuevas con el mismo pipeline que una descarga manual
4. Actualiza el archivo M3U de la playlist (si la generación de M3U está activada)

La primera comprobación, que empieza en cuanto añades la vigilancia, descarga todo lo que ya hay en la playlist; las siguientes descargan solo lo añadido desde entonces. Lo «ya descargado» se registra en una pequeña base de datos SQLite (`downtify_monitor.db` en `/data`; con PostgreSQL, en la base de datos PostgreSQL), no mirando la carpeta de descargas — así que mover un archivo descargado a otro sitio del disco (a tu propia organización de biblioteca, otra unidad, donde sea) **no** hace que Downtify crea que falta y lo vuelva a descargar en la siguiente comprobación.

Un barrido aparte se ejecuta cada hora y comprueba si el archivo de cada canción descargada sigue ahí. Los archivos realmente borrados (a diferencia de los movidos) se olvidan en ese momento, así que la canción vuelve a poder descargarse — en la siguiente comprobación de la vigilancia tras ese barrido horario, no al instante.

Una vigilancia nunca se comprueba dos veces a la vez. Añadir una vigilancia inicia su primera comprobación de inmediato; si esa comprobación sigue descargando cuando llega el siguiente barrido programado, el barrido omite la vigilancia en lugar de iniciar una segunda descarga solapada de las mismas canciones.

## Añadir una playlist

1. Abre **Monitor** en la barra lateral (en el móvil: **Más → Monitor**) y quédate en la pestaña **Playlists**
2. Pega la URL de una playlist:
    - Spotify: `https://open.spotify.com/playlist/…`
    - Playlist pública de Deezer: `https://www.deezer.com/playlist/…` (los enlaces con prefijo de idioma también sirven)
    - YouTube Music: `https://music.youtube.com/playlist?list=…` (un enlace `www.youtube.com/playlist?list=…` también sirve)
3. Elige un intervalo de comprobación (de 15 minutos a una vez al mes)
4. Haz clic en **Vigilar playlist**

Cada pestaña tiene su propio cuadro. Pegar un enlace de artista en la pestaña Playlists (o de playlist en Artistas) no añade nada: la página dice qué tipo de enlace es y se ofrece a moverlo a la pestaña correcta.

También puedes empezar a vigilar desde la página de una playlist: pega su enlace en la barra de búsqueda y usa **Vigilar canciones nuevas** (o **Vigilar lanzamientos nuevos** en un artista de YouTube Music). Las playlists descargadas en la Biblioteca ofrecen la misma acción en su menú **⋯**. Las vigilancias añadidas así usan un intervalo de 6 horas — cámbialo en la página Monitor.

## Playlists de Deezer

Las playlists públicas de Deezer se vigilan como cualquier otra: pega el enlace en la pestaña **Playlists**, usa **Vigilar canciones nuevas** en la página de la playlist, o elige **Vigilar canciones nuevas** en el menú **⋯** de la tarjeta de una playlist en [Listas de éxitos](charts.md). No hace falta una cuenta de Deezer, y se obtienen todas las canciones, por larga que sea la playlist. Las canciones se descargan con tus [fuentes de audio](download-settings.md) como cualquier otro enlace de Deezer, y la playlist recibe su archivo M3U, su portada y su entrada en la Biblioteca como una de Spotify — incluso con los archivos M3U desactivados, la Biblioteca recuerda qué canciones le pertenecen. Solo se pueden vigilar playlists públicas, y el enlace de un **artista** de Deezer se puede descargar pero no vigilar.

## Mixes de Spotify hechos para ti

Los Daily Mix, Descubrimiento semanal, Radar de Novedades, los mixes de estado de ánimo, género, década y artista, las radios y En bucle los crea Spotify para una sola persona. Su enlace abre la versión de esa persona solo mientras tiene la sesión iniciada en Spotify. Downtify lee Spotify sin cuenta (nunca pide tu inicio de sesión de Spotify), así que con estos enlaces recibe la versión que Spotify muestra a quien no ha iniciado sesión, a menudo con canciones completamente distintas. Vigilar uno descarga esas canciones, no las tuyas.

Downtify reconoce estas listas por su id y:

- pregunta antes de vigilar una (**Vigilar de todos modos** sigue con la versión sin sesión);
- muestra un aviso en la página del enlace, encima de sus canciones;
- marca la vigilancia de una con la insignia **Mix personal** junto a **Spotify** en la página Monitor y en la página de la vigilancia.

Para quedarte con tu versión, copia sus canciones a una lista tuya en Spotify (selecciona todas, **Añadir a playlist**) y vigila esa lista: una lista creada por ti es igual para todos. Las listas editoriales como Today's Top Hits o "This Is …" también son iguales para todos y no se marcan.

O deja que el [Compañero de Spotify](spotify-companion.md) lea tu propia versión: una extensión opcional del navegador que funciona donde tienes la sesión de Spotify iniciada, así tu sesión de Spotify nunca llega a Downtify.

### Playlists privadas de Spotify

Spotify solo muestra una playlist privada a quien tiene la sesión iniciada y puede verla; sin sesión, su enlace parece el de una playlist borrada. Downtify lo indica cuando pegas o vigilas una. Haz pública la playlist en Spotify (**…** → **Hacer pública**) o activa el [Compañero de Spotify](spotify-companion.md#private-playlists), que la lee desde un navegador donde tienes la sesión iniciada.

Si ya vigilabas un mix, su página **Actividad y canciones** (ver [abajo](#activity-and-storage-per-watch)) lista las canciones que trajo, para que encuentres y borres las que no corresponden.

## Playlists de YouTube Music

Usa una playlist de YouTube Music para canciones que no están en Spotify: remixes, directos, versiones, subidas de canales promocionales. Cada canción se descarga del **vídeo exacto de la playlist**. Downtify no vuelve a buscarlo, así que lo que obtienes es lo que añadiste a la playlist.

- **Se obtienen todas las canciones**, por larga que sea la playlist. Los vídeos eliminados o privados se omiten.
- **Las canciones que YouTube Music marca en gris se descargan igualmente.** Las playlists hechas por conversores e importadores (Soundiiz, TuneMyMusic y similares) suelen listar canciones como subidas normales de YouTube que YouTube Music muestra como no disponibles y sin id de canción. Downtify encuentra el vídeo a partir de la miniatura de la entrada y lo descarga como cualquier otro, así que una playlist así no sale vacía. Un vídeo realmente eliminado o hecho privado no se puede descargar: cuando YouTube Music lo marca así, se omite, y cuando solo da una miniatura, la canción aparece como fallida en la cola.
- **Artista y título salen del título del vídeo.** Muchas entradas de playlist son subidas acreditadas al canal que las publicó (p. ej. `MrSuicideSheep`), y el crédito real está en el título, como `Bronze Whale - Patterns`. Para todo lo que no es un lanzamiento de catálogo, Downtify separa `Artista - Título` en el nombre del archivo y las etiquetas. También quita sufijos como `(Official Video)` o `[Lyrics]`. La parte tras el guion que nombra una versión (`Yellow - Live at Glastonbury`) se queda en el título. Las canciones de catálogo (audio oficial, o cualquier cosa archivada bajo un álbum) conservan el artista y el título propios de YouTube Music.
- **No todo enlace `list=` es una playlist.** El enlace `OLAK5uy_…` de un álbum se sigue descargando como álbum. Un enlace `watch?v=…&list=…` es la única canción que estaba sonando. Una mezcla de radio (`list=RD…`) no tiene una lista fija de canciones y no se puede vigilar.

## Vigilancia de artistas

En lugar de armar una playlist por artista, pega un enlace de artista y Downtify sigue todo su catálogo. Añade uno desde la pestaña **Artistas** de la página Monitor — pega la URL, elige un intervalo, haz clic en **Vigilar artista**. Las vigilancias de artistas muestran un número de lanzamientos en lugar de un número de canciones.

URL aceptadas:

- Una URL de artista de Spotify (`https://open.spotify.com/artist/…`)
- Una URL de artista de YouTube Music, por canal (`https://music.youtube.com/channel/UC…`) o por handle (`https://music.youtube.com/@HenriqueeJuliano`)

Un handle se resuelve al canal del artista cuando añades la vigilancia, así que el mismo artista pegado por handle y por URL de canal se reconoce como una sola vigilancia. Un handle que no pertenece a un artista de YouTube Music se rechaza.

En cada barrido, Downtify lista la discografía del artista, la compara con los lanzamientos que ya ha procesado y descarga todas las canciones de lo que sea nuevo. Un barrido en régimen estable cuesta una sola petición — las listas de canciones solo se obtienen para lanzamientos que no ha visto antes.

::: info Por qué la discografía viene de YouTube Music
El embed público de Spotify expone el nombre de un artista y una vista previa de sus canciones más populares, pero **no** su discografía — leerla exigiría credenciales de la API de Spotify, que Downtify deliberadamente no usa. Así que un enlace de artista de Spotify se resuelve a su nombre y se asocia al mismo artista en YouTube Music, que es también de donde se obtiene el audio. La ventaja: todo lanzamiento que Downtify puede ver es uno que realmente puede descargar. El inconveniente: el enlace sigue al artista de YouTube Music con exactamente ese nombre (sin importar mayúsculas ni signos), la mejor coincidencia de YouTube Music cuando varios lo comparten. Con un nombre común, comprueba que la vigilancia es el artista que querías y, si no, pega directamente la URL del artista de YouTube Music. Un artista de Spotify cuyo nombre exacto no tiene ningún artista de YouTube Music solo se puede añadir así: Downtify no adivina.
:::

::: warning El primer barrido descarga todo el catálogo antiguo
Añadir un artista pone en cola **todos** sus lanzamientos, que para un artista prolífico pueden ser cientos de álbumes y sencillos. Define la **[Pausa entre descargas](download-settings.md#delay-between-downloads)** antes de añadir un lote de artistas, o es muy probable que te limiten el ritmo — o activa **Solo lanzamientos nuevos** (abajo) para saltarte por completo el catálogo antiguo.
:::

### Elegir qué descargar

Bajo el cuadro de enlace de la pestaña **Artistas** (y en el diálogo **Editar** de una vigilancia), dos opciones deciden qué descarga una vigilancia de artista:

| Opción | Qué hace |
|--------|--------------|
| **Descargar: Álbumes / Sencillos / EP** | Solo se descargan los lanzamientos de los tipos marcados. Los tres vienen activados por defecto; al menos uno debe seguir activado. El tipo es la propia etiqueta de YouTube Music para cada lanzamiento — un lanzamiento que no etiqueta cuenta como álbum. |
| **Solo lanzamientos nuevos** | Se omite todo lo que el artista ya había publicado cuando empieza la vigilancia; solo se descarga lo que salga después. Desactivado por defecto. |

Cómo se comportan cuando las cambias después:

- **Activar un tipo** descarga los lanzamientos de ese tipo la próxima vez que se comprueba la vigilancia — también su catálogo antiguo, salvo que **Solo lanzamientos nuevos** esté activado (entonces solo los publicados desde que empezó la vigilancia, o desde que se activó la opción). Los lanzamientos de un tipo desactivado nunca se registran, así que no se pierde nada por desactivar un tipo durante un tiempo.
- **Activar Solo lanzamientos nuevos** en una vigilancia existente registra como omitido todo lo publicado hasta ese momento; los lanzamientos ya descargados se quedan como están.
- **Desactivarla** descarga en la siguiente comprobación los lanzamientos que omitió (de los tipos marcados).
- Guardar cualquiera de las dos opciones en el diálogo **Editar** comprueba la vigilancia al instante, en lugar de esperar a su siguiente comprobación programada.

«Omitir» los lanzamientos existentes requiere un vistazo correcto a la discografía del artista: si YouTube Music devuelve una lista vacía (lo cual suele ser más un contratiempo que un artista sin nada publicado), no se registra nada y la siguiente comprobación lo intenta de nuevo, así que una respuesta mala nunca puede hacer que el catálogo antiguo se descargue después. Apuntar una vigilancia de **Solo lanzamientos nuevos** a otro artista omite el catálogo antiguo de ese artista del mismo modo.

La lista del Monitor muestra los filtros de una vigilancia bajo su enlace cuando no son los predeterminados (p. ej. **Álbumes** · **Solo nuevos**).

Un lanzamiento solo se registra como procesado cuando todas sus canciones están resueltas, así que una canción que falla por un error transitorio se reintenta en el siguiente barrido en lugar de omitirse para siempre. Las canciones que ya se descargaron nunca se obtienen dos veces.

Las vigilancias de artistas no generan archivos M3U — las canciones se organizan según tus ajustes de [organización de archivos](file-organization.md) y no como una playlist.

### Artistas sugeridos

Debajo de la lista de vigilancias de artistas, la pestaña **Artistas** sugiere artistas para seguir, en dos listas:

| Lista | Quién aparece |
|-------|---------------|
| **Según lo que escuchas** | Los artistas que más escuchas: tus propias escuchas, las que cuenta [Descubrir](discover.md). Las escuchas recientes cuentan más: el peso de una escucha se reduce a la mitad cada 45 días, así que un artista que escuchaste mucho el año pasado queda por debajo de uno que escuchas a diario ahora. |
| **Según tu biblioteca** | Los artistas con más pistas, y luego más álbumes, de la biblioteca que ves. |

Se dejan fuera los artistas que ya vigilas (también las vigilancias en pausa) y los nombres de recopilatorios como **Various Artists**. Cada lista muestra 20 artistas a la vez; **Mostrar más** carga los siguientes. Las listas son solo tuyas, también para un admin: las escuchas de otra cuenta nunca aparecen. Un artista que un admin ocultó a los usuarios queda fuera de las listas de un usuario, como queda fuera de su Biblioteca.

Cargar las listas no busca nada. **Seguir** busca el nombre en YouTube Music, donde una vigilancia de artista sigue al artista:

- cuando exactamente un artista de allí tiene ese nombre, la vigilancia se añade enseguida, con el intervalo y las opciones **Descargar** / **Solo lanzamientos nuevos** elegidos en el cuadro de arriba;
- si no (homónimos, o ningún artista con exactamente ese nombre), un diálogo muestra los artistas de YouTube Music encontrados, cada uno con su foto y un enlace a su perfil. Elige uno con **Seguir a este artista**, o usa **Pegar un enlace** para pegar tú mismo el enlace del artista en el cuadro de arriba.

Las sugerencias solo eligen qué artista vigilar: las canciones se siguen descargando de tus [fuentes de audio](download-settings.md) como siempre.

### Desde la página de un artista en la Biblioteca

La página de un artista en la Biblioteca (`/library/artist`) tiene un botón **Vigilar artista**, para seguir a un artista que ya tienes sin buscar su enlace. Busca el nombre en YouTube Music igual que **Seguir** más arriba:

- cuando exactamente un artista de allí tiene ese nombre, la vigilancia se añade enseguida. Se comprueba a diario y tiene activado **Solo lanzamientos nuevos**, porque la biblioteca ya tiene su música anterior;
- si no (homónimos, ningún artista con exactamente ese nombre, o la búsqueda falló), un diálogo muestra los artistas de YouTube Music encontrados, cada uno con su foto y un enlace a su perfil, además de un cuadro para el enlace de un artista de Spotify o YouTube Music. Las opciones **Descargar** y **Solo lanzamientos nuevos** de arriba se aplican al que sigas.

Cuando el servidor ha añadido la vigilancia, el botón pasa a ser un enlace a **Monitor**, donde cambias el intervalo y las opciones; un rechazo (por ejemplo, que el artista ya se vigila) se muestra en el diálogo. No aparece en el [modo solo biblioteca](library-only.md) ni en la página **Various Artists**.

## Intervalos de comprobación

| Etiqueta | Minutos | Ideal para |
|-------|---------|----------|
| Cada 15 min | 15 | Playlists que se actualizan a menudo |
| Cada 30 min | 30 | |
| Cada hora | 60 (por defecto) | La mayoría de las playlists |
| Cada 3 horas | 180 | |
| Cada 6 horas | 360 | |
| Cada 12 horas | 720 | |
| Cada día | 1 440 | Playlists que cambian despacio |
| Cada 3 días | 4 320 | |
| Cada semana | 10 080 | Playlists actualizadas semanalmente |
| Cada 2 semanas | 20 160 | |
| Cada mes | 43 200 | Archivo o playlists que rara vez se actualizan |

Puedes cambiar el intervalo de una playlist existente en cualquier momento desde la tarjeta del monitor, sin quitarla y volver a añadirla. O para muchos seguimientos a la vez: consulta [Cambiar muchos seguimientos a la vez](#changing-many-watches-at-once).

## Gestionar las playlists vigiladas

Cada pestaña lista solo su propio tipo de vigilancia. Sobre la lista:

- **Filtrar** — escribe parte de un nombre o del enlace (p. ej. un id de playlist) para acotar la lista
- **Todo / En pausa** — muestra solo las vigilancias en pausa
- **Comprobar todo ahora** — comprueba todas las vigilancias activas de la pestaña actual
- Una franja con cuántas canciones llegaron en el periodo elegido (**7 días**, **30 días** o **90 días**) y, sumando todas las vigilancias, cuántas canciones tienen, el espacio que ocupan (**En disco**) y cuántas están **En más de una vigilancia** — consulta [Actividad y almacenamiento por vigilancia](#activity-and-storage-per-watch)

En cada fila:

- Interruptor **Activo** — pausa o reanuda la vigilancia sin quitarla
- **Comprobaciones** — con qué frecuencia se comprueba
- **Comprobar ahora** (↻) — la comprueba de inmediato, fuera del calendario
- **Actividad** — canciones nuevas en el periodo elegido, la media por semana y si ese ritmo sube o baja; haz clic para abrir la página de la vigilancia
- **Almacenamiento** — el espacio de las canciones que solo tiene esta vigilancia, y cuántas comparte con otras
- **Editar** (✎) — ve y cambia el enlace, el intervalo y el estado activo de la vigilancia (consulta [Editar una vigilancia](#editing-a-watch))
- **⋯** — **Actividad y canciones** (la página de la vigilancia), pausar/reanudar, copiar el enlace, abrir el original o **Dejar de vigilar** (se borra el registro; los archivos descargados se conservan)

**Actividad** y **Almacenamiento** son columnas como las demás: ocúltalas o cambia su ancho desde **Columnas**.

### Cambiar muchos seguimientos a la vez

Pulsa **Seleccionar** sobre la lista y cada fila tendrá una casilla. Marca los seguimientos (con **Mayús**+clic se marcan todos entre dos clics) o usa **Seleccionar todo lo mostrado**, que respeta la búsqueda y el filtro **Todos / En pausa**. La barra sobre la lista aplica un mismo cambio a todos los marcados:

- **Cambiar comprobaciones a…** — el mismo intervalo para todos
- **Pausar** / **Reanudar**
- **Comprobar ahora** — comprueba los activos de inmediato
- **Dejar de seguir** — tras una confirmación; los archivos descargados se conservan

Funciona igual en las pestañas **Listas** y **Artistas**. Los marcados siguen marcados al cambiar la búsqueda. **Listo** (o **Esc**) sale de la selección; cambiar de pestaña la vacía.

### Editar una vigilancia

Haz clic en el nombre de una vigilancia o en su botón **Editar**. El diálogo muestra el enlace completo que se sigue, con **Copiar enlace** y **Abrir original**, además de cuándo se añadió la vigilancia, cuándo se comprobó por última vez y cuántas canciones o lanzamientos tiene. Puedes cambiar:

- **Enlace** — debe ser el mismo tipo de enlace (una playlist para una vigilancia de playlist, un artista para una de artista):
    - Otro enlace a la **misma** playlist o artista (por ejemplo con otro código de compartir `?si=`, o el enlace de YouTube Music en lugar del de `www.youtube.com`) solo actualiza la dirección guardada. Nada más cambia.
    - Un enlace a una playlist o artista **distintos** apunta la vigilancia hacia él. La vigilancia conserva su intervalo y estado activo, pero toma el nuevo nombre y empieza de cero: se borra su historial de descargas o lanzamientos y, si está activa, se comprueba de inmediato. Las canciones que ya están en tu biblioteca no se descargan de nuevo, y los archivos del destino anterior se quedan donde están.
    - Un enlace a algo que ya se vigila se rechaza.
- **Comprobar cada** y **Activo**.

Esto es útil para playlists «en vivo» que se reemplazan: abre la vigilancia para comprobar qué playlist sigue realmente, y pega la nueva si cambió.

## Seguimientos que no se pueden leer

Cada comprobación empieza leyendo las canciones de la playlist (o los lanzamientos del artista). Cuando eso falla — la playlist se borró o se hizo privada, el servicio cambió o no respondió —, el seguimiento no recibe canciones nuevas, y eso antes solo se veía en el log.

Ahora, tras tres comprobaciones fallidas seguidas:

- el seguimiento muestra una etiqueta roja **No se puede leer** en la página del Monitor (pasa el ratón por encima para ver el motivo, desde cuándo y el error), y su página dice por qué;
- el filtro **No se puede leer** junto a **Todo** muestra solo esos seguimientos;
- la [notificación](notifications.md) de **seguimientos** lo avisa una vez.

El motivo es la mejor suposición a partir del error: _no encontrada — ¿borrada o hecha privada?_, _el servicio no respondió_ o _Spotify cambió su reproductor_. La primera comprobación que vuelve a leerlo quita la etiqueta, con un mensaje «funciona de nuevo» si se había enviado el aviso. Los contadores se guardan en `<data>/watch_reads.json`, así que sobreviven a un reinicio; borrar un seguimiento olvida su contador.

## Ordenación

El control **Ordenar por** sobre la lista ordena la pestaña actual por:

| Campo | Notas |
|-------|-------|
| Fecha de alta | Por defecto — más nuevas primero |
| Nombre | Alfabético |
| Última comprobación | Las comprobadas hace menos primero; las nunca comprobadas, al final |
| Frecuencia | Menos frecuentes (intervalo más largo) primero |
| Número de canciones / lanzamientos | Más primero |
| Actividad reciente | Canciones nuevas en el periodo elegido |
| Ritmo medio | Canciones nuevas al día en el periodo |
| Crecimiento del almacenamiento | Espacio de las canciones nuevas del periodo |
| Almacenamiento solo suyo | Espacio de las canciones que ninguna otra vigilancia tiene |
| Canciones descargadas | Canciones en disco que descargó la propia vigilancia |
| Progreso              | Parte de sus canciones descargada                    |
| Canciones fallidas    | Primero las que más fallidas tienen                  |

El botón de al lado alterna entre orden ascendente y descendente. La elección se recuerda en el navegador y solo cambia la lista — no el orden de comprobación ni el calendario.

## Elegir una hora de sincronización diaria

Por defecto, una playlist comprobada cada día (o semana / 2 semanas / mes) se sincroniza a la hora a la que se añadió originalmente o se comprobó por última vez — no hay una hora del día garantizada. Para fijar las sincronizaciones de un día o más a una hora concreta (p. ej. ejecutarlas de madrugada a las 3:00 en lugar de a cualquier hora), define la variable de entorno `DOWNTIFY_MONITOR_SYNC_TIME` junto con `TZ`. Consulta [Variables de entorno](../getting-started/environment-variables.md#playlist-monitor) para la referencia completa.

- Solo afecta a intervalos de un día completo o más — los intervalos más cortos (15 min – 12 h) no se ven afectados, ya que anclarlos a una única hora diaria rompería su cadencia.
- La primerísima comprobación tras añadir una playlist siempre se ejecuta de inmediato, sea cual sea este ajuste.

## Enriquecimiento de metadatos por canción

Las entradas del embed de playlist de Spotify carecen del año de lanzamiento y usan la portada de la playlist en lugar de la portada del álbum de cada canción. Downtify vuelve a obtener cada canción nueva individualmente para conseguir la portada y el año correctos antes de descargar — recurriendo a los datos a nivel de playlist si falla la obtención por canción. Las entradas de playlist de YouTube Music se saltan este paso: cada una ya trae los metadatos de su propio vídeo.

## Integración con M3U

El M3U de la playlist se reescribe **después de que termine cada canción**, así que crece a medida que el barrido descarga, en lugar de aparecer solo cuando todo termina. La playlist es reproducible desde la primera canción, y una descarga lenta o colgada más abajo en la lista nunca retiene las canciones que ya llegaron. Una reescritura final al terminar el barrido vuelve a resolver todo contra el sistema de archivos.

Las descargas manuales de playlists/álbumes y las importaciones por CSV se comportan igual. Consulta [Exportación M3U](m3u-export.md#when-it-is-written) para ver los detalles.

Con [Guardar la portada de la playlist](playlist-cover-art.md) activado, la portada se obtiene una vez por barrido que tiene canciones por descargar — antes de la primera, para que la carpeta se parezca a la playlist mientras se llena. Un barrido que no encuentra nada nuevo no vuelve a obtenerla.

## Cuando se renombra una playlist en su servicio

Renombra una playlist vigilada en Spotify, YouTube Music o Deezer y la siguiente comprobación también la renombra en Downtify. El nombre llega junto con las canciones, así que no cuesta ninguna petición extra.

- La vigilancia, la playlist de la Biblioteca y su M3U toman el nuevo nombre. La portada se mueve con el M3U, y las canciones ocultas, la compartición y los favoritos se conservan.
- **Los archivos de audio se quedan donde están.** Las canciones ya descargadas siguen en la carpeta del nombre antiguo, y el nuevo M3U apunta a ellas allí, así que no se vuelve a descargar nada. Las canciones nuevas van a la carpeta del nuevo nombre.
- **Navidrome lo sigue.** La playlist propia de Downtify en Navidrome conserva su id y recibe el nuevo nombre, así que los reproductores que la fijaron la siguen teniendo. Con la importación de M3U activada, se quita la importación que Navidrome hizo del M3U antiguo y el M3U renombrado se importa en el escaneo siguiente.

El nombre antiguo se mantiene en dos casos, y el registro dice por qué:

- Le diste a la playlist un nombre propio con **Renombrar** en la Biblioteca. Ese nombre es tuyo, y el nuevo nombre de la fuente no lo sobrescribe.
- Otra playlist ya tiene el nuevo nombre. Las dos nunca se fusionan.

## Qué pasa con las canciones que salen de una playlist

Las playlists «en vivo» (el *Top 50* de Spotify, *Descubrimiento semanal*, listas editoriales) cambian cada semana. Downtify trata una vigilancia como una **fuente de música nueva**, nunca como algo que gobierna lo que conservas:

- **Una vigilancia nunca borra archivos de audio descargados.** Ni cuando una canción sale de la playlist, ni cuando sale de todas las playlists que vigilas, ni cuando la propia playlist se encoge, ni cuando pulsas **Dejar de vigilar**.
- **Solo la playlist sigue a la playlist.** En cada barrido, el [archivo M3U](m3u-export.md) se reescribe a partir de las canciones actuales de la playlist, en su orden actual, así que una canción que salió desaparece del M3U. Su archivo se queda en la carpeta y en tu biblioteca, buscable y reproducible — también a través de Navidrome, Jellyfin o cualquier cosa apuntada a la misma carpeta.
- **Una canción que no está en ninguna playlist sigue siendo una canción.** Nada barre en busca de archivos «huérfanos».

Eso hace que una playlist de listas de éxitos sirva como feed de descubrimiento: llegan canciones nuevas automáticamente, y lo que dejan atrás se acumula como tu biblioteca.

```
Top 50 - USA        →  new song appears   →  Downtify downloads it
                    →  song drops out     →  M3U updated, file kept
```

Lo único que borra audio es lo que pides explícitamente: **Eliminar** en una canción o una selección de la Biblioteca, eliminar una playlist desde la Biblioteca (que sí elimina sus canciones — y pregunta antes), o quitar archivos tú mismo del sistema de archivos.

Para quitar de la playlist una canción que no quieres, y que no vuelva en cada comprobación, ocúltala: consulta [Canciones ocultas de una playlist](hidden-playlist-songs.md). Su archivo sigue en tu biblioteca.

::: info Eliminar una vigilancia vs. eliminar una playlist
**Dejar de vigilar** (en el menú ⋯ de la vigilancia) solo olvida la vigilancia: nada cambia en el disco. **Eliminar** en una playlist de la página **Biblioteca** es lo destructivo — quita las canciones de esa playlist, su M3U y su entrada de catálogo.
:::

Si un archivo desaparece de verdad — lo sacaste de la carpeta de descargas, o lo borraste a mano —, un barrido horario lo nota y olvida el registro que Downtify tenía de él, así que la siguiente comprobación de una vigilancia que aún lista la canción la descarga de nuevo. Un archivo simplemente *movido* dentro de la carpeta de descargas se sigue encontrando y no se vuelve a descargar.

### Limpiar las canciones que salieron

Por defecto se conserva todo. Si un seguimiento sigue una lista de éxitos o un mix que cambia sin parar, puede ir limpiando tras de sí. Abre la página del seguimiento; **Canciones que salen de la playlist** tiene tres opciones:

- **Conservarlas**: nunca se quita nada. Es la opción por defecto.
- **Limpiar salvo que la haya guardado**: pasadas las semanas elegidas (**Semanas antes de limpiar**, 4 por defecto), el archivo va a la [papelera de música](music-trash.md), salvo que te guste la canción, le hayas puesto estrella o valoración, o la hayas escuchado al menos 3 veces.
- **Limpiar salvo que la haya escuchado**: lo mismo, pero basta una escucha para conservarla.

Una canción siempre se queda si este seguimiento no la descargó, o si la tiene otra playlist, seguimiento o cuenta. **Vista previa** muestra qué pasaría con cada canción que ya salió, sin cambiar nada.

- La [papelera de música](music-trash.md) debe estar activada y el seguimiento debe ser de un administrador. Las canciones de la papelera se pueden restaurar durante 30 días; después se eliminan. Una canción en la papelera no se vuelve a descargar hasta que lo permitas.
- Las canciones de tus [carpetas de música existentes](external-library.md) nunca se tocan.
- No se quita nada mientras el seguimiento esté en pausa, su última lectura fallara o solo diera parte de la playlist, o no se haya comprobado en dos semanas.
- Las escuchas, estrellas y valoraciones de Navidrome cuentan si [Navidrome](slskd-navidrome.md) está configurado. Las playlists creadas solo en Navidrome no se ven: ponle una estrella allí a la canción para conservarla.
- Avanza poco a poco, como máximo 50 canciones por seguimiento cada hora.

## Almacenamiento

El estado del monitor se guarda en una base de datos SQLite en `/data/downtify_monitor.db`, el backend predeterminado. Con PostgreSQL ([Base de datos](../database.md)), los mismos registros se guardan en la base de datos PostgreSQL. La base de datos registra:

- Cada vigilancia (tipo, id de playlist de Spotify o YouTube Music o id de canal de YouTube Music, nombre, URL, intervalo, estado activo, hora de la última comprobación). Si una vigilancia es de Spotify o de YouTube Music se lee de su URL guardada, así que no hace falta una columna extra.
- Cada canción descargada con éxito por vigilancia, incluido el nombre del archivo en disco
- Para las vigilancias de artistas, los lanzamientos ya procesados, de modo que un barrido solo obtiene listas de canciones de los realmente nuevos — incluidos los que **Solo lanzamientos nuevos** omitió, marcados como tales para que desactivarla pueda traerlos de vuelta — además de los tipos de lanzamiento de la vigilancia y si es de solo lanzamientos nuevos
- Cada pista que añadió una vigilancia (`watch_events`): cuándo, el archivo, qué proveedor de audio la obtuvo, si la vigilancia la descargó o la encontró ya en la biblioteca, y si llegó con su primera comprobación. Estas filas guardan el id, el nombre y el dueño de la vigilancia tal como eran, y la sobreviven: dejar de vigilar o redirigir una vigilancia las conserva, así que sus canciones siguen diciendo de dónde vinieron
- Las pistas que cada vigilancia sigue sin poder descargar (`watch_failures`), hasta que una funciona, sale de la playlist o la vigilancia se redirige

Las bases de datos creadas antes de la Vigilancia de artistas se migran automáticamente al iniciar; las filas existentes siguen funcionando como vigilancias de playlists. Las pistas registradas antes de que Downtify guardara el historial anterior se añaden a él una vez, en el primer arranque, con un resultado desconocido (**Antes del registro**) — las del primer día de una vigilancia cuentan como su primera comprobación.

## Progreso de descarga

Cada pestaña de la página Monitor empieza con un anillo que muestra cuánto han avanzado sus vigilancias en conjunto, y cada vigilancia tiene uno más pequeño en su columna **Progreso**:

- **Verde — Descargadas**: canciones que la vigilancia quiere y que están en tu biblioteca
- **Amarillo — Pendientes**: canciones aún sin intentar, esperando su turno
- **Rojo — Fallidas**: canciones que ninguna fuente tenía cuando se intentaron (YouTube no funcionaba, no estaban en Soulseek…). La vigilancia las vuelve a intentar más tarde por sí sola; el número rojo abre la lista **Aún faltan** de la cola, donde puedes volver a intentarlas ya

El porcentaje se redondea hacia abajo, así que **100 %** significa que no queda nada. En una vigilancia de artista cuentan las pistas de los lanzamientos que descarga (sus tipos y clases, y los lanzamientos activados) que ya han salido: uno anunciado cuenta desde su día de lanzamiento, y las canciones que tenías antes de la vigilancia cuentan como descargadas. Un lanzamiento cuya lista de pistas aún no se ha leído no se puede contar; el anillo dice cuántos hay y el total aún puede crecer: **Comprobar todos los artistas**, en la pestaña **Buscados**, los lee sin descargar nada. En una playlist cuentan sus pistas en la última comprobación.

**Canciones descargadas más de una vez** (un ↻ amarillo junto a una vigilancia) cuenta las canciones que una vigilancia volvió a descargar en lugar de encontrarlas en la biblioteca. Unas pocas es normal (un archivo borrado y descargado de nuevo); muchas en una misma vigilancia sugieren que descarga las mismas canciones una y otra vez.

El filtro **Canciones fallidas** muestra solo las vigilancias con canciones fallidas, y **Ordenar por** puede ordenar por **Progreso** o **Canciones fallidas**. Los anillos se actualizan cada dos minutos mientras la página está abierta.

## Actividad y almacenamiento por vigilancia

La página Monitor y la página de cada vigilancia (**Actividad y canciones** en el menú **⋯** de una vigilancia, o un clic en su **Actividad**) muestran qué vigilancias hacen crecer tu biblioteca — útil con muchas vigilancias, o para averiguar por qué un mix generado trajo canciones que no esperabas.

**Qué cuenta como actividad.** Solo cuentan las canciones que una vigilancia añadió de verdad: las que descargó. Las que encontró ya en tu biblioteca (otra vigilancia, o una descarga tuya, ya las tenía) cuentan aparte como **Ya en la biblioteca**, igual que lo que trajo su primera comprobación, cuando descarga todo lo que la playlist ya tenía. Así, una playlist estática aparece inactiva aunque su primera comprobación descargara 300 canciones, y un mix que añade 15 canciones por semana aparece como 15 por semana. Las pistas registradas antes de que Downtify guardara este historial cuentan como añadidas, y la página dice cuántas son.

En el periodo elegido (7, 30 o 90 días, recordado en el navegador) una vigilancia muestra:

| Número | Qué es |
|--------|------------|
| Canciones nuevas | Canciones que añadió en el periodo |
| Al día / A la semana / Al mes | El ritmo medio en el periodo — o desde que empezó la vigilancia, si es más reciente |
| Tendencia | Si el ritmo sube (**Añade más últimamente**), baja (**Añade menos últimamente**) o se mantiene, según las canciones nuevas por día (7 días) o por semana (30 y 90 días); **Aún es pronto para saberlo** mientras haya menos de tres para comparar |
| Crecimiento del almacenamiento | Espacio de las canciones nuevas del periodo que siguen en el disco |

**Almacenamiento.** Un archivo se guarda una vez, lo tengan cuantas vigilancias lo tengan, y los números lo reflejan: **Solo en esta vigilancia** es el espacio de las canciones que ninguna otra vigilancia tiene (lo que liberaría dejar de vigilar y borrar sus canciones), **Compartidas** las canciones que también tienen otras vigilancias, y la franja de la página Monitor cuenta cada archivo una vez. Las vigilancias de otras cuentas cuentan para saber si un archivo es compartido, pero no se nombran.

La página de una vigilancia también muestra:

- **Canciones en disco**, **Descargadas por ella**, **Ya en la biblioteca** y **Con fallos** — cómo llegaron sus canciones, y cuántas siguen fallando al descargar (listadas más abajo, con el número de intentos y el último error)
- **De dónde vino el audio** — YouTube Music, YouTube, Soulseek (slskd) o Deemix, por canción en disco
- **Canciones de esta vigilancia** — todas las canciones que tiene, de la más reciente a la más antigua, incluidas las que ya salieron de la playlist, con filtros (**Últimos 30 días** — o el periodo elegido —, **Descargadas por ella**, **Ya en la biblioteca**, **Antes del registro**). Selecciona canciones para reproducirlas, ponerlas en cola, añadirlas a una playlist, descargarlas como ZIP o eliminarlas — por ejemplo, para limpiar lo que un mix trajo la última semana
- **Abrir en la Biblioteca** (la página de la playlist, o la del artista en una vigilancia de artista), **Abrir original** y **Comprobar ahora**

El id de la vigilancia (`#12`) aparece junto a su nombre, así que dos vigilancias del mismo enlace — dos cuentas que siguen una playlist, por ejemplo — se pueden distinguir.

### Los lanzamientos de un artista

La página de un seguimiento de artista también lista todo su catálogo según la última comprobación: cada lanzamiento que listan YouTube Music, Deezer y MusicBrainz (el mismo álbum de dos fuentes aparece una vez), en álbumes, mixtapes, EPs, sencillos y lanzamientos en vivo, recopilatorios y remixes. Cada uno muestra lo que la biblioteca tiene de él: **Completo** con su número de pistas, **En parte**, **Por descargar**, **Anterior al seguimiento** (un seguimiento con **Solo lanzamientos nuevos** lo saltó), **No seguido** (un tipo o clase que el seguimiento no descarga) o **Desactivado**. Las colaboraciones y los bootlegs tienen su propio filtro y nunca se descargan.

**Comprobar lo que tengo** lee la lista de pistas de cada lanzamiento y la compara con toda la biblioteca, igual que el seguimiento de artistas empareja canciones (mismo artista y título, misma duración), sin importar quién las descargó. Así, un álbum que tenías antes del seguimiento aparece como **Completo**, y la flecha junto a un lanzamiento lista sus pistas, cada una marcada como en tu biblioteca o faltante. No se descarga nada. Se ejecuta en segundo plano y es lento con artistas grandes, porque MusicBrainz permite una petición por segundo. Las listas se guardan, así que una comprobación posterior solo lee los lanzamientos aún no leídos; una comprobación normal también guarda las listas de los lanzamientos que descarga.

**Descargar lo que falta** descarga luego las canciones que no tienes de cada lanzamiento que el seguimiento descarga (activado, o de un tipo y clase que sigue), incluso los ya revisados, como una comprobación que sigues en la **cola**. Antes pregunta, con el número de canciones. Las canciones que ya están en tu biblioteca se enlazan, no se vuelven a descargar, y los lanzamientos que el seguimiento no descarga no se tocan: activa uno primero para incluirlo.

El interruptor junto a un lanzamiento tiene prioridad sobre el seguimiento, como la supervisión por álbum de Lidarr. Activado, lo descarga aunque su tipo no se siga o haya salido antes de empezar el seguimiento, y una comprobación empieza enseguida. Desactivado, deja de descargarlo. Las canciones que ya están en la biblioteca se quedan en ambos casos. **De MusicBrainz, descargar también** elige, solo para este artista, qué clases de lanzamiento que solo MusicBrainz distingue se descargan: mixtapes y bandas sonoras por defecto; álbumes en vivo, recopilatorios, remixes, sesiones de DJ y demos al activarlos.

### Buscados

La pestaña **Buscados** de la página Monitor, junto a **Playlists** y **Artistas**, es una única lista de todo lo que tus seguimientos de artistas deberían descargar y la biblioteca aún no tiene completo. Para cada uno de tus seguimientos de artista (un administrador ve los de todos) lista cada lanzamiento que el seguimiento descarga (activado, o de un tipo y clase que sigue) y que está **En parte** o **Por descargar**, con cuántas canciones tiene la biblioteca de él («tengo de total»). Los seguimientos en pausa se omiten, y también un lanzamiento cuyo interruptor desactivas. Los lanzamientos se agrupan por artista, cada grupo con un enlace a la página del seguimiento y el **Descargar lo que falta** de ese artista. Arriba, un resumen cuenta las canciones que faltan y los lanzamientos a los que pertenecen, y cuántos lanzamientos están sin comprobar todavía. Un cuadro de búsqueda y un filtro de tipo acotan la lista.

Un lanzamiento con la insignia **Sin comprobar todavía** es uno cuya lista de pistas aún no se ha leído (con **Comprobar lo que tengo**, ver [Los lanzamientos de un artista](#an-artists-releases)), así que no se conoce su tamaño: aunque el catálogo indique un número de pistas, puede que ya esté en tu biblioteca. Muestra la insignia en lugar de un número, no cuenta en las canciones que faltan, y su artista aparece en una línea **Sin comprobar todavía** sobre la lista (los primeros nombres y luego «y 85 más»). El **Descargar lo que falta** de un artista está disponible cuando tiene canciones que se sabe que faltan o lanzamientos sin comprobar.

**Comprobar todos los artistas** ejecuta **Comprobar lo que tengo** en cada uno de esos artistas, de uno en uno, en segundo plano. Es lento con artistas grandes, porque MusicBrainz permite una petición por segundo. **Detener** termina la lectura del artista actual en su siguiente lanzamiento: lo leído se conserva y un **Comprobar todos los artistas** posterior continúa desde ahí.

**Descargar todo lo que falta** pregunta primero, con el número de canciones (y, si hay lanzamientos sin comprobar, avisando de que lo que les falte se suma: **Comprobar todos los artistas** antes da una cifra exacta), y luego ejecuta el **Descargar lo que falta** de cada artista, de uno en uno. Las canciones se descargan en la **cola**. **Detener** deja terminar al artista en curso y después se detiene.

Solo se ejecuta uno de los dos a la vez, y la ejecución de otra cuenta también bloquea la tuya. Ves el progreso de tu propia ejecución (un administrador ve cualquiera), y ambos están bloqueados en el modo solo biblioteca. La línea de progreso cuenta al artista en curso («Comprobando 1 de 87: Ace») y muestra «Deteniendo…» tras **Detener** hasta que termina la ejecución.

## De dónde viene una canción

**De dónde viene** en el menú de una canción (en cualquier lugar de la Biblioteca) dice qué vigilancia la descargó primero, cuándo y con qué proveedor — **Primera comprobación** si llegó con la primera comprobación — y lista todas las vigilancias que la tienen ahora, cada una con su id, dueño (para un admin), cuándo recibió la canción y cómo: **La descargó**, **Ya en la biblioteca** o **Antes del registro**. Es un solo archivo: las vigilancias que comparten una canción apuntan todas a la misma copia.

Desde ahí, **Actividad y canciones** abre la página de la vigilancia y **Abrir en la Biblioteca** su playlist. Una vigilancia que se dejó, o que ahora sigue otro enlace, sigue apareciendo como origen de las canciones que descargó. Para una canción registrada antes de que existiera este historial, aparece la primera vigilancia que la registró, marcada como **Probablemente**. Una canción que ninguna vigilancia descargó (una que descargaste tú) lo dice.

Un usuario ve sus propias vigilancias por su nombre; una canción que descargó la vigilancia de otra cuenta solo dice eso, y cuándo.
