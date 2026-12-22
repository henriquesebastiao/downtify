---
icon: lucide/share-2
---

# slskd et Navidrome

Deux intégrations facultatives pour les bibliothèques auto-hébergées :

- **[slskd](https://github.com/slskd/slskd)** — téléchargez des morceaux du réseau Soulseek via votre propre serveur slskd, comme source audio supplémentaire à côté de YouTube Music et YouTube.
- **[Navidrome](https://www.navidrome.org/)** — répliquez dans Navidrome les playlists que vous téléchargez, pour qu’elles apparaissent dans n’importe quel client Subsonic.

Les deux sont désactivées par défaut et se configurent dans **Paramètres**.

## Sources audio et ordre de repli

**Paramètres → Sources audio** est une liste ordonnée. Touchez une source pour l’ajouter ou la retirer ; avec plus d’une sélectionnée, utilisez les flèches pour les réordonner. Chaque morceau essaie les sources dans cet ordre et s’arrête à la première qui fournit de l’audio :

| Source | Ce qu’elle fait |
|--------|-------------|
| **YouTube Music** | Celle par défaut. Cherche sur YouTube Music, en se rabattant sur YouTube standard quand il n’y a pas de correspondance acceptable — voir [Comment ça marche](../how-it-works.md#fallback-to-standard-youtube). |
| **YouTube** | Cherche uniquement sur YouTube standard. |
| **SoundCloud** | Désactivée par défaut. Cherche sur SoundCloud et télécharge le titre exact d’un lien SoundCloud collé — [SoundCloud](soundcloud.md). |
| **slskd** | Cherche sur Soulseek via slskd et télécharge le fichier qui correspond le mieux. |

Activer slskd le place en premier dans la liste. Si slskd finit par être la seule source, YouTube Music et YouTube sont quand même essayés après lui, si bien qu’un morceau que slskd ne trouve pas se télécharge quand même. La file de téléchargement indique quelle source a servi chaque morceau.

## slskd

### Configuration

1. Lancez slskd et créez une clé d’API pour Downtify (voir la documentation de slskd).
2. Montez le dossier de téléchargements de slskd dans le conteneur Downtify — le même dossier de l’hôte que celui où slskd écrit. Voir [Docker Compose → Avec slskd](../getting-started/docker-compose.md#with-slskd-soulseek).
3. Dans **Paramètres → slskd (Soulseek)**, activez slskd et renseignez :
    - **URL de slskd** — par ex. `http://slskd:5030` quand les deux conteneurs partagent un réseau Docker.
    - **Clé d’API**.
    - **Dossier de téléchargements** — le chemin *dans le conteneur Downtify* où ce dossier est monté (par défaut `/slskd`), pas le chemin de l’hôte.

L’enregistrement est refusé avec un message d’erreur si slskd est activé sans URL ou clé d’API.

### Tester la connexion

Appuyez sur **Tester la connexion** sous les champs pour les vérifier avant d’enregistrer — il utilise ce qui est saisi dans le formulaire, enregistré ou non, et ne modifie rien. Il indique :

| Résultat | Ce que cela signifie |
|--------|---------------|
| **Connecté à slskd 0.21.4.** | L’adresse est correcte et la clé d’API a été acceptée |
| **slskd est connecté à Soulseek.** / **n’est pas connecté** | Si slskd lui-même est connecté au réseau Soulseek. Sinon, les recherches ne trouvent rien tant qu’il ne l’est pas — un avertissement, puisque les réglages eux-mêmes sont corrects |
| **Downtify peut lire `/slskd`.** / **ne peut pas lire** | Si le dossier de téléchargements ci-dessus existe dans *ce* conteneur et est lisible. La cause habituelle d’un avertissement est un dossier non monté — voir [Configuration](#setup) |
| **slskd a rejeté la clé d’API.** | Le serveur a répondu, mais pas à cette clé |
| **Impossible de joindre … / n’a pas répondu à temps.** | Mauvaise adresse ou mauvais port, le serveur est arrêté, ou il n’est pas joignable depuis le conteneur Downtify |
| **Ne ressemble pas à slskd.** | Quelque chose a répondu, mais pas slskd — souvent un mauvais port, ou un chemin de base manquant dans l’adresse |
| **Le certificat HTTPS n’est pas approuvé.** | Utilisez `http://` sur votre propre réseau, ou un certificat d’une autorité approuvée ; Downtify ne contourne pas la vérification des certificats |

Modifier un champ efface le dernier résultat, puisqu’il ne décrit plus ce qui est dans le formulaire. Le bouton reste désactivé tant que l’adresse et la clé ne sont pas renseignées.

### Comment un morceau est apparié

Downtify cherche dans slskd avec le titre et l’artiste du morceau et classe les résultats selon la proximité du nom de fichier et de la durée avec le morceau. Les fichiers correspondants qu’il peut choisir, et dans quel ordre, sont définis par l’[échelle de qualité](#the-quality-ladder). À chaque étape, il essaie jusqu’à **Tentatives de candidats** fichiers (5 par défaut), l’un après l’autre. Quand un transfert se termine, Downtify vérifie les tags et la durée du fichier par rapport au morceau avant de le conserver. Un fichier dont le nom ou le dossier désigne une autre version du morceau — un mix, edit, dub, VIP, mashup, une démo, une session ou une version acoustique comme `(Josh Harris Mix)` ou `(Radio Edit)` — est ignoré, sauf si le titre, l’album ou l’artiste du morceau lui-même contient ce mot ; `(Original Mix)`, `(Album Version)`, les remasters et les dossiers d’édition comme `Hot Fuss (Deluxe Version)` sont conservés.

Si rien d’acceptable ne se présente, si le transfert ne se termine pas dans la limite de temps de son étape, ou s’il reste en file chez le pair distant sans progresser plus longtemps que le **Délai en file**, Downtify passe à la source audio suivante.

Quand plusieurs personnes partagent des fichiers aussi bons l’un que l’autre pour un morceau, celle dont l’envoi est le plus rapide est sollicitée en premier.

### Des albums entiers en une fois

Quand slskd est votre première source audio et qu’un [artiste suivi](playlist-monitor.md) a une sortie avec au moins trois morceaux à télécharger, Downtify cherche une seule fois l’album entier sur Soulseek. Il choisit le dossier qui en contient le plus (au moins la moitié des morceaux manquants, dans les niveaux de la recherche normale) et y prend les morceaux. Il faut ainsi bien moins de recherches, et l’album vient d’une seule personne au lieu d’une douzaine.

Chaque fichier est toujours vérifié comme les autres. Un morceau absent de ce dossier, ou qui n’arrive pas, vient d’un autre fichier trouvé ou est cherché séparément.

### L’échelle de qualité

**Paramètres → Téléchargements et fichiers → Qualité slskd** décide quels fichiers Soulseek slskd peut choisir. Les fichiers sont classés en niveaux selon leur rendu sonore. Chaque nombre signifie « sonne comme du MP3 à ce débit », et les autres formats sont convertis avec une table intégrée : tout se règle donc en équivalent MP3. Le groupe est toujours affiché et s’applique dès que slskd est activé.

| Niveau | Sonne comme du MP3 | Exemples |
|--------|--------------------|----------|
| **Sans perte** | — | FLAC, WAV, AIFF, APE, WavPack et ALAC (un `.m4a` au-dessus de 500 kbps) |
| **Haute** | 300 kbps et plus | MP3 320, AAC 320 |
| **Moyenne** | 240–299 kbps | MP3 256, AAC 256, MP3 V0 (environ 245 en moyenne) |
| **Basse** | 180–239 kbps | MP3 192–224, AAC 192 |
| **Faible** | 96–179 kbps | MP3 96–160 |
| **Médiocre** | moins de 96 kbps | Tout ce qui est plus bas |
| **Inconnue** | aucun débit indiqué | Fichiers dont le pair ne partage pas le débit |

Un fichier à débit variable (VBR) passe le débit minimal d’un niveau à 85 % de celui-ci, ce qui explique qu’un MP3 V0 compte comme Moyenne. MP3, M4A/AAC et OGG Vorbis comptent 1:1 ; l’Opus compte 1,6 fois (Opus 160 sonne comme du MP3 256). **Modifier par format** affiche et change le débit minimal de chaque niveau dans les kbps propres à chaque format ; une cellule vide suit la liste des niveaux.

La liste va du meilleur niveau au moins bon :

- Cochez un niveau pour l’accepter. Un niveau décoché n’est jamais utilisé. **Sans perte**, **Médiocre** et **Inconnue** sont désactivés par défaut.
- Deux lignes séparent la liste, et chacune se déplace avec les flèches. Au-dessus de **Chercher plus à fond avant de descendre sous cette ligne** se trouve la **Recherche normale** : le niveau coché le plus haut est la cible et le plus bas au-dessus de la ligne est le minimum.
- Entre les deux lignes se trouve le **Dernier recours**. Il n’est tenté qu’après une recherche normale infructueuse et, si **Chercher plus à fond** est activé, après avoir cherché plus à fond : la recherche est relancée avec plus de formulations, et chacune de ces recherches dure plus longtemps et accepte plus de réponses.
- À **YouTube (source suivante)**, le morceau passe à la source suivante de l’[ordre des sources](#audio-sources-and-fallback-order). Les niveaux sous cette ligne forment la **Réserve** : ils ne servent que si les sources suivantes ne trouvent pas non plus le morceau. Un téléchargement YouTube qui échoue après une correspondance ne revient pas à slskd.
- Si slskd est la seule source, les niveaux de réserve suivent simplement le dernier recours.

La liste **Formats** contient MP3, M4A, OGG, Opus et les formats sans perte. Cochez ceux que vous acceptez et réglez leur ordre avec les flèches (au moins un reste coché) : dans chaque niveau, les formats sont essayés dans cet ordre. Par défaut, le niveau passe d’abord : tous les formats du meilleur niveau sont essayés avant le niveau suivant. **Point de départ** remplit toute l’échelle : **Avec perte (recommandé)** ou **Sans perte d’abord** (Sans perte coché, FLAC en premier) ; il affiche **Personnalisé** dès que vous changez quelque chose. **Essayer d’abord le débit le plus élevé** prend le débit le plus haut au sein d’un niveau et d’un format, plutôt que le nom de fichier le plus proche.

L’échelle par défaut est : Haute et Moyenne, puis la ligne **Chercher plus à fond**, puis Basse, puis la ligne **YouTube**, puis Faible, avec les formats MP3, M4A, OGG et Opus dans cet ordre. Le morceau est cherché en Haute et Moyenne. À défaut, slskd cherche plus à fond et accepte Basse. Ensuite le morceau passe à YouTube, et Faible n’est utilisé que si YouTube ne le trouve pas non plus.

Chaque étape a sa propre limite de temps, pour qu’une recherche normale lente n’use pas le temps des étapes suivantes :

| Étape | Limite de temps |
|-------|-----------------|
| **Recherche normale** | 10 minutes par défaut, à partir du moment où le morceau obtient un créneau de téléchargement |
| **Chercher plus à fond + dernier recours** | 5 minutes par défaut |
| **Niveaux de réserve** | 3 minutes par défaut ; utilise les résultats déjà trouvés, sans nouvelle recherche |

**Délai en file** et **Tentatives de candidats** sont dans le même groupe. Un pair qui avait déjà gardé le morceau en file à une étape précédente est ignoré aux suivantes.

::: info Où se situe YouTube dans les niveaux
La liste des niveaux marque **Le mieux de YouTube ≈ ici**, entre Moyenne et Basse.

- **Ce que YouTube télécharge :** de l’Opus à environ 130–160 kbps, qui sonne à peu près entre Moyenne et Basse.
- **Après conversion en « MP3 320 » :** sonne toujours Moyenne ou Basse, ou un peu moins bien, et prend plus de place.
- **Donc :** un fichier Soulseek de niveau Basse ou en dessous ne sonne pas mieux que celui de YouTube. La raison de l’accepter, c’est qu’il a bien plus de chances d’être le bon morceau. Placez la ligne YouTube là où cet échange ne vaut plus la peine pour vous.
:::

::: warning « Formats à éviter » s’applique en plus
[Formats à éviter](download-settings.md#formats-to-avoid) dans **Paramètres → Téléchargements et fichiers** s’applique à tous les téléchargements, slskd compris, en plus de la liste de formats. Un format coché dans l’échelle mais listé là-bas n’est jamais choisi, et sa ligne affiche **Dans Formats à éviter — slskd l’ignorera**. Si tous les formats cochés sont évités, slskd ne peut jamais choisir de fichier. Regardez d’abord là-bas quand un morceau censé être sur Soulseek reste introuvable. Les enceintes Sonos ne peuvent pas lire du tout les fichiers Opus ; si vous en avez, évitez l’Opus là-bas. Un fichier `.ogg` qui se révèle contenir de l’Opus est lui aussi écarté quand l’Opus est évité.
:::

Quand slskd a trouvé le morceau mais seulement dans des niveaux que vous n’avez pas cochés, le panneau [Pourquoi slskd n'a pas servi](download-queue.md#why-slskd-wasnt-used) indique le niveau vu (par exemple `found only Poor`), pour savoir quelle case changer.

**Mise à jour.** Vos anciens réglages (priorité des formats, débits minimaux, priorité stricte des formats, **N’autoriser que les formats listés** et la règle pour les fichiers sans débit) sont convertis à la mise à jour, de sorte que slskd accepte les mêmes fichiers qu’avant. Un débit maximal que vous aviez défini décide si **Sans perte** reste désactivé. Ce qui change, c’est l’ordre d’essai : le meilleur niveau de qualité passe d’abord. Si la **Priorité stricte des formats** était activée, tous les niveaux du premier format sont toujours essayés avant le format suivant (la liste affiche une note) jusqu’à ce que vous choisissiez un **Point de départ**. Une nouvelle installation démarre avec l’échelle par défaut.

### Quand slskd est hors du réseau Soulseek

La page web de slskd peut répondre alors que slskd est coupé du réseau Soulseek : le serveur Soulseek est en panne, ou slskd a été déconnecté et ne parvient pas à se reconnecter. slskd refuse alors toutes les recherches, et chaque morceau serait pris à la place sur la source suivante (YouTube Music, YouTube…) — pour une longue file ou une série de nouveaux [suivis d’artistes](playlist-monitor.md), des milliers de morceaux.

Avant de chercher, Downtify demande à slskd s’il est connecté à Soulseek. S’il ne l’est pas, le morceau passe directement à la source suivante, et le panneau [Pourquoi slskd n'a pas servi](download-queue.md#why-slskd-wasnt-used) le compte comme **slskd était hors du réseau Soulseek**.

**Mettre les téléchargements en pause quand slskd est indisponible** (Paramètres → Sources audio → slskd, `25` par défaut) interrompt cette série. Après ce nombre de morceaux d’affilée que slskd n’a pas pu chercher (hors du réseau, injoignable ou refusant les recherches), Downtify [met la file de téléchargement en pause](download-queue.md#pausing-and-resuming) et prévient les canaux de [notification](notifications.md). Les morceaux que slskd a cherchés sans les trouver ne comptent pas, et tout morceau que slskd cherche remet le compteur à zéro.

Tant que la file est en pause de cette façon, Downtify interroge slskd chaque minute et relance la file dès que slskd est de nouveau connecté, avec un second message. Si vous appuyez vous-même sur **Reprendre les téléchargements** (ou **Mettre en pause**), vous reprenez la main : Downtify cesse d’attendre slskd. Après un redémarrage, la file reste en pause jusqu’à ce que vous la relanciez. `0` désactive cette option.

### Limiter les recherches

Le serveur Soulseek peut bloquer pendant environ 30 minutes un compte qui cherche trop. Un morceau peut demander huit recherches ou plus : de nombreux nouveaux [artistes suivis](playlist-monitor.md) à la fois peuvent donc dépasser de loin ce que le serveur accepte.

**Recherches par 220 secondes** (Paramètres → Sources audio → slskd, `34` par défaut) est le nombre de recherches que Downtify lance pendant ce temps, tous téléchargements, suivis et tâches de maintenance confondus. Un morceau au-delà de la limite affiche **waiting to search** jusqu’à son tour ; il ne passe pas à la source suivante, et l’attente ne compte pas dans son délai maximal. Les gros lots prennent ainsi plus de temps. `0` désactive la limite. Les recherches faites dans slskd même, ou par un autre programme qui l’utilise, ne sont pas comptées : baissez le nombre s’il y en a.

### Laisser les fichiers en place

Avec **Laisser les fichiers slskd en place** activé (par défaut), le fichier téléchargé reste dans le dossier de slskd : Downtify y écrit les métadonnées, la pochette et les paroles, et l’enregistre dans la bibliothèque sous un chemin `slskd/…`. La Bibliothèque, le lecteur et les fichiers M3U utilisent ce chemin, servi via `/media/slskd/…`.

Désactivez-le pour copier le fichier à côté de vos autres téléchargements, selon votre modèle de nom de fichier et les réglages d’[organisation des fichiers](file-organization.md).
Le transfert lui-même reste dans le dossier slskd ; [Stockage et utilisation](storage-usage.md#the-library-not-its-working-copies) compte ces copies à part de la bibliothèque, comme *copies de travail slskd*, pour que vous voyiez la place qu’elles prennent.

::: info
Les fichiers slskd gardent leur format d’origine — ils ne sont pas transcodés vers le format choisi dans les Paramètres.
:::

## Navidrome

### Configuration

1. Assurez-vous que le dossier de musique de Navidrome inclut le dossier de téléchargements de Downtify (et le dossier de slskd, si vous laissez les fichiers slskd en place). Navidrome ne peut ajouter des morceaux à une playlist qu’après les avoir analysés.
2. Dans **Paramètres → Navidrome**, activez Navidrome et saisissez son URL, son nom d’utilisateur et son mot de passe.
3. Facultativement, ajoutez un nom d’utilisateur et un mot de passe d’**admin**. Downtify demande alors à Navidrome d’analyser la bibliothèque avant d’apparier les nouveaux morceaux, au lieu d’attendre l’analyse planifiée de Navidrome.

### Tester la connexion

Appuyez sur **Tester la connexion** sous les champs pour les vérifier avant d’enregistrer — il utilise ce qui est saisi dans le formulaire, enregistré ou non, et ne modifie rien. Il indique :

| Résultat | Ce que cela signifie |
|--------|---------------|
| **Connecté à navidrome 0.53.3.** | L’adresse est correcte et le nom d’utilisateur et le mot de passe ont été acceptés |
| **Ce compte peut lancer des analyses de la bibliothèque.** | Le compte utilisé pour les analyses est admin. C’est le nom d’utilisateur admin que vous avez renseigné, ou le normal si vous l’avez laissé vide |
| **Ce compte ne peut pas lancer d’analyses de la bibliothèque.** | Navidrome ne laisse que les admins lancer une analyse, et ne le dit pas quand Downtify essaie — les nouveaux morceaux apparaissent simplement en retard. Renseignez un nom d’utilisateur et un mot de passe d’admin |
| **Le compte admin n’est pas admin.** | L’identifiant admin saisi fonctionne mais appartient à un utilisateur normal |
| **Navidrome a rejeté le nom d’utilisateur ou le mot de passe admin.** | L’identifiant du compte d’analyse est faux ; l’identifiant principal est signalé séparément |
| **Navidrome cache l’emplacement de ses fichiers.** | Navidrome répond avec un chemin inventé (artiste de l’album / album / numéro - titre) tant que *Report Real Path* n’est pas activé pour le lecteur de Downtify : les titres ne peuvent alors être associés que par leur nom et certains manquent discrètement dans les playlists. Dans Navidrome, ouvrez **Players**, modifiez celui qui porte le nom de client de Downtify (`Downtify` par défaut) et activez **Report Real Path**. La vérification regarde les premiers titres de la bibliothèque ; une bibliothèque vide la fait sauter |
| **Navidrome a rejeté le nom d’utilisateur ou le mot de passe.** | Le serveur a répondu, mais pas à cet identifiant |
| **Impossible de joindre … / n’a pas répondu à temps.** | Mauvaise adresse ou mauvais port, le serveur est arrêté, ou il n’est pas joignable depuis le conteneur Downtify |
| **Ne ressemble pas à Navidrome.** | Quelque chose a répondu, mais pas l’API Subsonic — souvent un mauvais port, ou une URL de base manquante dans l’adresse |
| **Le certificat HTTPS n’est pas approuvé.** | Utilisez `http://` sur votre propre réseau, ou un certificat d’une autorité approuvée ; Downtify ne contourne pas la vérification des certificats |

Les droits d’analyse sont seulement consultés — le test ne lance jamais d’analyse. Modifier un champ efface le dernier résultat, et le bouton reste désactivé tant que l’adresse, le nom d’utilisateur et le mot de passe ne sont pas renseignés.

::: info Rien n’est renvoyé à la page
La réponse ne contient que ce qui a été trouvé — une version, un chemin, un état — jamais votre mot de passe ni la requête faite par Downtify.
:::

### Synchronisation des playlists

La réplication est configurée par les admins (Paramètres → Navidrome) ; les comptes ordinaires ne peuvent pas créer de miroirs, mais leurs téléchargements sont répliqués comme ceux de tout le monde une fois l’intégration activée.

Avec **Créer les playlists dans Navidrome** activé, Downtify crée (ou met à jour) une playlist Navidrome du même nom après :

- la fin du téléchargement d’une playlist Spotify,
- l’ajout de morceaux par un passage du [Suivi de playlists](playlist-monitor.md),
- la suppression de morceaux de la Bibliothèque, ou la [réparation des chemins de la bibliothèque](library-catalog.md#fix-library-paths).

Les morceaux sont appariés aux titres de Navidrome d’abord par chemin, puis par tags. **Rendre publiques les playlists Navidrome** contrôle la visibilité de la playlist dans Navidrome.

::: warning Les fichiers dont les tags ne correspondent pas à la playlist sont supprimés
Quand une playlist est actualisée (après des suppressions, **Réparer les chemins** ou **Télécharger les manquants** sur une playlist déjà complète), un fichier de la bibliothèque enregistré pour un morceau Spotify est **supprimé du disque** si son titre/artiste intégré ne correspond clairement pas à ce morceau — Downtify le traite comme un mauvais téléchargement. Gardez-le à l’esprit si vous modifiez les tags à la main.
:::

### Quand un morceau manque dans une playlist Navidrome

Les administrateurs ouvrent **Détails du morceau** depuis le menu d’un morceau dans la Bibliothèque. On y voit ce que Downtify a enregistré sur le fichier : où il se trouve sur le serveur, ses tags, son titre Spotify, la source qui l’a téléchargé, le nombre de surveillances qui le contiennent et l’ID de morceau Navidrome enregistré. **Vérifier dans Navidrome maintenant** fait les mêmes recherches que la synchronisation des playlists et liste les morceaux proposés par Navidrome, avec les vérifications passées par chacun (chemin, titre, artiste, durée) et la façon dont la correspondance a été faite, ou pourquoi il n’y en a pas. Si Navidrome n’a rien trouvé, il n’a peut-être pas encore scanné le dossier ; si tous les morceaux échouent à la vérification du chemin, voir *Navidrome cache l’emplacement de ses fichiers* plus haut.

### Pochette de playlist

Rien à configurer : avec [Enregistrer la pochette de la playlist](playlist-cover-art.md) activé, Navidrome récupère le `.jpg` que Downtify écrit à côté du M3U de la playlist comme **image auxiliaire (sidecar)** — sa propre façon de résoudre l’image des playlists — tant que son dossier de musique couvre ce fichier. Downtify ne fait aucun appel d’API pour cela.

## Téléchargements de playlists

La page **Bibliothèque** liste sous **Téléchargements de playlists** les playlists Spotify que vous avez téléchargées via Downtify. Dépliez-la pour voir, pour chaque playlist, combien de morceaux sont dans votre bibliothèque par rapport à la liste actuelle des morceaux Spotify. De là, vous pouvez :

- **Télécharger les manquants** — met en file seulement les morceaux pas encore dans votre bibliothèque.
- **Lire** les morceaux déjà téléchargés.
- Déplier une playlist pour voir et télécharger individuellement les morceaux manquants.
- **Supprimer** la playlist — voir ci-dessous.

### Supprimer une playlist

Supprimer une playlist (depuis ce panneau, ou avec **Supprimer la playlist** à côté du filtre de playlists de la Bibliothèque) retire du disque chaque morceau qui lui est enregistré — **y compris les morceaux que d’autres playlists contiennent aussi** — ainsi que son fichier M3U et la [pochette](playlist-cover-art.md) enregistrée à côté, et cesse de la suivre. Les autres playlists qui partageaient ces morceaux voient leur M3U et leur playlist Navidrome réécrits en arrière-plan.
