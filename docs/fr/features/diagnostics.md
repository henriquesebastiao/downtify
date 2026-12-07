---
icon: lucide/file-text
---

# Exporter le diagnostic

**Paramètres → À propos → Exporter le diagnostic** télécharge un fichier texte qui aide quelqu’un d’autre à trouver ce qui ne va pas : le mainteneur et d’autres utilisateurs dans une issue GitHub, ou un chat avec une IA (ChatGPT, Claude, Gemini, …) à qui vous demandez de l’aide. Seuls les administrateurs le voient.

## Ce que contient le fichier

- **Système**: les versions de Downtify, yt-dlp, Python et ffmpeg, le système d’exploitation, s’il tourne dans Docker, la mémoire utilisée et sa limite, l’espace disque libre, depuis combien de temps Downtify tourne et combien de morceaux compte la bibliothèque.
- **Fonctions**: les intégrations activées (slskd, Navidrome, Deemix, AcoustID, notifications, …).
- **Paramètres**: tout ce qui se trouve sur la page Paramètres et les réglages des notifications.
- **Environnement**: les variables d’environnement que lit Downtify (`DOWNTIFY_*`, `POSTGRES_*`, `DATABASE_DIR`, `DOWNLOAD_DIR`, …).
- **Dernières lignes du journal**: environ le dernier 1 Mo du journal, les plus récentes en bas.

Le fichier s’appelle `downtify-diagnostics-<date>-<time>.txt`. La base de données, l’historique d’écoute, les comptes, `cookies.txt`, les sauvegardes et la musique n’y sont jamais.

## Ce qui est retiré

Les mots de passe, clés d’API, jetons, liens de webhook Discord et autres, jetons de bot, cookies, signatures de liens signés et adresses e-mail deviennent `<removed>`, dans les paramètres comme dans les lignes du journal. Un secret qui n’a jamais été renseigné reste vide, pour qu’on voie quand même s’il l’était. Downtify vérifie de trois façons : par le nom de chaque réglage, par l’apparence des secrets (`api_key=…`, `user:password@` dans un lien, une adresse e-mail) et par les vraies valeurs secrètes que vous avez enregistrées, où qu’elles apparaissent.

Les adresses des serveurs, les noms d’utilisateur, les chemins de dossiers et les noms de morceaux, d’artistes et de playlists sont gardés exprès : ce sont souvent eux qui expliquent le problème. Le fichier est du texte brut, vous pouvez donc en retirer ce que vous voulez avant de le publier. Relisez-le avant de le publier où que ce soit en public.

## Le fichier journal

Downtify écrit aussi son journal dans `logs/downtify.log` dans le dossier de données (`/data/logs` sous Docker), au plus deux fichiers de 5 Mo, le plus ancien supprimé en premier, si bien que les lignes d’avant un redémarrage ou un plantage sont encore là. Il suit `DOWNTIFY_LOG_LEVEL`. Si le dossier n’est pas accessible en écriture, Downtify continue de journaliser dans le terminal seulement, et le fichier indique qu’il n’y a pas encore de journal.

## Comment l’utiliser

- **Issue GitHub**: glissez le fichier dans la zone de texte de l’issue et dites ce que vous avez fait et ce qui s’est passé.
- **Chat avec une IA**: joignez le fichier (ou collez son texte), décrivez le problème et demandez ce qui le cause.

Voir aussi [Dépannage](../troubleshooting.md).
