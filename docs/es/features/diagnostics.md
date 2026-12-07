---
icon: lucide/file-text
---

# Exportar diagnóstico

**Ajustes → Acerca de → Exportar diagnóstico** descarga un archivo de texto que ayuda a otra persona a encontrar qué salió mal: el mantenedor y otros usuarios en un issue de GitHub, o un chat de IA (ChatGPT, Claude, Gemini, …) al que le pidas ayuda. Solo lo ven los administradores.

## Qué contiene el archivo

- **Sistema**: las versiones de Downtify, yt-dlp, Python y ffmpeg, el sistema operativo, si corre en Docker, el uso y el límite de memoria, el espacio libre en disco, cuánto tiempo lleva funcionando Downtify y cuántas canciones tiene la biblioteca.
- **Funciones**: qué integraciones están activadas (slskd, Navidrome, Deemix, AcoustID, notificaciones, …).
- **Ajustes**: todo lo de la página de Ajustes y los ajustes de notificaciones.
- **Entorno**: las variables de entorno que lee Downtify (`DOWNTIFY_*`, `POSTGRES_*`, `DATABASE_DIR`, `DOWNLOAD_DIR`, …).
- **Últimas líneas del registro**: aproximadamente el último 1 MB del registro, con lo más reciente al final.

El archivo se llama `downtify-diagnostics-<date>-<time>.txt`. La base de datos, el historial de escucha, las cuentas, `cookies.txt`, las copias de seguridad y la música nunca están en él.

## Qué se quita

Las contraseñas, claves de API, tokens, enlaces de webhook de Discord y otros, tokens de bot, cookies, firmas de enlaces firmados y direcciones de correo pasan a ser `<removed>`, tanto en los ajustes como en las líneas del registro. Un secreto que nunca se configuró queda vacío, para que se siga viendo si estaba rellenado. Downtify comprueba de tres formas: por el nombre de cada ajuste, por el aspecto de los secretos (`api_key=…`, `user:password@` en un enlace, una dirección de correo) y por los valores secretos que guardaste, aparezcan donde aparezcan.

Las direcciones de servidores, los nombres de usuario, las rutas de carpetas y los nombres de canciones, artistas y listas se conservan a propósito: muchas veces son lo que explica el problema. El archivo es texto plano, así que puedes borrar lo que quieras antes de publicarlo. Léelo antes de publicarlo en cualquier sitio público.

## El archivo de registro

Downtify también escribe su registro en `logs/downtify.log` dentro de la carpeta de datos (`/data/logs` en Docker), hasta dos archivos de 5 MB, borrando primero el más antiguo, así que las líneas de antes de un reinicio o un fallo siguen ahí. Sigue `DOWNTIFY_LOG_LEVEL`. Si no se puede escribir en la carpeta, Downtify sigue registrando solo en la terminal y el archivo dice que aún no hay registro.

## Cómo usarlo

- **Issue de GitHub**: arrastra el archivo al cuadro de texto del issue y cuenta qué hiciste y qué pasó.
- **Chat de IA**: adjunta el archivo (o pega su texto), describe el problema y pregunta qué lo causa.

Consulta también [Solución de problemas](../troubleshooting.md).
