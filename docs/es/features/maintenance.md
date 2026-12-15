---
icon: lucide/activity
---

# Mantenimiento

Algunos trabajos recorren todas las canciones de tu biblioteca: buscar letras que faltan, buscar archivos dañados, medir el volumen. En una biblioteca grande pueden usar mucha memoria, y en un servidor pequeño varios a la vez pueden usarla toda. La página **Mantenimiento** reúne estos trabajos en un solo lugar y hace que **esperen su turno**, para que Downtify se mantenga dentro de la memoria que le das.

Solo los administradores ven la página (consulta [Usuarios e inicio de sesión](users.md#admins-and-users)). Está en la barra lateral, justo después de **Cola**. La entrada muestra un número mientras haya trabajos en marcha o esperando.

## Qué muestra la página

- **Memoria**: cuánta memoria usa Downtify, el **presupuesto** por debajo del cual intenta mantenerse y el límite del contenedor cuando existe. Aparece un aviso cuando la memoria se está llenando.
- **Límite de contenedor recomendado**: cuánta memoria darle al contenedor. **¿Por qué?** muestra para qué sirve cada parte de ese número.
- **En marcha ahora**: cada trabajo grande que se está ejecutando, con su progreso y, cuando hay datos suficientes, cuánto falta aproximadamente. **Detalles** abre la pantalla propia del trabajo, donde puedes pausarlo o detenerlo.
- **En espera**: trabajos listos para empezar que esperan su turno, en orden. **Quitar** saca uno de la fila.
- **Detenidos por un reinicio**: trabajos que estaban en marcha o esperando cuando se reinició Downtify. Donde la página puede iniciar el trabajo por sí misma, **Empezar de nuevo** lo hace, desde el principio. Si no, **Abrir** te lleva a la pantalla del trabajo.
- **Iniciar un trabajo**: los trabajos que no necesitan elegir nada (la revisión de salud del Doctor, buscar canciones dañadas, buscar formatos para convertir y el análisis de volumen). Los trabajos que necesitan elecciones, como la [mejora de la biblioteca](library-upgrade.md) y el [informe de baja tasa de bits](low-bitrate-report.md), abren su propia pantalla.
- **Valoraciones de Deezer**: da a tus canciones en Navidrome estrellas según su popularidad en Deezer, con sus opciones y su botón **Ejecutar ahora**. Antes estaba en **Ajustes → Navidrome**; consulta [Valoraciones de Deezer](navidrome-ratings.md).
- **Recientes**: los últimos trabajos que terminaron, se detuvieron o fallaron.

La página se actualiza sola cada pocos segundos, así que es correcta al recargarla o al abrirla en otro dispositivo. Las pantallas de estos trabajos siguen donde estaban; ahora indican cuándo un trabajo espera su turno.

## Qué trabajos esperan en la fila

Estos trabajos pasan por la fila, desde donde los inicies:

- la [mejora de la biblioteca](library-upgrade.md), su análisis y su ejecución (letras, carátulas, etiquetas, etc.);
- del [Doctor](doctor.md): la revisión de salud, buscar canciones dañadas, buscar formatos para convertir y convertir a MP3;
- la búsqueda de [baja tasa de bits](low-bitrate-report.md);
- el análisis de volumen ([Normalización de volumen](playback-normalization.md));
- la revisión de portadas de listas y álbumes.

Si inicias uno mientras otro está ocupado, la pantalla te dice en qué lugar de la fila estás y el trabajo empieza solo cuando le toca. No se pierde nada: la fila se guarda y, tras un reinicio, los trabajos que esperaban aparecen en **Detenidos por un reinicio**. El Doctor hace una revisión a la vez: mientras una revisión del Doctor está en marcha, iniciar otra se rechaza con el mensaje «El Doctor está ocupado» en lugar de ponerse en la fila; vuelve a iniciarla cuando termine la actual.

Estos **no** esperan y nunca se retienen:

- **Descargas y revisiones de seguimientos.** Un trabajo que espera memoria nunca frena ni detiene una descarga.
- **Copias de seguridad, valoraciones con estrellas y la revisión de Wanted.** Usan más la red que la memoria, y una copia de seguridad nunca debe esperar detrás de un análisis largo. Las valoraciones con estrellas y la revisión de Wanted aparecen en **En marcha ahora** mientras se ejecutan.
- **Trabajos del Doctor que pausan la cola de descargas** (el análisis de slskd y la limpieza). Son cortos, y retenerlos dejaría tus descargas en pausa.

## El presupuesto de memoria

El **presupuesto** es la memoria por debajo de la cual Downtify intenta mantenerse. En **Memoria**, en la página, elige:

- **Automático** (por defecto): el 85 % del límite de memoria del contenedor. Sin límite de contenedor, la mitad de la memoria de la máquina; la página avisa de que no encontró ningún límite y te sugiere poner uno.
- **A mano**: un número de GB, de 0,1 a 1024. Úsalo cuando el número automático no encaje con tu instalación. Un número 0 significa automático.

El número que se muestra como «usada» es la memoria que el contenedor realmente necesita, que es la que cuenta para quedarse sin memoria. No incluye la caché que tu sistema llena solo por leer archivos de música, y que se libera cuando hace falta memoria. Un panel que cuenta la caché, como el de un NAS, puede mostrar un número mayor.

Downtify mira la memoria cada pocos segundos y la clasifica en tres niveles:

| Nivel     | Memoria usada                  | Qué ocurre                                                                                                                 |
| --------- | ------------------------------ | -------------------------------------------------------------------------------------------------------------------------- |
| Normal    | Menos del 70 % del presupuesto | Dos trabajos grandes pueden ejecutarse a la vez mientras el uso esté por debajo del 40 % del presupuesto; por encima, uno. |
| Cuidado   | Del 70 % al 85 %               | Un trabajo grande a la vez.                                                                                                |
| Retención | Más del 85 %                   | No empieza ningún trabajo grande. Esperan en la fila.                                                                      |

Los niveles tienen un margen, para que los trabajos no empiecen y se detengan cada pocos segundos cerca de un límite. Se sale de «Cuidado» solo por debajo del 65 %. Se sale de «Retención» solo por debajo del 60 % y nunca antes de 30 segundos desde que empezó.

La primera vez que empieza una retención con trabajos en espera, se envía un aviso de **Memoria** a tus canales de [notificaciones](notifications.md). No se repite mientras dure la retención.

Cada trabajo de esta página también avisa a esos canales cuando empieza, cuánto lleva y cuando termina o falla: los trabajos del Doctor, la mejora de la biblioteca, la medición de sonoridad, la búsqueda de bitrate bajo y las valoraciones con estrellas (eliges los momentos para cada tarea). La fila de trabajos tiene su propio aviso de **Mantenimiento**: un trabajo espera su turno, un trabajo en espera no pudo empezar o un reinicio detuvo trabajos (se envía un minuto después de arrancar, sin los que siguieron solos).

::: info Todavía no a mitad de un trabajo
Por ahora el presupuesto decide cuándo **empiezan** los trabajos. Un trabajo que ya está en marcha no se pausa a medias; cada trabajo aprenderá a hacerlo cuando se cambie para trabajar en lotes pequeños. Hasta entonces, deja margen al fijar el límite del contenedor (ver más abajo).
:::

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
- La fila y los números de memoria no frenan las descargas, la búsqueda ni el reproductor.
- Si en tu sistema nunca se puede leer la memoria (por ejemplo, Downtify se ejecuta fuera de un contenedor en Windows), la página dice que no puede leer el uso de memoria y los trabajos solo se turnan, de uno en uno.
