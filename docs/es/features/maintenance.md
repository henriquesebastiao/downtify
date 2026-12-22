---
icon: lucide/activity
---

# Mantenimiento

Algunos trabajos recorren todas las canciones de tu biblioteca: buscar letras que faltan, buscar archivos dañados, medir el volumen. En una biblioteca grande pueden usar mucha memoria, y en un servidor pequeño varios a la vez pueden usarla toda. La página **Mantenimiento** reúne estos trabajos en un solo lugar y hace que **esperen su turno**, para que Downtify se mantenga dentro de la memoria que le das.

Solo los administradores ven la página (consulta [Usuarios e inicio de sesión](users.md#admins-and-users)). Está en la barra lateral, justo después de **Cola**. La entrada muestra un número mientras haya trabajos en marcha o esperando. El botón **Mejorar biblioteca** de la **Biblioteca** abre la página directamente en la sección **Mejorar biblioteca**.

## Qué muestra la página

- **Memoria**: cuánta memoria usa Downtify, el **presupuesto** por debajo del cual intenta mantenerse y el límite del contenedor cuando existe. Aparece un aviso cuando la memoria se está llenando.
- **Límite de contenedor recomendado**: cuánta memoria darle al contenedor. **¿Por qué?** muestra para qué sirve cada parte de ese número. Cuando Downtify se ha medido, aparece una cifra **Medido**, calculada a partir del mayor uso que ha visto.
- **Memoria por tarea**: cuánta memoria usa Downtify en reposo, al descargar, con todas las plazas de descarga ocupadas, durante las revisiones de vigilancias y durante cada trabajo (ver [Memoria por tarea](#memory-by-task)).
- **Cola**: los trabajos grandes, de uno en uno.
  - **Modo de enfoque**: hace que las descargas normales esperen mientras los trabajos avanzan. Consulta [Modo de enfoque](#focus-mode).
  - **En marcha ahora**: cada trabajo grande que se está ejecutando, con su progreso y, cuando hay datos suficientes, cuánto falta aproximadamente. **Detalles** abre la pantalla propia del trabajo, donde puedes pausarlo o detenerlo. Para los trabajos que tienen una sección en esta página (**Mejorar biblioteca**, **Mejorar descargas de YouTube**, **Informe de bitrate bajo**, **Doctor**, **Volumen**, **Valoraciones de Deezer** e **Imágenes de artistas**), es su sección más abajo.
  - **Siguiente**, y luego los trabajos numerados: los que esperan su turno, en orden. **↑** y **↓** suben o bajan un trabajo, y **✕** lo quita. El orden se guarda, así que sigue igual tras un reinicio.
  - **Pausar la cola**: el trabajo en marcha termina y después no empieza nada nuevo hasta que pulses **Reanudar la cola**. Es aparte de pausar las descargas.
  - **Retenida: poca memoria**: la memoria está demasiado llena para empezar el siguiente trabajo. La cola sigue sola cuando la memoria lo permita.
- **Detenidos por un reinicio**: trabajos que no pudieron seguir solos después de reiniciar Downtify. Donde la página puede iniciar el trabajo por sí misma, **Empezar de nuevo** lo hace, desde el principio. Si no, **Abrir** te lleva a la pantalla del trabajo o, si la tiene, a su sección en esta página.
- **Iniciar un trabajo**: los trabajos que no necesitan elegir nada (la revisión de salud del Doctor, buscar canciones dañadas, buscar formatos para convertir, el análisis de volumen, las valoraciones de Deezer con las opciones guardadas y la mejora de nitidez de las imágenes de artistas). Los trabajos que necesitan elecciones, como la [mejora de la biblioteca](library-upgrade.md) y el [informe de baja tasa de bits](low-bitrate-report.md), tienen en cambio sus propias secciones en esta página: **Mejorar biblioteca**, **Mejorar descargas de YouTube** e **Informe de bitrate bajo**. Un trabajo que ya está en curso o esperando muestra **En curso** o **En espera** en lugar de un botón.
- **Valoraciones de Deezer**: da a tus canciones en Navidrome estrellas según su popularidad en Deezer, con sus opciones y su botón **Ejecutar ahora**. Antes estaba en **Ajustes → Navidrome**; consulta [Valoraciones de Deezer](navidrome-ratings.md).
- **Doctor**: las comprobaciones y reparaciones del [Doctor](doctor.md): la revisión de salud, los formatos para convertir, las canciones dañadas y los álbumes incompletos. Antes estaba en **Ajustes → Doctor**. Su encabezado dice cuántos problemas encontró la última revisión.
- **Volumen**: mide el volumen de cada canción para la [Normalización de volumen](playback-normalization.md) y muestra cuánto lleva. El interruptor que activa la normalización sigue en **Ajustes → General**.
- **Imágenes de artistas**: cuándo se ejecutó por última vez la mejora diaria de las [imágenes de artistas](artist-images.md), un botón **Mejorar ahora** y si se descargan fotos y banners de artistas. **Editar en Ajustes** te lleva a esos dos interruptores.
- **Asistente de IA**: inicia y detiene el [asistente de IA](doctor.md#ai-helper) del Doctor y lista sus sugerencias. Su encabezado dice **En marcha** mientras está activo.
- **Recientes**: los últimos trabajos que terminaron, se detuvieron, fallaron, se omitieron o se detuvieron por un reinicio. Un trabajo se **omite** cuando otro que necesitaba falló o se detuvo antes, por ejemplo **Convertir a MP3** después de **Buscar formatos para convertir**. Su línea dice por qué.

La página se actualiza sola cada pocos segundos, así que es correcta al recargarla o al abrirla en otro dispositivo. Las secciones de la página se pliegan: pulsa el título de una sección para abrirla o cerrarla, y la página recuerda cuáles están abiertas. Una sección cerrada sigue mostrando cuánto avanzó su trabajo o cuántas canciones encontró. Las pantallas de los demás trabajos siguen donde estaban; ahora indican cuándo un trabajo espera su turno. En la barra lateral, **Mantenimiento** tiene una flechita que abre una lista de sus secciones, así que cada una queda a un clic (la lista también está abierta mientras estás en la página). Un punto marca una sección con un trabajo en curso o en espera. En el móvil y la tableta, una fila de chips en la parte superior de la página hace lo mismo.

## Qué trabajos esperan en la fila

Todo trabajo que revisa o cambia toda tu biblioteca pasa por la cola, la inicies desde donde la inicies:

- la [mejora de la biblioteca](library-upgrade.md), su análisis y su ejecución (letras, carátulas, etiquetas, etc.);
- [Mejorar descargas de YouTube](youtube-upgrade.md);
- [Volver a comprobar canciones sin copia en slskd](youtube-upgrade.md#rechecking);
- todos los trabajos del [Doctor](doctor.md), como la revisión de salud, buscar canciones dañadas, convertir a MP3, las revisiones de slskd y Navidrome y unir duplicados;
- la búsqueda de [bitrate bajo](low-bitrate-report.md) y el reemplazo de canciones por copias mejores;
- el análisis de volumen ([Normalización de volumen](playback-normalization.md));
- [Valoraciones de Deezer](navidrome-ratings.md);
- la mejora de nitidez de las [imágenes de artistas](artist-images.md).

Solo se ejecuta uno a la vez. Si inicias uno mientras otro está en marcha, se pone al final de la cola y la pantalla dice **En cola: se ejecuta después de** y el trabajo que va delante. Empieza solo cuando le llega el turno. Un arreglo de una sola canción, como [Reemplazar audio](replace-audio.md), es corto, así que va al principio de la cola. Las ejecuciones programadas (la mejora nocturna de YouTube, las valoraciones repetidas y la mejora diaria de las imágenes de artistas) se ponen al final de la cola cuando toca, aunque esté en pausa. Nunca se añaden dos veces. Reanudar un trabajo en pausa también es iniciarlo: reanudar el análisis de volumen, o una mejora de la biblioteca cuyo último paso falló, espera su turno igual. Si vuelves a pedir el análisis de volumen o las valoraciones con estrellas mientras uno espera, cambias el que espera: se usa tu elección más reciente.

No se pierde nada: la cola se guarda. Tras un reinicio sigue sola, en el mismo orden, y un trabajo que estaba en marcha vuelve a empezar primero. Cuando un trabajo falla o se detiene, la cola sigue. Solo se omiten los trabajos que lo necesitaban.

Estos **no** esperan y nunca se retienen:

- **Las descargas y las revisiones de seguimiento.** Un trabajo que espera su turno nunca frena ni detiene una descarga, y **Pausar la cola** no pausa las descargas. Para que las descargas esperen, activa el [Modo de enfoque](#focus-mode).
- **Las copias de seguridad y la revisión de Wanted.** Usan más la red que la memoria, y una copia de seguridad nunca debería esperar detrás de un análisis largo. Mientras están en marcha, el panel Cola los muestra aparte, en **También en marcha, fuera de la cola**.

Los trabajos que inicia el horario también esperan durante las [Horas de silencio](download-settings.md#quiet-hours), si las has configurado. La fila indica entonces hasta cuándo. Los que inicias tú se ejecutan igualmente.

## Modo de enfoque

El **Modo de enfoque**, en la parte de arriba del panel **Cola**, da prioridad a los trabajos de mantenimiento: las descargas normales esperan hasta que la cola quede vacía. Úsalo cuando quieras terminar antes un trabajo grande. Está desactivado hasta que lo actives y sigue activo después de un reinicio. Nunca empieza un trabajo por su cuenta, pero al activarlo se reanuda una cola en pausa.

Mientras está activado:

- **Qué espera:** las descargas normales, las revisiones de seguimiento, los episodios de pódcast y las canciones pedidas desde [Aurral](aurral.md). Las descargas que ya están en marcha terminan primero. No se pierde nada: las canciones en espera siguen en la [cola de descargas](download-queue.md), en el mismo orden.
- **Qué continúa:** los trabajos de la cola, de uno en uno como siempre.
- **Quién recibe los espacios extra:** solo los trabajos que descargan. Son [Mejorar descargas de YouTube](youtube-upgrade.md), **Reemplazar** en el [Informe de bitrate bajo](low-bitrate-report.md) y [Reemplazar audio](replace-audio.md). Pueden usar todos los espacios de descarga, [Descargas simultáneas](download-settings.md#parallel-downloads) y [Espacios para mantenimiento](download-settings.md#slots-for-maintenance) juntos. Los demás trabajos van a su velocidad normal, sin descargas que compitan con ellos.

El enfoque se desactiva solo unos 15 segundos después de que termine el último trabajo. Entonces las descargas empiezan de nuevo y te lo dice una [notificación](notifications.md). Si lo activas con la cola vacía, espera tu primer trabajo. También termina cuando:

- desactivas el interruptor o pulsas **Pausar la cola**;
- un administrador pulsa **Desactivar el enfoque y reanudar** en la página **Cola** de las descargas. Entonces las descargas empiezan de nuevo, aunque las hubieras pausado antes;
- un trabajo lleva 10 minutos en pausa, para que las descargas no lo esperen para siempre.

Si las descargas ya estaban en pausa al activar el enfoque:

- **Las pausaste tú:** los trabajos pueden descargar igualmente mientras el enfoque está activado. Después, las descargas siguen en pausa, como estaban.
- **Las pausó Downtify** (el disco está casi lleno, slskd está fuera de la red Soulseek o el Doctor está revisando slskd): esa pausa sigue en vigor, así que los trabajos que descargan también esperan.
- **Había una mejora de la biblioteca en marcha:** al pausar las descargas también se pausó, y el enfoque no la reanuda. Pulsa tú **Continuar** en ella; si no, el enfoque termina a los 10 minutos.

## El presupuesto de memoria

El **presupuesto** es la memoria por debajo de la cual Downtify intenta mantenerse. En **Memoria**, en la página, elige:

- **Automático** (por defecto): el 85 % del límite de memoria del contenedor. Sin límite de contenedor, la mitad de la memoria de la máquina; la página avisa de que no encontró ningún límite y te sugiere poner uno.
- **A mano**: un número de GB, de 0,1 a 1024. Úsalo cuando el número automático no encaje con tu instalación. Un número 0 significa automático.

El número que se muestra como «usada» es la memoria que el contenedor realmente necesita, que es la que cuenta para quedarse sin memoria. No incluye la caché que tu sistema llena solo por leer archivos de música, y que se libera cuando hace falta memoria. Un panel que cuenta la caché, como el de un NAS, puede mostrar un número mayor. Incluye los programas que inicia Downtify (ffmpeg, yt-dlp, Deno), incluso sin límite de contenedor.

Downtify mira la memoria cada pocos segundos y la clasifica en tres niveles. Los trabajos grandes de esta página, la [cola de descargas](download-queue.md) y las [revisiones de vigilancias](playlist-monitor.md) siguen todos estos niveles:

| Nivel     | Memoria usada                  | Trabajos grandes             | Descargas y revisiones de vigilancias                                                                                                    |
| --------- | ------------------------------ | ---------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| Normal    | Menos del 70 % del presupuesto | Van uno tras otro.           | Como se configuró en Ajustes.                                                                                                            |
| Cuidado   | Del 70 % al 85 %               | Uno a la vez.                | La mitad de las [descargas en paralelo](download-settings.md#parallel-downloads) a la vez, y una revisión de vigilancia en lugar de dos. |
| Retención | Más del 85 %                   | No empieza ninguno; esperan. | No empieza ninguna descarga, revisión de vigilancia ni la comprobación horaria de archivos.                                              |

Nada de lo que ya está en marcha se detiene: un nivel solo retiene lo que empezaría a continuación, y todo sigue solo cuando la memoria vuelve a bajar. La página Cola indica cuándo espera memoria o descarga más despacio; ninguna de las dos cuenta como pausa.

Un pico corto no se toma por una subida. Un nivel solo cuenta cuando la memoria se ha mantenido en su marca unos 10 segundos (varias lecturas seguidas), así que un pico de uno o dos segundos que una lectura pilla por casualidad no cambia nada. La excepción es el 95 % del presupuesto: ahí la retención empieza en la primera lectura, porque esperar podría ser demasiado tarde.

Los niveles tienen un margen, para que los trabajos no empiecen y se detengan cada pocos segundos cerca de un límite. Se sale de «Cuidado» solo por debajo del 65 %. Se sale de «Retención» solo por debajo del 60 % y nunca antes de 30 segundos desde que empezó.

Cuando empieza una retención, un mensaje **Memory nearly full** va a tus canales de [notificaciones](notifications.md). Dice cuánta memoria usó Downtify, qué estaba en marcha (por ejemplo «downloading (all 6 slots busy) and running Doctor») y cuánta memoria darle a Downtify: un límite de contenedor de tantos GB, o un presupuesto mayor si lo pusiste a mano. Si eso supera lo que tiene el equipo, propone menos descargas en paralelo. El mismo consejo para el mismo trabajo llega como mucho una vez al día. La primera vez que empieza una retención con trabajos grandes esperando, otro mensaje **Memoria** avisa de que esperan.

Cada trabajo de esta página también avisa a esos canales cuando empieza, cuánto lleva y cuando termina o falla: los trabajos del Doctor, la mejora de la biblioteca, la medición de sonoridad, la búsqueda de bitrate bajo y las valoraciones con estrellas (eliges los momentos para cada tarea). La fila de trabajos tiene su propio aviso de **Mantenimiento**: un trabajo espera su turno, un trabajo en espera no pudo empezar o un reinicio detuvo trabajos (se envía un minuto después de arrancar, sin los que siguieron solos).

::: info Todavía no a mitad de un trabajo
Por ahora el presupuesto decide cuándo **empiezan** los trabajos. Un trabajo que ya está en marcha no se pausa a medias; cada trabajo aprenderá a hacerlo cuando se cambie para trabajar en lotes pequeños. Hasta entonces, deja margen al fijar el límite del contenedor (ver más abajo).
:::

## Memoria por tarea

Downtify anota su memoria cada pocos segundos y la guarda por tipo de trabajo, en las últimas 20 veces de cada uno, también tras reiniciar:

| Fila                                  | Cuándo cuenta                                                             |
| ------------------------------------- | ------------------------------------------------------------------------- |
| En reposo (nada en marcha)            | No hay descarga, revisión de vigilancia ni trabajo grande en marcha.      |
| Descargando                           | Hay al menos una descarga en marcha.                                      |
| Todas las plazas de descarga ocupadas | Hay tantas descargas en marcha como permite **Descargas en paralelo**.    |
| Revisiones de vigilancias             | Se está revisando al menos una vigilancia.                                |
| Cada trabajo grande                   | Mientras va ese trabajo (Doctor, mejora de la biblioteca, volumen, etc.). |

Para cada fila, la tabla muestra la **media**, el **pico habitual** (la media del máximo de cada vez, con cuánto supera al reposo), el **máximo** visto y en cuántas **veces** se basa. Una fila que está ocurriendo ahora muestra también su pico actual. Cada cifra es toda la memoria de Downtify mientras iba ese trabajo, incluidos los programas que inicia, así que lo que iba al mismo tiempo también cuenta.

Para dimensionar el contenedor, dale a Downtify al menos el **máximo**, con margen. La cifra **Medido** bajo el límite recomendado lo hace por ti: el mayor uso visto, mantenido por debajo del nivel Cuidado (70 %) del presupuesto automático (85 % del límite), redondeado hacia arriba a GB enteros. Una vez solo cuenta si se ve en al menos dos lecturas, así que la tabla empieza a llenarse unos segundos después de arrancar Downtify.

## El límite de contenedor recomendado

La página suma cuatro partes y redondea el total hacia arriba a GB enteros:

| Parte                         | Tamaño                                                                              |
| ----------------------------- | ----------------------------------------------------------------------------------- |
| Downtify en sí                | Unos 340 MB                                                                         |
| Tu biblioteca                 | Unos 12 MB por cada 1.000 canciones                                                 |
| Descargas a la vez            | Unos 60 MB por cada [descarga en paralelo](download-settings.md#parallel-downloads) |
| Margen para un trabajo grande | Unos 840 MB                                                                         |

Los espacios para descargas de mantenimiento (Ajustes → Descargas) cuentan aquí como descargas simultáneas. Los tamaños salen de medir Downtify con una biblioteca de 70.000 canciones; el tamaño de las descargas es una estimación, porque en esa prueba no se hicieron descargas. Por ejemplo, 70.000 canciones y 8 descargas en paralelo dan 340 + 840 + 480 + 840 = 2.500 MB, así que la página recomienda **3 GB**. Tómalo como un buen punto de partida, no como una promesa: las bibliotecas reales tienen etiquetas más largas, carátulas más grandes y más duplicados que la de la prueba.

## Poner un límite de memoria al contenedor

Sin límite, Downtify puede usar toda la memoria del servidor y todo lo demás sufre. Con un límite, Downtify ve cuánto espacio tiene y mantiene los trabajos dentro de él.

### Docker Compose

Añade `mem_limit` al servicio `downtify` de tu `docker-compose.yml` ([Docker Compose](../getting-started/docker-compose.md)) y ejecuta `docker compose up -d` para aplicarlo:

```yaml
services:
  downtify:
    image: ghcr.io/henriquesebastiao/downtify:latest
    mem_limit: 3g
```

Con `docker run` a secas, añade `--memory`:

```bash
docker run -d --memory 3g -p 8000:8000 ghcr.io/henriquesebastiao/downtify:latest
```

### ZimaOS y otras pantallas de NAS

Abre el menú de la app Downtify y elige **Ajustes** (en algunas versiones, **Editar** o **Configurar**). Busca el límite de memoria, normalmente un control deslizante o un campo en MB o GB cerca del ajuste de CPU, ponlo en el tamaño recomendado y guarda. La app se reinicia con el nuevo límite. Los nombres cambian entre versiones y marcas de NAS; cualquier campo que fije un límite de memoria para el contenedor hace lo mismo que `mem_limit`.

Tras el reinicio, abre la página Mantenimiento: debería mostrar el límite junto al presupuesto, y el presupuesto en **Automático** debería ser el 85 % de él.

## Conviene saber

- Un trabajo no se ejecuta más rápido porque le des más memoria; el presupuesto solo decide cuántos se ejecutan a la vez y cuándo puede empezar uno nuevo.
- Una mejora de la biblioteca en pausa sigue ocupando su turno hasta que la reanudes o la detengas, así que los demás trabajos grandes esperan detrás.
- La búsqueda y el reproductor nunca esperan memoria. Las descargas y las revisiones de vigilancias solo van menos a la vez, o esperan, mientras la memoria está alta (ver los niveles arriba).
- Si en tu sistema nunca se puede leer la memoria (por ejemplo, Downtify se ejecuta fuera de un contenedor en Windows), la página dice que no puede leer el uso de memoria y los trabajos solo se turnan, de uno en uno.
