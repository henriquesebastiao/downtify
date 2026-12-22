---
icon: lucide/audio-waveform
---

# Suena parecido

[AudioMuse-AI](https://github.com/NeptuneHub/AudioMuse-AI) es un servidor gratuito que ejecutas tú mismo. Escucha cada canción de tu servidor Navidrome, Jellyfin u otro y averigua cuáles suenan parecido, digan lo que digan sus etiquetas de género. Conéctalo a Downtify y el menú de cada canción tendrá **Suena parecido**: una mezcla de las canciones de tu biblioteca más cercanas a ella, para escuchar o guardar como playlist.

Solo elige entre la música que ya tienes. Para encontrar canciones que aún no tienes, usa [Similares](similar.md).

## Conectar AudioMuse-AI

AudioMuse-AI ya debe estar en marcha y haber terminado el primer análisis de tu biblioteca.

1. Como administrador, abre **Ajustes → Apps → AudioMuse-AI** en Downtify y activa **Usar AudioMuse-AI**.
2. En **URL de AudioMuse-AI**, escribe la dirección en la que lo encuentra el servidor de Downtify, por ejemplo `http://audiomuse:8000`.
3. En **Token de API**, escribe el de la configuración de AudioMuse-AI. Déjalo vacío si allí el inicio de sesión está desactivado.
4. Pulsa **Probar conexión** y luego guarda.

## Crear una mezcla

Abre el menú de una canción y elige **Suena parecido**. La mezcla empieza con esa canción y sigue con las demás, primero las más cercanas. Elige **25**, **50** o **100** canciones y escúchala o pulsa **Guardar como playlist**. Una mezcla guardada es una playlist normal: edítala como quieras, no cambia por sí sola.

## Conviene saber

- Cualquier persona con sesión iniciada puede crear mezclas, a partir de las canciones que puede ver su cuenta.
- AudioMuse-AI no conoce una canción nueva hasta su próximo análisis. Mientras tanto, Downtify indica que la canción aún no se ha analizado.
- Downtify encuentra las canciones que nombra AudioMuse-AI por artista y título. Las que no están en la biblioteca de Downtify se omiten, así que una mezcla puede ser más corta de lo pedido.
- Downtify envía el título y el artista de una canción a tu propio AudioMuse-AI y a ningún otro sitio. Allí no inicia ni cambia nada.

## API

Consulta [`GET /api/library/sounds-like`](../api-reference.md#get-apilibrarysounds-like) en la referencia de la API.
