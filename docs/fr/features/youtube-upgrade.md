---
icon: lucide/youtube
---

# Améliorer les téléchargements YouTube

YouTube et YouTube Music donnent un son d’environ **128–160 kbps**. Downtify l’enregistre dans le format choisi, par exemple MP3 320, mais l’étiquette ne peut pas rendre ce que la source n’avait pas : le fichier annonce 320 kbps, le son reste autour de 128. Les vraies copies à 320 kbps viennent de Soulseek (slskd).

**Améliorer les téléchargements YouTube** trouve ces morceaux et remplace chacun par une vraie copie venue de Soulseek, **automatiquement** : il n’y a rien à vérifier. Chaque fichier remplacé va dans la [corbeille musicale](music-trash.md), vous pouvez donc annuler. Quand Soulseek n’a aucune copie assez bonne ou assez sûre, le morceau reste simplement la copie YouTube, et la page dit pourquoi.

Seuls les administrateurs peuvent l’utiliser (voir [Utilisateurs et connexion](users.md#admins-and-users)). Il faut [slskd](slskd-navidrome.md) et la [corbeille musicale](music-trash.md).

## L’ouvrir

Ouvrez-la depuis **Maintenance → Améliorer les téléchargements YouTube**.

Ouvrir la section ne lit et n’écrit rien. Rien n’est remplacé avant que vous appuyiez sur **Démarrer** (ou activiez **Continuer chaque nuit**).

## Ce qu’il trouve

- **Les morceaux que Downtify a téléchargés depuis YouTube ou YouTube Music.** Downtify retient d’où vient chaque téléchargement.
- **Les anciens morceaux avec perte sans source connue** (téléchargés avant que Downtify ne le note). Chacun est vérifié **une fois**, en écoutant où s’arrêtent ses hautes fréquences et comment il a été fabriqué : une conversion YouTube, ou une coupure vers 16 kHz, trahit une origine de faible qualité, quoi que dise l’étiquette. Il faut FFmpeg sur le serveur ; sans lui, seuls les morceaux dont la source YouTube est connue sont améliorés.

Les morceaux venus de Soulseek, de Deemix ou d’un dossier de musique sont laissés tranquilles, tout comme les fichiers sans perte (FLAC). Un morceau dont le son est déjà bon apparaît dans **Déjà bons** et n’est plus vérifié.

## Comment un morceau est amélioré

Pour chaque morceau, Downtify cherche sur Soulseek de la même façon que le [Rapport de faible débit](low-bitrate-report.md), et ne prend qu’une copie **meilleure que la vraie qualité du morceau** (environ 128 kbps pour les morceaux YouTube) : d’abord un MP3 à 320 kbps, puis 256 kbps et plus, puis d’autres formats avec perte à 256 kbps et plus. Les copies sans perte ne sont pas utilisées, et un format de **Formats à éviter** ([Réglages de téléchargement](download-settings.md)) jamais.

Quand la correspondance est nette, Downtify télécharge la copie et la vérifie : audio lisible, bon morceau, à peu près la même durée, vraiment meilleure que votre morceau, et **son propre son ne doit pas la trahir comme étant aussi de faible qualité**. Une copie qui passe remplace le morceau exactement comme **Remplacer** dans le Rapport de faible débit : mêmes tags, pochette et paroles, chaque playlist, j’aime et note déplacés dessus, et l’ancien fichier dans la corbeille musicale de l’administrateur qui a appuyé sur **Démarrer**.

Une copie dont le son ne peut être jugé ni dans un sens ni dans l’autre est prise aussi : elle a déjà passé toutes les autres vérifications. Quand il n’y a que des correspondances approximatives (par exemple un nom de fichier sans artiste, qui pourrait être une autre version), rien n’est téléchargé et le morceau reste la copie YouTube, sous **Correspondances faibles seulement**.

Downtify ménage slskd : un morceau à la fois, une demi-minute entre deux morceaux, et aucune amélioration tant que vos propres téléchargements sont en cours ou attendent dans la [file de téléchargement](download-queue.md). Une file de téléchargement en pause le retient aussi, même vide : la page indique alors **En attente : votre file de téléchargement est en pause**, avec un bouton vers la file. Avec les [Emplacements pour la maintenance](download-settings.md#slots-for-maintenance) activés, il travaille sur autant de morceaux à la fois dans ses propres emplacements, et n’attend plus vos téléchargements (une file en pause le retient toujours).

En [Mode Focus](maintenance.md#focus-mode), vos propres téléchargements attendent et l’amélioration reçoit tous les emplacements de téléchargement. Elle termine d’abord le morceau en cours. Elle ne traite jamais plus de morceaux à la fois que slskd n’en accepte : 8 par type d’emplacement ([Téléchargements simultanés](download-settings.md#parallel-downloads) et [Emplacements pour la maintenance](download-settings.md#slots-for-maintenance)), donc 16 au maximum.

## Le lancer

- **Démarrer** lance un passage en arrière-plan. Vous pouvez quitter la page ; le passage continue et reprend tout seul après un redémarrage.
- **Arrêter** s’arrête tout de suite : un morceau encore en téléchargement est annulé et attend la prochaine exécution (une copie déjà téléchargée est quand même mise en place).
- **Continuer chaque nuit** traite jusqu’à 200 des morceaux restants, chaque nuit à 3:00 (heure du serveur). C’est désactivé par défaut.

Pendant un passage, la page montre le morceau en cours (ou **En attente de la fin de vos téléchargements**) et, la première fois, combien de morceaux sans source connue ont été vérifiés. Les compteurs montrent combien de morceaux ont été **Trouvés**, et combien sont **En attente**, **Améliorés** et **Laissés en copie YouTube**.

La page **File** montre aussi le passage : **Amélioration des téléchargements YouTube**, combien de morceaux restent, le morceau en cours et un lien vers cette page. Quand il ne tourne pas mais que **Continuer chaque nuit** est activé, une ligne discrète indique qu’il tourne chaque nuit à 3:00.

Si slskd ne répond plus, ou perd le réseau Soulseek, le passage s’arrête et le dit ; le morceau en cours sera retenté la prochaine fois. Rien ne tourne en [Mode bibliothèque seule](library-only.md).

## Morceaux laissés en copie YouTube

**Laissés en copie YouTube** regroupe par raison les morceaux pour lesquels Soulseek n’avait aucune copie bonne ou sûre. Ils restent exactement comme ils étaient. Chaque raison dit ce qui peut aider, et **Afficher les morceaux** les liste (les 1 000 premiers d’une raison). Pour les raisons qui signifient qu’aucune copie n’a été trouvée ou acceptée, la ligne de chaque morceau dit quand il a été essayé et avec quels paramètres, et **Autres réglages qu’actuellement** marque les morceaux essayés avec des paramètres qui ont changé depuis. Ces morceaux ne sont jamais retentés d’eux-mêmes, ni au prochain passage, ni la nuit, ni quand les paramètres changent : appuyez sur **Réessayer** sur un groupe, sur **Tout réessayer**, ou lancez une [revérification](#rechecking), quand vous voulez chercher à nouveau.

| Raison                                     | Ce qui peut aider                                                                                                                                                                                 |
| ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Personne ne le partageait**              | Réessayer plus tard ; un délai plus long pour la **Recherche normale** laisse plus de temps aux recherches                                                                                                            |
| **Aucune copie ne correspondait**          | Vérifier les tags du morceau ; aucun paramètre ne change cela ; les autres versions (mix, edit, live, remix…) sont écartées exprès, pour qu’une mauvaise version ne remplace jamais votre morceau |
| **Correspondances faibles seulement**      | Réessayer plus tard : une copie mieux nommée peut apparaître                                                                                                                                      |
| **Correspondance pas assez proche**        | Réessayer plus tard ; aucun paramètre ne change cela                                                                                                                                              |
| **Aucune copie assez bonne**               | Moins de **Formats à éviter**                                                                                                                                                                     |
| **Aucune copie meilleure que la vôtre**    | Rien : **Tout réessayer** l’ignore                                                                                                                                                                |
| **La recherche n’a pas marché**            | Réessayer ; un délai plus long pour la **Recherche normale**                                                                                                                                                          |
| **Pas de titre ni d’artiste**              | Les ajouter au fichier ; **Tout réessayer** l’ignore                                                                                                                                              |
| **Le téléchargement n’a pas abouti**       | Réessayer plus tard ; un délai plus long pour la **Recherche normale** ou **Délai en file**                                                                                                                        |
| **La copie était aussi de faible qualité** | Réessayer : une autre copie sera peut-être vraie                                                                                                                                                  |

Le délai de la **Recherche normale** et **Délai en file** se trouvent dans **Paramètres → Téléchargements et fichiers → Qualité slskd** ; **Formats à éviter** dans **Paramètres → Téléchargements et fichiers**. Pour les autres raisons (mauvais morceau ou mauvaise durée dans la copie, corbeille musicale qui refuse le morceau, fichier impossible à écrire), la page dit quoi faire.

## Revérifier

Quand Soulseek n’avait pas de copie assez bonne, Downtify retient **quand** il a cherché et **selon quels paramètres** il a jugé : les formats autorisés (MP3, M4A, OGG et Opus, moins les **Formats à éviter**), les tolérances de durée et le minimum fixe de 256 kbps de ce travail. **Afficher les morceaux** l’indique sur la ligne de chaque morceau. Les morceaux essayés avant que Downtify n’enregistre les paramètres n’affichent que la date.

**Revérifier les morceaux sans copie slskd** cherche de nouveau ces morceaux sur Soulseek, avec vos paramètres actuels. Cela couvre les raisons qui signifient qu’aucune copie n’a été trouvée ou acceptée : **Personne ne le partageait**, **Aucune copie ne correspondait**, **Correspondances faibles seulement**, **Correspondance pas assez proche**, **Aucune copie assez bonne**, **Aucune copie meilleure que la vôtre**, **La copie était aussi de faible qualité**, **Mauvais morceau dans la copie**, **Durée différente** et **Audio illisible**. Les recherches et téléchargements échoués, les tags manquants et les erreurs d’écriture restent avec **Réessayer**.

- Choisissez **Tous**, **Essayés avant une date** (le début de ce jour, là où vous êtes) ou **Essayés avec d’autres réglages qu’actuellement**. Le bouton indique combien de morceaux cela représente, par exemple **Revérifier 12 morceaux**. Les morceaux essayés avant que Downtify n’enregistre les paramètres ne sont pas dans le troisième choix ; la page dit combien il y en a.
- Rien n’est revérifié tant que vous n’appuyez pas sur le bouton : ni après un changement de paramètres, ni la nuit, ni après une mise à jour.
- Une revérification est un travail de la file de [Maintenance](maintenance.md) : elle attend son tour comme les autres, et une seule revérification attend à la fois (un nouveau choix remplace celle qui attend). Elle a besoin de slskd et de la corbeille musicale, comme **Démarrer**. **Arrêter** fonctionne comme pour un passage.
- Elle n’essaie que les morceaux que votre choix a retenus au moment où vous avez appuyé sur le bouton. Elle ne prend jamais les morceaux en attente et ne cherche jamais de nouveaux morceaux. Après un redémarrage, elle continue avec les morceaux restants ; après **Arrêter**, les autres restent comme ils étaient jusqu’à une nouvelle revérification.
- Une meilleure copie remplace le morceau comme lors d’un passage normal : l’ancien fichier va dans la [corbeille musicale](music-trash.md). Ce qui compte ici : les **Formats à éviter** et les tolérances de durée. Ce travail exige toujours au moins 256 kbps, quel que soit le débit minimal de votre slskd.

## Annuler une amélioration

**Améliorés récemment** liste les derniers morceaux remplacés. Ouvrez la **Corbeille** (**Ouvrir la corbeille**) et restaurez l’ancien fichier ; il revient à côté de la nouvelle copie. Supprimez la nouvelle copie de la Bibliothèque si vous n’en voulez pas.

## API

| Méthode | Chemin                                 | Description                                                                               |
| ------- | -------------------------------------- | ----------------------------------------------------------------------------------------- |
| `GET`   | `/api/library/youtube-upgrade`         | Compteurs, raisons, passage en cours ou non, interrupteur de nuit                         |
| `GET`   | `/api/library/youtube-upgrade/files`   | Les morceaux dans un état (`?status=failed`, `upgraded`, … et `&reason=`)                 |
| `POST`  | `/api/library/youtube-upgrade/start`   | Lancer un passage (`409` quand slskd ou la corbeille musicale est désactivé)              |
| `POST`  | `/api/library/youtube-upgrade/stop`    | S’arrêter tout de suite (un morceau en téléchargement attend)                             |
| `POST`  | `/api/library/youtube-upgrade/retry`   | Retenter les morceaux en échec (`{"reasons": [...]}` pour certaines raisons)              |
| `GET`   | `/api/library/youtube-upgrade/recheck` | Combien de morceaux une revérification essaierait (`?which=all`, `before` ou `different`) |
| `POST`  | `/api/library/youtube-upgrade/recheck` | Lancer une revérification (`{"which": "all"}` ; `409` si aucun morceau ne correspond)     |
| `PUT`   | `/api/library/youtube-upgrade/nightly` | Activer ou désactiver **Continuer chaque nuit** (`{"on": true}`)                          |
