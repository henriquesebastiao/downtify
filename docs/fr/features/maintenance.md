---
icon: lucide/activity
---

# Maintenance

Certains travaux passent sur chaque morceau de votre bibliothèque : chercher les paroles manquantes, chercher les fichiers abîmés, mesurer le volume. Sur une grande bibliothèque, ils peuvent utiliser beaucoup de mémoire, et sur un petit serveur, plusieurs à la fois peuvent la remplir entièrement. La page **Maintenance** réunit ces travaux au même endroit et les fait **passer chacun leur tour**, pour que Downtify reste dans la mémoire que vous lui donnez.

Seuls les administrateurs voient la page (voir [Utilisateurs et connexion](users.md#admins-and-users)). Elle se trouve dans la barre latérale, juste après **File d'attente**. L'entrée affiche un nombre tant que des travaux tournent ou attendent. Le bouton **Améliorer la bibliothèque** de la **Bibliothèque** ouvre la page directement sur la section **Améliorer la bibliothèque**.

## Ce que montre la page

- **Mémoire** : la mémoire que Downtify utilise, le **budget** sous lequel il essaie de rester et la limite du conteneur quand il y en a une. Un message apparaît quand la mémoire se remplit.
- **Limite de conteneur recommandée** : la mémoire à donner au conteneur. **Pourquoi ?** montre à quoi sert chaque part de ce nombre. Une fois que Downtify s'est mesuré, un chiffre **Mesuré** suit, calculé d'après l'utilisation la plus haute qu'il a vue.
- **Mémoire par tâche** : la mémoire que Downtify utilise au repos, pendant les téléchargements, quand toutes les places de téléchargement sont prises, pendant les vérifications des suivis et pendant chaque travail (voir [Mémoire par tâche](#memory-by-task)).
- **File d’attente** : les gros travaux, un à la fois.
  - **Mode Focus** : fait attendre les téléchargements normaux pendant que les travaux avancent. Voir [Mode Focus](#focus-mode).
  - **En cours** : chaque gros travail en cours, avec sa progression et, quand on a assez de données, le temps restant approximatif. **Détails** ouvre l'écran propre au travail, où vous pouvez le mettre en pause ou l'arrêter. Pour les travaux qui ont une section sur cette page (**Améliorer la bibliothèque**, **Améliorer les téléchargements YouTube**, **Rapport de faible débit**, **Docteur**, **Volume sonore**, **Notes de Deezer** et **Images d'artistes**), c'est leur section plus bas.
  - **Suivant**, puis les travaux numérotés : ceux qui attendent leur tour, dans l’ordre. **↑** et **↓** montent ou descendent un travail, et **✕** le retire. L’ordre est enregistré et survit à un redémarrage.
  - **Mettre la file en pause** : le travail en cours se termine, puis rien de nouveau ne démarre tant que vous n’appuyez pas sur **Reprendre la file**. C’est distinct de la pause des téléchargements.
  - **Retenue : peu de mémoire** : la mémoire est trop pleine pour lancer le travail suivant. La file reprend d’elle-même quand la mémoire le permet.
- **Arrêtés par un redémarrage** : les travaux qui n’ont pas pu reprendre d’eux-mêmes après un redémarrage de Downtify. Là où la page peut lancer le travail elle-même, **Recommencer** le relance depuis le début. Sinon, **Ouvrir** vous emmène à l’écran du travail ou, s’il en a une, à sa section sur cette page.
- **Lancer un travail** : les travaux qui ne demandent aucun choix (le contrôle de santé du Docteur, la recherche de morceaux abîmés, la recherche de formats à convertir, l'analyse du volume, les notes de Deezer avec les options enregistrées et l'amélioration de la netteté des images d'artistes). Les travaux qui demandent des choix, comme l'[amélioration de la bibliothèque](library-upgrade.md) et le [rapport des bas débits](low-bitrate-report.md), ont plutôt leurs propres sections sur cette page : **Améliorer la bibliothèque**, **Améliorer les téléchargements YouTube** et **Rapport de faible débit**. Un travail déjà en cours ou en attente affiche **En cours** ou **En attente** au lieu d’un bouton.
- **Notes depuis Deezer** : donne des étoiles à vos morceaux dans Navidrome selon leur popularité sur Deezer, avec ses options et son bouton **Lancer maintenant**. C’était avant dans **Réglages → Navidrome** ; voir [Notes depuis Deezer](navidrome-ratings.md).
- **Docteur** : les vérifications et réparations du [Docteur](doctor.md) : le bilan de santé, les formats à convertir, les morceaux abîmés et les albums incomplets. C’était avant dans **Réglages → Docteur**. Son en-tête dit combien de problèmes le dernier bilan a trouvés.
- **Volume sonore** : mesure le volume de chaque morceau pour la [Normalisation du volume](playback-normalization.md) et montre où il en est. L’interrupteur qui active la normalisation reste dans **Réglages → Général**.
- **Images d'artistes** : quand l’affinage quotidien des [images d’artistes](artist-images.md) a tourné pour la dernière fois, un bouton **Affiner maintenant** et si les photos et bannières d’artistes sont téléchargées. **Modifier dans les Paramètres** vous mène à ces deux interrupteurs.
- **Assistant IA** : démarre et arrête l’[assistant IA](doctor.md#ai-helper) du Docteur et liste ses suggestions. Son en-tête dit **En cours** tant qu’il est actif.
- **Récents** : les derniers travaux terminés, arrêtés, échoués, ignorés ou arrêtés par un redémarrage. Un travail est **ignoré** quand un travail dont il avait besoin a échoué ou a été arrêté avant lui, par exemple **Convertir en MP3** après **Chercher les formats à convertir**. Sa ligne dit pourquoi.

La page se met à jour toute seule toutes les quelques secondes ; elle est donc juste après un rechargement ou sur un autre appareil. Les sections de la page se replient : appuyez sur le titre d'une section pour l'ouvrir ou la fermer, et la page retient celles qui sont ouvertes. Une section fermée montre quand même où en est son travail ou combien de morceaux il a trouvés. Les écrans des autres travaux restent où ils sont ; ils indiquent maintenant quand un travail attend son tour. Dans la barre latérale, **Maintenance** a une petite flèche qui ouvre la liste de ses sections, de sorte que chacune est à un clic (la liste est aussi ouverte tant que vous êtes sur la page). Un point marque une section dont une tâche est en cours ou en attente. Sur téléphone et tablette, une rangée de pastilles en haut de la page fait la même chose.

## Quels travaux attendent dans la file

Tout travail qui vérifie ou modifie toute votre bibliothèque passe par la file, d’où que vous le lanciez :

- la [mise à niveau de la bibliothèque](library-upgrade.md), son analyse et son exécution (paroles, pochettes, tags, etc.) ;
- [Améliorer les téléchargements YouTube](youtube-upgrade.md) ;
- [Revérifier les morceaux sans copie slskd](youtube-upgrade.md#rechecking) ;
- chaque travail du [Doctor](doctor.md), comme le bilan de santé, la recherche de morceaux abîmés, la conversion en MP3, les vérifications de slskd et de Navidrome et la fusion des doublons ;
- la recherche de [bas débit](low-bitrate-report.md) et le remplacement de morceaux par de meilleures copies ;
- l’analyse du volume ([Normalisation du volume](playback-normalization.md)) ;
- les [Notes de Deezer](navidrome-ratings.md) ;
- l’amélioration de la netteté des [images d’artistes](artist-images.md).

Un seul tourne à la fois. Si vous en lancez un pendant qu’un autre tourne, il se place à la fin de la file, et l’écran affiche **En file : démarre après** suivi du travail qui le précède. Il démarre de lui-même quand son tour arrive. Une correction d’un seul morceau, comme [Remplacer l’audio](replace-audio.md), est courte, donc elle passe en tête de file. Les exécutions planifiées (la mise à niveau YouTube de la nuit, les notes répétées et l’amélioration quotidienne des images d’artistes) se placent à la fin de la file quand elles sont dues, même quand elle est en pause. Elles ne sont jamais ajoutées deux fois. Reprendre un travail en pause est aussi un lancement : reprendre l’analyse du volume, ou une mise à niveau de la bibliothèque dont la dernière étape a échoué, attend son tour de la même façon. Redemander l’analyse du volume ou les notes en étoiles pendant qu’une attend modifie celle qui attend : votre choix le plus récent est utilisé.

Rien ne se perd : la file est enregistrée. Après un redémarrage, elle reprend d’elle-même, dans le même ordre, et un travail qui tournait redémarre en premier. Quand un travail échoue ou est arrêté, la file continue. Seuls les travaux qui en avaient besoin sont ignorés.

Ceux-ci n’attendent **pas** et ne sont jamais retenus :

- **Les téléchargements et les vérifications de suivi.** Un travail qui attend son tour ne ralentit ni n’arrête jamais un téléchargement, et **Mettre la file en pause** ne met pas les téléchargements en pause. Pour faire attendre les téléchargements, activez le [Mode Focus](#focus-mode).
- **Les sauvegardes et la vérification Wanted.** Elles utilisent plus le réseau que la mémoire, et une sauvegarde ne doit jamais attendre derrière une longue analyse. Pendant qu’elles tournent, le panneau File d’attente les montre à part, sous **Tourne aussi, hors de la file**.

Les travaux lancés par le programme attendent aussi pendant les [Heures calmes](download-settings.md#quiet-hours), si vous en avez défini. La file indique alors jusqu’à quand. Les travaux que vous lancez vous-même s’exécutent quand même.

## Mode Focus

Le **Mode Focus**, en haut du panneau **File d’attente**, donne la priorité aux travaux de maintenance : les téléchargements normaux attendent que la file soit vide. Utilisez-le pour finir plus vite un gros travail. Il est désactivé tant que vous ne l’activez pas, et reste activé après un redémarrage. Il ne lance jamais de travail de lui-même, mais l’activer reprend une file en pause.

Tant qu’il est activé :

- **Ce qui attend :** les téléchargements normaux, les vérifications de suivi, les épisodes de podcast et les morceaux demandés par [Aurral](aurral.md). Les téléchargements déjà en cours se terminent d’abord. Rien n’est perdu : les morceaux en attente restent dans la [file de téléchargement](download-queue.md), dans le même ordre.
- **Ce qui continue :** les travaux de la file, un à la fois comme toujours.
- **Qui reçoit les emplacements en plus :** seulement les travaux qui téléchargent. Ce sont [Améliorer les téléchargements YouTube](youtube-upgrade.md), **Remplacer** dans le [Rapport de faible débit](low-bitrate-report.md) et [Remplacer l’audio](replace-audio.md). Ils peuvent utiliser tous les emplacements de téléchargement, [Téléchargements simultanés](download-settings.md#parallel-downloads) et [Emplacements pour la maintenance](download-settings.md#slots-for-maintenance) réunis. Les autres travaux tournent à leur vitesse normale, sans téléchargements en concurrence.

Le mode Focus se désactive tout seul environ 15 secondes après la fin du dernier travail. Les téléchargements redémarrent alors, et une [notification](notifications.md) vous prévient. Si vous l’activez avec une file vide, il attend votre premier travail. Il prend fin aussi quand :

- vous désactivez l’interrupteur ou appuyez sur **Mettre la file en pause** ;
- un admin appuie sur **Désactiver Focus et reprendre** sur la page **File** des téléchargements. Les téléchargements redémarrent alors, même si vous les aviez mis en pause avant ;
- un travail est resté en pause 10 minutes, pour que les téléchargements ne l’attendent pas indéfiniment.

Si les téléchargements étaient déjà en pause quand vous avez activé Focus :

- **Vous les aviez mis en pause :** les travaux peuvent quand même télécharger tant que Focus est activé. Ensuite, les téléchargements restent en pause, comme avant.
- **Downtify les avait mis en pause** (le disque est presque plein, slskd est hors du réseau Soulseek ou le Doctor vérifie slskd) : cette pause reste en vigueur, donc les travaux qui téléchargent attendent aussi.
- **Une amélioration de la bibliothèque était en cours :** la pause des téléchargements l’a mise en pause aussi, et Focus ne la reprend pas. Appuyez vous-même sur **Reprendre** pour elle, sinon Focus prend fin au bout de 10 minutes.

## Le budget de mémoire

Le **budget** est la mémoire sous laquelle Downtify essaie de rester. Sous **Mémoire**, sur la page, choisissez :

- **Automatique** (par défaut) : 85 % de la limite de mémoire du conteneur. Sans limite de conteneur, la moitié de la mémoire de la machine ; la page indique alors qu'aucune limite n'a été trouvée et vous suggère d'en fixer une.
- **Réglé à la main** : un nombre de Go, de 0,1 à 1024. Utilisez-le quand le nombre automatique ne convient pas à votre installation. Un nombre 0 signifie automatique.

Le nombre affiché comme « utilisée » est la mémoire dont le conteneur a réellement besoin, celle qui compte pour manquer de mémoire. Il ne compte pas le cache que votre système remplit rien qu'en lisant des fichiers de musique, et qui est libéré quand la mémoire est nécessaire. Un tableau de bord qui compte le cache, comme celui d'un NAS, peut afficher un nombre plus grand. Il comprend les programmes que Downtify lance (ffmpeg, yt-dlp, Deno), même sans limite de conteneur.

Downtify regarde la mémoire toutes les quelques secondes et la range dans trois niveaux. Les gros travaux de cette page, la [file de téléchargement](download-queue.md) et les [vérifications des suivis](playlist-monitor.md) les suivent tous :

| Niveau  | Mémoire utilisée        | Gros travaux                      | Téléchargements et vérifications des suivis                                                                                                    |
| ------- | ----------------------- | --------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| Normal  | Moins de 70 % du budget | Tournent l'un après l'autre.      | Comme réglé dans les Paramètres.                                                                                                               |
| Prudent | De 70 % à 85 %          | Un à la fois.                     | La moitié des [téléchargements en parallèle](download-settings.md#parallel-downloads) à la fois, et une vérification de suivi au lieu de deux. |
| Retenue | Plus de 85 %            | Aucun ne démarre ; ils attendent. | Aucun nouveau téléchargement, aucune vérification de suivi ni vérification horaire des fichiers ne démarre.                                    |

Rien de ce qui tourne déjà n'est arrêté : un niveau retient seulement ce qui démarrerait ensuite, et tout reprend de lui-même quand la mémoire redescend. La page File indique quand elle attend de la mémoire ou télécharge plus lentement ; ni l'un ni l'autre n'est une pause.

Un pic bref n'est pas pris pour une montée. Un niveau ne compte qu'une fois que la mémoire est restée à son seuil environ 10 secondes (quelques relevés d'affilée), donc un pic d'une ou deux secondes qu'un relevé attrape par hasard ne change rien. L'exception est 95 % du budget : là, la retenue commence dès le premier relevé, car attendre pourrait être trop tard.

Les niveaux ont un écart, pour que les travaux ne démarrent pas et ne s'arrêtent pas toutes les quelques secondes près d'une limite. On ne quitte « Prudent » que sous 65 %. On ne quitte « Retenue » que sous 60 % et jamais moins de 30 secondes après son début.

Quand une retenue commence, un message **Memory nearly full** part vers vos canaux de [notification](notifications.md). Il indique la mémoire utilisée par Downtify, ce qui tournait (par exemple « downloading (all 6 slots busy) and running Doctor ») et la mémoire à donner à Downtify : une limite de conteneur de tant de Go, ou un budget plus haut si vous l'avez réglé à la main. Si c'est plus que ce que l'ordinateur possède, il propose moins de téléchargements en parallèle. Le même conseil pour le même travail arrive au plus une fois par jour. La première fois qu'une retenue commence avec de gros travaux en attente, un message **Mémoire** distinct indique qu'ils attendent.

Chaque travail de cette page indique aussi à ces canaux quand il démarre, où il en est et quand il se termine ou échoue : les travaux du Doctor, la mise à niveau de la bibliothèque, la mesure du volume sonore, la recherche de faible débit et les notes en étoiles (vous choisissez les moments pour chaque tâche). La file des travaux a son propre message **Maintenance** : un travail attend son tour, un travail en attente n'a pas pu démarrer, ou un redémarrage a arrêté des travaux (envoyé une minute après le démarrage, sans ceux qui ont repris d'eux-mêmes).

::: info Pas encore au milieu d'un travail
Pour l'instant, le budget décide du moment où les travaux **démarrent**. Un travail déjà en cours n'est pas mis en pause en route ; chaque travail apprendra à le faire quand il sera adapté pour travailler par petits lots. D'ici là, laissez de la marge pour la limite du conteneur (voir plus bas).
:::

## Mémoire par tâche

Downtify note sa mémoire toutes les quelques secondes et la garde par type de travail, sur les 20 dernières fois de chacun, même après un redémarrage :

| Ligne                                        | Quand elle compte                                                                       |
| -------------------------------------------- | --------------------------------------------------------------------------------------- |
| Au repos (rien en cours)                     | Aucun téléchargement, aucune vérification de suivi ni aucun gros travail en cours.      |
| Téléchargement                               | Au moins un téléchargement en cours.                                                    |
| Toutes les places de téléchargement occupées | Autant de téléchargements en cours que **Téléchargements en parallèle** le permet.      |
| Vérifications des suivis                     | Au moins un suivi en cours de vérification.                                             |
| Chaque gros travail                          | Pendant que ce travail tourne (Docteur, amélioration de la bibliothèque, volume, etc.). |

Pour chaque ligne, le tableau montre la **moyenne**, le **pic habituel** (la moyenne du maximum de chaque fois, avec l'écart au repos), le **maximum** jamais vu et sur combien de **fois** il repose. Une ligne en cours montre aussi son pic actuel. Chaque chiffre est toute la mémoire de Downtify pendant ce travail, programmes qu'il lance compris : ce qui tournait en même temps compte donc aussi.

Pour dimensionner le conteneur, donnez à Downtify au moins le **maximum**, avec de la marge. Le chiffre **Mesuré** sous la limite recommandée le fait pour vous : l'utilisation la plus haute vue, gardée sous le niveau Prudent (70 %) du budget automatique (85 % de la limite), arrondie au Go supérieur. Une fois ne compte que si elle est vue dans au moins deux relevés, donc le tableau commence à se remplir quelques secondes après le démarrage de Downtify.

## La limite de conteneur recommandée

La page additionne quatre parts et arrondit le total au Go supérieur :

| Part                             | Taille                                                                                   |
| -------------------------------- | ---------------------------------------------------------------------------------------- |
| Downtify lui-même                | Environ 340 Mo                                                                           |
| Votre bibliothèque               | Environ 12 Mo pour 1 000 morceaux                                                        |
| Téléchargements simultanés       | Environ 60 Mo par [téléchargement en parallèle](download-settings.md#parallel-downloads) |
| De la place pour un gros travail | Environ 840 Mo                                                                           |

Les emplacements pour les téléchargements de maintenance (Réglages → Téléchargements) comptent ici comme des téléchargements simultanés. Les tailles viennent de mesures de Downtify sur une bibliothèque de 70 000 morceaux ; la taille des téléchargements est une estimation, car aucun téléchargement n'a été fait dans ce test. Par exemple, 70 000 morceaux et 8 téléchargements en parallèle donnent 340 + 840 + 480 + 840 = 2 500 Mo, la page recommande donc **3 Go**. Prenez cela comme un bon point de départ, pas comme une promesse : les vraies bibliothèques ont des tags plus longs, de plus grandes pochettes et plus de doublons que la bibliothèque de test.

## Fixer une limite de mémoire au conteneur

Sans limite, Downtify peut utiliser toute la mémoire du serveur, et tout le reste en souffre. Avec une limite, Downtify voit la place dont il dispose et garde les travaux dedans.

### Docker Compose

Ajoutez `mem_limit` au service `downtify` de votre `docker-compose.yml` ([Docker Compose](../getting-started/docker-compose.md)), puis lancez `docker compose up -d` pour l'appliquer :

```yaml
services:
  downtify:
    image: ghcr.io/henriquesebastiao/downtify:latest
    mem_limit: 3g
```

Avec un simple `docker run`, ajoutez `--memory` :

```bash
docker run -d --memory 3g -p 8000:8000 ghcr.io/henriquesebastiao/downtify:latest
```

### ZimaOS et autres écrans de NAS

Ouvrez le menu de l'application Downtify et choisissez **Paramètres** (selon les versions, **Modifier** ou **Configurer**). Trouvez la limite de mémoire, en général un curseur ou un champ en Mo ou Go près du réglage du processeur, réglez-la sur la taille recommandée et enregistrez. L'application redémarre avec la nouvelle limite. Les noms diffèrent selon les versions et les marques de NAS ; tout champ qui fixe une limite de mémoire au conteneur fait la même chose que `mem_limit`.

Après le redémarrage, ouvrez la page Maintenance : elle devrait montrer la limite à côté du budget, et le budget en **Automatique** devrait en être 85 %.

## Bon à savoir

- Un travail ne va pas plus vite parce que vous lui avez donné plus de mémoire ; le budget décide seulement du nombre de travaux simultanés et du moment où un nouveau peut démarrer.
- Une amélioration de la bibliothèque en pause garde sa place jusqu'à ce que vous la repreniez ou l'arrêtiez ; les autres gros travaux attendent donc derrière elle.
- La recherche et le lecteur n'attendent jamais la mémoire. Les téléchargements et les vérifications des suivis tournent seulement en plus petit nombre, ou attendent, tant que la mémoire est haute (voir les niveaux ci-dessus).
- Si la mémoire ne peut jamais être lue sur votre système (par exemple Downtify tourne hors conteneur sous Windows), la page indique qu'elle ne peut pas lire l'utilisation de la mémoire et les travaux ne font que passer chacun leur tour, un seul à la fois.
