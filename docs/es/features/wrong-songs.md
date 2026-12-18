---
icon: lucide/search-check
---

# Canciones equivocadas

A veces una descarga de YouTube es el audio equivocado: una **versión limpia** con las groserías tapadas por un pitido, un videoclip con una intro larga, un remix, una grabación en vivo o un cover. **Canciones equivocadas** las encuentra entre las canciones descargadas de YouTube y las lista para que las escuches. No se reemplaza nada hasta que lo digas.

Solo los administradores pueden usarlo (consulta [Usuarios e inicio de sesión](users.md#admins-and-users)).

## Revisar

Abre **Mantenimiento → Canciones equivocadas** y pulsa **Revisar descargas de YouTube**. La primera vez, un mensaje breve explica lo que hace la revisión antes de empezar. La revisión espera su turno en la cola de [Mantenimiento](maintenance.md). Las nuevas descargas de YouTube se revisan al terminar.

Una canción entra en la lista cuando:

- **Versión limpia**: la canción es explícita, pero la subida de YouTube Music no.
- **El título del video indica otra versión**: el título de YouTube dice _live_, _remix_, _cover_, _karaoke_, _sped up_, etc., y el título propio de la canción no.
- **Duración distinta**: el archivo dura más de 10 segundos y más de un 5 % más o menos que la canción.
- **Suena a otra grabación**: [Escuchar a fondo](#listen-deeper) encontró una grabación distinta.
- **Quizá limpia** (en gris): una subida de YouTube normal no indica si es explícita, así que una canción explícita de YouTube normal solo se marca como _quizá_.

Para las canciones descargadas antes de que existiera esta revisión, la marca de explícita y la duración vienen de Deezer.

## Decidir

Cada canción muestra su portada, un reproductor y sus motivos. Pulsa **Es correcta** para conservarla: no vuelve a aparecer salvo que cambie el archivo. Pulsa **Es equivocada** para moverla a **Por reemplazar**. **Deshacer** devuelve una canción a **Por revisar**. Marcar una canción como equivocada también evita que Downtify vuelva a elegir esa misma subida de YouTube para ella.

## Escuchar a fondo

**Escuchar a fondo** toma la huella de cada canción de la lista y pregunta a AcoustID qué grabación es. Necesita una clave de aplicación de AcoustID ([Identificar canciones por el sonido](acoustid.md)). Una grabación distinta añade **Suena a otra grabación**. La misma grabación es solo una nota: una versión limpia tiene la misma huella que la canción, así que sigue en la lista.

## Reemplazar

En **Por reemplazar**, pulsa **Reemplazar ahora**, o deja las canciones ahí para después. Cada canción se intenta primero en Soulseek, como lo hace [Mejorar descargas de YouTube](youtube-upgrade.md), cuando [slskd](slskd-navidrome.md) y la [papelera de música](music-trash.md) están activados. Sin una buena copia de Soulseek, Downtify busca otra subida de YouTube, nunca la que marcaste como equivocada, y cambia el audio como lo hace [Reemplazar audio](replace-audio.md). La copia nueva se revisa otra vez: si sigue pareciendo equivocada, vuelve a **Por revisar**.

Una canción que no se pudo reemplazar se queda en **Por reemplazar** con el motivo, y **Reintentar** intenta solo esa. Mientras las descargas de YouTube están en pausa porque las cookies no tienen sesión ([Cookies de YouTube](youtube-cookies.md)), el paso de YouTube espera.
