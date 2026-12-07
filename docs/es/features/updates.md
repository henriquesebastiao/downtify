---
icon: lucide/download
---

# Avisos de actualización

Downtify consulta su propia [página de Releases de GitHub](https://github.com/henriquesebastiao/downtify/releases) una vez por hora. Cuando hay una versión más reciente, aparece un aviso al final de la barra lateral en todas las páginas — en el móvil, un punto en la pestaña **Más** y una línea en la parte superior de su hoja — y en **Ajustes → Acerca de**:

> ✦ Actualización 3.0.1 disponible

Haz clic para abrir esa versión en GitHub.

## Novedades tras una actualización

La primera vez que se abre la app web después de actualizar Downtify, un diálogo **Novedades de Downtify 3.12.0** muestra lo más destacado de la versión, con un botón **Registro de cambios completo** que abre la versión en GitHub y una línea discreta para darle una estrella al repositorio. **Entendido** (o cerrarlo) lo oculta hasta la próxima actualización. **Ajustes → Acerca de → Novedades** lo vuelve a abrir.

- Se recuerda por navegador: cada navegador (y cada persona que inicia sesión en él) lo ve una vez por actualización. Un navegador que nunca abrió Downtify — una instalación nueva — no lo ve.
- Lo más destacado viene incluido en la app, así que el diálogo funciona sin internet; solo los dos enlaces van a GitHub. Una versión sin novedades escritas muestra solo el enlace a su registro de cambios.
- Espera al inicio de sesión y no se abre encima del aviso para cambiar la contraseña predeterminada.

## Cómo funciona

- Una tarea en segundo plano del backend (`downtify/core/update_check.py`) obtiene la última versión de la API de GitHub una vez nada más arrancar y luego cada hora. Es de tipo «lanzar y olvidar»: nada en la interfaz espera por ella.
- La interfaz web lee el resultado en caché de `GET /api/check_update` (consulta la [Referencia de la API](../api-reference.md)) una vez por hora y muestra el aviso cuando encuentra una versión más reciente.
- Las versiones se comparan numéricamente (`2.10.0` < `2.9.0` es falso, a diferencia de una comparación simple de cadenas), y se ignora un prefijo `v` opcional en la etiqueta de la release.

## Si GitHub no está disponible

Una comprobación fallida (host sin conexión, límite de peticiones de GitHub) se registra en el log y simplemente se repite en la siguiente pasada horaria — el resultado anterior, si lo hay, sigue vigente hasta entonces. La comprobación nunca bloquea nada de lo que hace Downtify; no hay ningún error visible para el usuario.

## No se descarga nada automáticamente

Esto solo te *avisa* de que existe una versión nueva — Downtify no se actualiza solo (solo yt-dlp puede, mira más abajo). Para actualizar de verdad, descarga la nueva imagen y vuelve a crear el contenedor:

```bash
docker compose pull
docker compose up -d
```

## Actualizaciones de yt-dlp

YouTube cambia sus páginas cada pocas semanas, y entonces un [yt-dlp](https://github.com/yt-dlp/yt-dlp) antiguo falla en todas las descargas de YouTube hasta que se actualiza. Cada versión de Downtify trae el yt-dlp de su momento, así que un arreglo normalmente espera a la siguiente versión. **Ajustes → Fuentes de audio → YouTube → yt-dlp** puede actualizarlo entre medias. Viene activado; si lo desactivas, se recuerda.

Con **Actualizar yt-dlp automáticamente** activado, una vez al día (y en menos de dos horas cuando las descargas de YouTube siguen fallando) Downtify:

1. pregunta a [PyPI](https://pypi.org/project/yt-dlp/) por la versión más reciente de yt-dlp;
2. descarga su wheel y lo verifica con la suma SHA-256 que publica PyPI;
3. desempaqueta solo el paquete `yt_dlp` en `<data>/yt-dlp/<version>/` (no se instala nada en la imagen ni se ejecuta código de instalación);
4. lo prueba en un proceso aparte: debe leer los formatos de audio de un vídeo de YouTube, igual que empieza una descarga (con tus cookies, si subiste alguna);
5. lo conserva solo si supera la prueba, y lo carga la próxima vez que se inicie Downtify.

Con **Reiniciar cuando esté tranquilo** activado (por defecto), Downtify se reinicia solo después, cuando no hay nada descargando ni ninguna tarea larga (Doctor, mejora de la biblioteca, valoraciones, copia de seguridad…) en marcha. Se reinicia dentro del mismo contenedor, igual que al cambiar el puerto en **Ajustes → Servidor**. **Reiniciar ahora** lo hace al instante.

Si algo sale mal:

- Una versión que no supera la prueba mientras la que está en uso sí la supera nunca se usa.
- Si fallan las dos, puede que YouTube no esté accesible o quiera cookies nuevas: no cambia nada y la próxima comprobación lo intenta de nuevo.
- Una copia guardada que no carga al iniciar Downtify se aparta, y se usa la versión anterior (o la integrada).
- **Volver a …** regresa a la versión anterior, y esa versión más nueva no se vuelve a instalar. **Usar la versión integrada** vuelve al yt-dlp que traía la imagen y desactiva la actualización. Ambas se aplican en el próximo reinicio.

Solo se guardan en disco la versión actual y la anterior. Una actualización de Downtify trae un yt-dlp integrado nuevo; una copia guardada más antigua que él no se usa.

### Cuando las descargas de YouTube siguen fallando

Esté la actualización activada o no, Downtify vigila las descargas de YouTube. Cuando fallan diez seguidas, en al menos tres canciones distintas, por motivos que no tienen que ver con una sola canción (eliminada, privada, bloqueada por región, con restricción de edad) ni con la red, la tarjeta **yt-dlp** lo muestra y la [notificación](notifications.md) **yt-dlp** lo avisa, con el yt-dlp en uso y el último error. Con la actualización desactivada, también avisa cuando sale un yt-dlp más nuevo. La primera descarga de YouTube que vuelve a funcionar envía «funciona de nuevo».

Cuando la mayoría de esos fallos son la comprobación de bots de YouTube («Sign in to confirm you're not a bot»), el mensaje llega en su lugar como la notificación **Cookies de YouTube** y pide [cookies](youtube-cookies.md) nuevas.

### Reparación automática

Cuando las descargas de YouTube siguen fallando, Downtify no solo te avisa. En pocos minutos prueba un arreglo tras otro y se detiene en el primero que pasa la prueba:

1. vaciar la caché de yt-dlp (datos viejos del reproductor o del solucionador);
2. usar los clientes de reproductor propios de yt-dlp en lugar de la lista de Downtify, o al revés. No hace falta reiniciar, y **Usar los clientes de Downtify** lo deshace;
3. la versión más reciente de yt-dlp, si es más nueva que la que se usa;
4. la **versión nightly** más reciente: yt-dlp publica ahí los arreglos para YouTube días antes de una versión estable. Cuando una versión estable más nueva pasa la prueba, la comprobación diaria vuelve a ella;
5. un **Deno** más nuevo, el programa con el que yt-dlp resuelve las comprobaciones JavaScript de YouTube, cuando yt-dlp lo pide o su prueba muestra que no se pueden resolver. Viene del paquete `deno` de PyPI, se verifica con su suma de comprobación y se guarda en `<data>/deno/`.

Los pasos 1 y 2 se ejecutan también con la actualización desactivada; los pasos 3 a 5 necesitan **Actualizar yt-dlp solo**. **Reparar ahora** en la tarjeta de yt-dlp ejecuta los mismos pasos al instante, y la tarjeta muestra la última reparación. La notificación **yt-dlp** dice qué lo arregló o qué se probó.

Cada yt-dlp nuevo trae además el solucionador exacto (`yt-dlp-ejs`) que pide, y cada prueba usa los ajustes de las descargas reales (clientes de reproductor, cookies, Deno), así que una versión que pasa la prueba también descarga.

Cuando el arreglo es un yt-dlp nuevo mientras YouTube falla, Downtify no espera a que se vacíe la cola: las descargas en curso tienen cinco minutos, luego se reinicia y la cola sigue donde se detuvo. Las tareas largas (Doctor, mejora de la biblioteca, copia de seguridad…) siguen retrasando el reinicio.
