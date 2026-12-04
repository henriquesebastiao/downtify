---
icon: lucide/youtube
---

# Améliorer les téléchargements YouTube

YouTube et YouTube Music donnent un son d’environ **128–160 kbps**. Downtify l’enregistre dans le format choisi, par exemple MP3 320, mais l’étiquette ne peut pas rendre ce que la source n’avait pas : le fichier annonce 320 kbps, le son reste autour de 128. Les vraies copies à 320 kbps viennent de Soulseek (slskd).

**Améliorer les téléchargements YouTube** trouve ces morceaux et remplace chacun par une vraie copie depuis Soulseek, **automatiquement**. Chaque fichier remplacé va dans la [corbeille musicale](music-trash.md) : vous pouvez donc annuler. Quand un morceau ne peut pas être amélioré, la page dit pourquoi et ce qui peut aider.

Seuls les administrateurs peuvent l’utiliser (voir [Utilisateurs et connexion](users.md#admins-and-users)). Il faut [slskd](slskd-navidrome.md) et la [corbeille musicale](music-trash.md).

## L’ouvrir

Dans la **Bibliothèque**, ouvrez **Améliorer la bibliothèque** et appuyez sur **Ouvrir** sous **Améliorer les téléchargements YouTube**.

Ouvrir la page ne lit et n’écrit rien. Rien n’est remplacé avant que vous appuyiez sur **Démarrer** (ou activiez **Continuer chaque nuit**).

## Ce qu’il trouve

- **Les morceaux que Downtify a téléchargés depuis YouTube ou YouTube Music.** Downtify retient d’où vient chaque téléchargement.
- **Les anciens morceaux avec perte sans source connue** (téléchargés avant que Downtify ne le note). Chacun est vérifié **une fois**, en écoutant où s’arrêtent ses hautes fréquences et comment il a été fabriqué : une conversion YouTube, ou une coupure vers 16 kHz, trahit une origine de faible qualité, quoi que dise l’étiquette. Il faut FFmpeg sur le serveur ; sans lui, seuls les morceaux dont la source YouTube est connue sont améliorés.

Les morceaux venus de Soulseek, de Deemix ou d’un dossier de musique sont laissés tranquilles, tout comme les fichiers sans perte (FLAC). Un morceau dont le son est déjà bon apparaît dans **Déjà bons** et n’est plus vérifié.

## Comment un morceau est amélioré

Pour chaque morceau, Downtify cherche sur Soulseek de la même façon que le [Rapport de faible débit](low-bitrate-report.md), et ne prend qu’une copie **meilleure que la vraie qualité du morceau** (environ 128 kbps pour les morceaux YouTube) : d’abord un MP3 à 320 kbps, puis 256 kbps et plus, puis d’autres formats avec perte à 256 kbps et plus. Les copies sans perte ne sont pas utilisées, et un format de **Formats à éviter** ([Réglages de téléchargement](download-settings.md)) jamais.

Quand la correspondance est nette, Downtify télécharge la copie et la vérifie : audio lisible, bon morceau, à peu près la même durée, vraiment meilleure que votre morceau, et **son propre son ne doit pas la trahir comme étant aussi de faible qualité**. Une copie qui passe remplace le morceau exactement comme **Remplacer** dans le Rapport de faible débit : mêmes tags, pochette et paroles, chaque playlist, j’aime et note déplacés dessus, et l’ancien fichier dans la corbeille musicale de l’administrateur qui a appuyé sur **Démarrer**.

Quand Downtify n’est pas sûr (une correspondance qui pourrait être une autre version, ou une copie dont le son ne peut pas être vérifié avec certitude), le morceau attend plutôt dans **À vérifier**.

Les morceaux sont traités un par un, avec une courte pause entre eux, pour que les téléchargements gardent leurs places.

## Le lancer

- **Démarrer** lance un passage en arrière-plan. Vous pouvez quitter la page ; le passage continue et reprend tout seul après un redémarrage.
- **Arrêter** s’arrête après le morceau en cours.
- **Continuer chaque nuit** traite jusqu’à 200 des morceaux restants, chaque nuit à 3:00 (heure du serveur). C’est désactivé par défaut.

Pendant un passage, la page montre le morceau en cours et, la première fois, combien de morceaux sans source connue ont été vérifiés. Les compteurs montrent combien de morceaux ont été **Trouvés**, et combien sont **En attente**, **Améliorés**, **Non améliorés** et **À vérifier**.

Si slskd ne répond plus, ou perd le réseau Soulseek, le passage s’arrête et le dit ; le morceau en cours sera retenté la prochaine fois. Rien ne tourne en [Mode bibliothèque seule](library-only.md).

## Quand un morceau ne peut pas être amélioré

**Non améliorés** regroupe les morceaux par raison. Chaque raison dit ce qui peut aider, souvent un paramètre de slskd, et **Afficher les morceaux** les liste. Un morceau en échec n’est pas retenté à chaque passage : appuyez sur **Réessayer** pour un groupe, ou sur **Tout réessayer**. Enregistrer les paramètres de slskd permet aussi de retenter ces morceaux au prochain passage ; rien ne démarre tout seul.

| Raison                                     | Ce qui peut aider                                                                      |
| ------------------------------------------ | -------------------------------------------------------------------------------------- |
| **Personne ne le partageait**              | Réessayer plus tard ; un **Délai total** plus long laisse plus de temps aux recherches |
| **Aucune copie ne correspondait**          | Vérifier les tags du morceau ; aucun paramètre ne change cela                          |
| **Correspondance pas assez proche**        | Réessayer plus tard ; aucun paramètre ne change cela                                   |
| **Aucune copie assez bonne**               | Moins de **Formats à éviter**                                                          |
| **Aucune copie meilleure que la vôtre**    | Rien : **Tout réessayer** l’ignore                                                     |
| **La recherche n’a pas marché**            | Réessayer ; un **Délai total** plus long                                               |
| **Pas de titre ni d’artiste**              | Les ajouter au fichier ; **Tout réessayer** l’ignore                                   |
| **Le téléchargement n’a pas abouti**       | Réessayer plus tard ; un **Délai total** ou un **Délai en file** plus long             |
| **La copie était aussi de faible qualité** | Réessayer : une autre copie sera peut-être vraie                                       |
| **Vous avez refusé la copie**              | **Réessayer** pour le groupe ; **Tout réessayer** l’ignore                             |

**Délai total** et **Délai en file** se trouvent dans **Paramètres → Sources audio → Réglage fin de la qualité et de la correspondance** ; **Formats à éviter** dans **Paramètres → Téléchargements et fichiers**. Pour les autres raisons (mauvais morceau ou mauvaise durée dans la copie, corbeille musicale qui refuse le morceau, fichier impossible à écrire), la page dit quoi faire.

## À vérifier

Chaque morceau dans **À vérifier** montre pourquoi Downtify n’était pas sûr et la copie trouvée : qualité, taille, l’utilisateur qui la partage et sa correspondance. **Accepter** télécharge la copie si besoin, la vérifie et remplace le morceau (une copie dont le son montre une faible qualité est quand même refusée). **Refuser** garde votre fichier tel quel, et le morceau passe dans **Non améliorés** comme **Vous avez refusé la copie**.

## Annuler une amélioration

**Améliorés récemment** liste les derniers morceaux remplacés. Ouvrez la **Corbeille** (**Ouvrir la corbeille**) et restaurez l’ancien fichier ; il revient à côté de la nouvelle copie. Supprimez la nouvelle copie de la Bibliothèque si vous n’en voulez pas.

## API

| Méthode | Chemin                                       | Description                                                                  |
| ------- | -------------------------------------------- | ---------------------------------------------------------------------------- |
| `GET`   | `/api/library/youtube-upgrade`               | Compteurs, raisons, passage en cours ou non, interrupteur de nuit            |
| `GET`   | `/api/library/youtube-upgrade/files`         | Les morceaux dans un état (`?status=failed`, `review`, …)                    |
| `POST`  | `/api/library/youtube-upgrade/start`         | Lancer un passage (`409` quand slskd ou la corbeille musicale est désactivé) |
| `POST`  | `/api/library/youtube-upgrade/stop`          | S’arrêter après le morceau en cours                                          |
| `POST`  | `/api/library/youtube-upgrade/retry`         | Retenter les morceaux en échec (`{"reasons": [...]}` pour certaines raisons) |
| `POST`  | `/api/library/youtube-upgrade/review/accept` | Accepter la copie d’un morceau (`{"file": ...}`)                             |
| `POST`  | `/api/library/youtube-upgrade/review/reject` | Refuser la copie d’un morceau (`{"file": ...}`)                              |
| `PUT`   | `/api/library/youtube-upgrade/nightly`       | Activer ou désactiver **Continuer chaque nuit** (`{"on": true}`)             |
