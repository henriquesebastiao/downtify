---
icon: lucide/activity
---

# Maintenance

Certains travaux passent sur chaque morceau de votre bibliothèque : chercher les paroles manquantes, chercher les fichiers abîmés, mesurer le volume. Sur une grande bibliothèque, ils peuvent utiliser beaucoup de mémoire, et sur un petit serveur, plusieurs à la fois peuvent la remplir entièrement. La page **Maintenance** réunit ces travaux au même endroit et les fait **passer chacun leur tour**, pour que Downtify reste dans la mémoire que vous lui donnez.

Seuls les administrateurs voient la page (voir [Utilisateurs et connexion](users.md#admins-and-users)). Elle se trouve dans la barre latérale, juste après **File d'attente**. L'entrée affiche un nombre tant que des travaux tournent ou attendent.

## Ce que montre la page

- **Mémoire** : la mémoire que Downtify utilise, le **budget** sous lequel il essaie de rester et la limite du conteneur quand il y en a une. Un message apparaît quand la mémoire se remplit.
- **Limite de conteneur recommandée** : la mémoire à donner au conteneur. **Pourquoi ?** montre à quoi sert chaque part de ce nombre.
- **En cours** : chaque gros travail en cours, avec sa progression et, quand on a assez de données, le temps restant approximatif. **Détails** ouvre l'écran propre au travail, où vous pouvez le mettre en pause ou l'arrêter.
- **En attente** : les travaux prêts à démarrer qui attendent leur tour, dans l'ordre. **Retirer** en enlève un de la file.
- **Arrêtés par un redémarrage** : les travaux qui tournaient ou attendaient quand Downtify a redémarré. Là où la page peut lancer le travail elle-même, **Recommencer** le relance depuis le début. Sinon, **Ouvrir** vous mène à l'écran du travail.
- **Lancer un travail** : les travaux qui ne demandent aucun choix (le contrôle de santé du Docteur, la recherche de morceaux abîmés, la recherche de formats à convertir et l'analyse du volume). Les travaux qui demandent des choix, comme l'[amélioration de la bibliothèque](library-upgrade.md) et le [rapport des bas débits](low-bitrate-report.md), ouvrent leur propre écran.
- **Notes depuis Deezer** : donne des étoiles à vos morceaux dans Navidrome selon leur popularité sur Deezer, avec ses options et son bouton **Lancer maintenant**. C’était avant dans **Réglages → Navidrome** ; voir [Notes depuis Deezer](navidrome-ratings.md).
- **Récents** : les derniers travaux terminés, arrêtés ou échoués.

La page se met à jour toute seule toutes les quelques secondes ; elle est donc juste après un rechargement ou sur un autre appareil. Les écrans de ces travaux restent où ils sont ; ils indiquent maintenant quand un travail attend son tour.

## Quels travaux attendent dans la file

Ces travaux passent par la file, d'où que vous les lanciez :

- l'[amélioration de la bibliothèque](library-upgrade.md), son analyse et son exécution (paroles, pochettes, tags, etc.) ;
- pour le [Docteur](doctor.md) : le contrôle de santé, la recherche de morceaux abîmés, la recherche de formats à convertir et la conversion en MP3 ;
- la recherche des [bas débits](low-bitrate-report.md) ;
- l'analyse du volume ([Normalisation du volume](playback-normalization.md));
- la vérification des pochettes de playlists et d'albums.

Si vous en lancez un pendant qu'un autre est occupé, l'écran vous donne votre place dans la file et le travail démarre tout seul à son tour. Rien n'est perdu : la file est enregistrée, et après un redémarrage les travaux qui attendaient apparaissent sous **Arrêtés par un redémarrage**. Le Docteur fait une vérification à la fois : tant qu'une vérification du Docteur est en cours, en lancer une autre est refusé avec le message « Le Docteur est occupé » au lieu d'attendre dans la file ; relancez-la quand la vérification en cours est terminée.

Ceux-ci **n'attendent pas** et ne sont jamais retenus :

- **Les téléchargements et les vérifications de suivis.** Un travail qui attend de la mémoire ne ralentit ni n'arrête jamais un téléchargement.
- **Les sauvegardes, les notes en étoiles et la vérification Wanted.** Ils utilisent plus le réseau que la mémoire, et une sauvegarde ne doit jamais attendre derrière une longue analyse. Les notes en étoiles et la vérification Wanted apparaissent sous **En cours** pendant qu'elles tournent.
- **Les travaux du Docteur qui mettent la file de téléchargement en pause** (l'analyse slskd et le nettoyage). Ils sont courts, et les retenir laisserait vos téléchargements en pause.

## Le budget de mémoire

Le **budget** est la mémoire sous laquelle Downtify essaie de rester. Sous **Mémoire**, sur la page, choisissez :

- **Automatique** (par défaut) : 85 % de la limite de mémoire du conteneur. Sans limite de conteneur, la moitié de la mémoire de la machine ; la page indique alors qu'aucune limite n'a été trouvée et vous suggère d'en fixer une.
- **Réglé à la main** : un nombre de Go, de 0,1 à 1024. Utilisez-le quand le nombre automatique ne convient pas à votre installation. Un nombre 0 signifie automatique.

Le nombre affiché comme « utilisée » est la mémoire dont le conteneur a réellement besoin, celle qui compte pour manquer de mémoire. Il ne compte pas le cache que votre système remplit rien qu'en lisant des fichiers de musique, et qui est libéré quand la mémoire est nécessaire. Un tableau de bord qui compte le cache, comme celui d'un NAS, peut afficher un nombre plus grand.

Downtify regarde la mémoire toutes les quelques secondes et la range dans trois niveaux :

| Niveau  | Mémoire utilisée        | Ce qui se passe                                                                                                      |
| ------- | ----------------------- | -------------------------------------------------------------------------------------------------------------------- |
| Normal  | Moins de 70 % du budget | Deux gros travaux peuvent tourner en même temps tant que l'utilisation est sous 40 % du budget ; au-dessus, un seul. |
| Prudent | De 70 % à 85 %          | Un gros travail à la fois.                                                                                           |
| Retenue | Plus de 85 %            | Aucun gros travail ne démarre. Ils attendent dans la file.                                                           |

Les niveaux ont un écart, pour que les travaux ne démarrent pas et ne s'arrêtent pas toutes les quelques secondes près d'une limite. On ne quitte « Prudent » que sous 65 %. On ne quitte « Retenue » que sous 60 % et jamais moins de 30 secondes après son début.

La première fois qu'une retenue commence avec des travaux en attente, un message **Mémoire** est envoyé à vos canaux de [notifications](notifications.md). Il ne se répète pas tant que la retenue dure.

Chaque travail de cette page indique aussi à ces canaux quand il démarre, où il en est et quand il se termine ou échoue : les travaux du Doctor, la mise à niveau de la bibliothèque, la mesure du volume sonore, la recherche de faible débit et les notes en étoiles (vous choisissez les moments pour chaque tâche). La file des travaux a son propre message **Maintenance** : un travail attend son tour, un travail en attente n'a pas pu démarrer, ou un redémarrage a arrêté des travaux (envoyé une minute après le démarrage, sans ceux qui ont repris d'eux-mêmes).

::: info Pas encore au milieu d'un travail
Pour l'instant, le budget décide du moment où les travaux **démarrent**. Un travail déjà en cours n'est pas mis en pause en route ; chaque travail apprendra à le faire quand il sera adapté pour travailler par petits lots. D'ici là, laissez de la marge pour la limite du conteneur (voir plus bas).
:::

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
- La file et les chiffres de mémoire ne ralentissent ni les téléchargements, ni la recherche, ni le lecteur.
- Si la mémoire ne peut jamais être lue sur votre système (par exemple Downtify tourne hors conteneur sous Windows), la page indique qu'elle ne peut pas lire l'utilisation de la mémoire et les travaux ne font que passer chacun leur tour, un seul à la fois.
