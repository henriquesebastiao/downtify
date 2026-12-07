---
icon: lucide/download
---

# Notifications de mise à jour

Downtify consulte sa propre [page de Releases GitHub](https://github.com/henriquesebastiao/downtify/releases) une fois par heure. Quand une version plus récente est disponible, un avis apparaît en bas de la barre latérale sur chaque page — sur téléphone, un point sur l’onglet **Plus** et une ligne en haut de sa feuille — ainsi que dans **Paramètres → À propos** :

> ✦ Mise à jour 3.0.1 disponible

Cliquez dessus pour ouvrir cette version sur GitHub.

## Nouveautés après une mise à jour

La première fois que l’application web s’ouvre après une mise à jour de Downtify, une fenêtre **Nouveautés de Downtify 3.12.0** présente les points forts de la version, avec un bouton **Journal des modifications complet** qui ouvre la version sur GitHub et une ligne discrète pour mettre une étoile au dépôt. **Compris** (ou la fermer) la masque jusqu’à la prochaine mise à jour. **Paramètres → À propos → Nouveautés** la rouvre.

- C’est mémorisé par navigateur : chaque navigateur (et chaque personne connectée dessus) la voit une fois par mise à jour. Un navigateur qui n’a jamais ouvert Downtify — une nouvelle installation — ne la voit pas.
- Les points forts sont inclus dans l’application, la fenêtre fonctionne donc sans internet ; seuls les deux liens mènent à GitHub. Une version sans points forts rédigés n’affiche que le lien vers son journal des modifications.
- Elle attend la connexion et ne s’ouvre pas par-dessus l’invite à changer le mot de passe par défaut.

## Fonctionnement

- Une tâche d’arrière-plan du backend (`downtify/core/update_check.py`) récupère la dernière version via l’API de GitHub une fois dès le démarrage, puis toutes les heures. C’est du « lancer et oublier » : rien dans l’interface ne l’attend.
- L’interface web lit le résultat mis en cache depuis `GET /api/check_update` (voir la [Référence de l’API](../api-reference.md)) une fois par heure et affiche l’avis quand une version plus récente est trouvée.
- Les versions sont comparées numériquement (`2.10.0` < `2.9.0` est faux, contrairement à une simple comparaison de chaînes), et un préfixe `v` facultatif sur le tag de la release est ignoré.

## Si GitHub est injoignable

Une vérification qui échoue (hôte hors ligne, limite de requêtes GitHub) est consignée dans le journal et simplement retentée au prochain passage horaire — le résultat précédent, s’il existe, reste valable d’ici là. La vérification ne bloque jamais rien d’autre dans Downtify ; aucune erreur n’est montrée à l’utilisateur.

## Rien n’est téléchargé automatiquement

Cela ne fait que vous *signaler* qu’une nouvelle version existe — Downtify ne se met pas à jour tout seul (seul yt-dlp le peut, voir plus bas). Pour mettre à jour, récupérez la nouvelle image et recréez le conteneur :

```bash
docker compose pull
docker compose up -d
```

## Mises à jour de yt-dlp

YouTube modifie ses pages toutes les quelques semaines, et un [yt-dlp](https://github.com/yt-dlp/yt-dlp) trop ancien fait alors échouer tous les téléchargements YouTube jusqu’à sa mise à jour. Chaque version de Downtify embarque le yt-dlp de son époque, donc un correctif attend en général la version suivante. **Paramètres → Sources audio → YouTube → yt-dlp** peut le mettre à jour entre-temps. C’est activé par défaut ; si vous le désactivez, c’est retenu.

Avec **Mettre à jour yt-dlp tout seul** activé, une fois par jour (et dans les deux heures quand les téléchargements YouTube échouent sans cesse), Downtify :

1. demande à [PyPI](https://pypi.org/project/yt-dlp/) la dernière version de yt-dlp ;
2. télécharge son wheel et le vérifie avec la somme SHA-256 publiée par PyPI ;
3. décompresse uniquement le paquet `yt_dlp` dans `<data>/yt-dlp/<version>/` (rien n’est installé dans l’image et aucun code d’installation ne s’exécute) ;
4. le teste dans un processus séparé : il doit lire les formats audio d’une vidéo YouTube, comme au début d’un téléchargement (avec vos cookies, si vous en avez envoyé) ;
5. ne le garde que si le test réussit, et le charge au prochain démarrage de Downtify.

Avec **Redémarrer quand c’est calme** activé (par défaut), Downtify redémarre ensuite tout seul dès que rien ne se télécharge et qu’aucune tâche longue (Doctor, amélioration de la bibliothèque, notes, sauvegarde…) ne tourne. Il redémarre dans le même conteneur, comme lors d’un changement de port dans **Paramètres → Serveur**. **Redémarrer maintenant** le fait tout de suite.

Si quelque chose tourne mal :

- Une version qui échoue au test alors que celle en service le réussit n’est jamais utilisée.
- Si les deux échouent, YouTube est peut-être injoignable ou veut de nouveaux cookies : rien ne change et la vérification suivante réessaie.
- Une copie enregistrée qui ne se charge pas au démarrage de Downtify est mise de côté, et la version précédente (ou celle intégrée) est utilisée à la place.
- **Revenir à …** revient à la version précédente, et la version plus récente n’est pas réinstallée. **Utiliser la version intégrée** revient au yt-dlp fourni avec l’image et désactive la mise à jour. Les deux s’appliquent au prochain redémarrage.

Seules la version actuelle et la précédente sont gardées sur le disque. Une mise à jour de Downtify apporte un nouveau yt-dlp intégré ; une copie enregistrée plus ancienne que lui n’est pas utilisée.

### Quand les téléchargements YouTube échouent sans cesse

Que la mise à jour soit activée ou non, Downtify surveille les téléchargements YouTube. Quand dix échouent d’affilée, sur au moins trois morceaux différents, pour des raisons qui ne tiennent pas à un seul morceau (supprimé, privé, bloqué dans la région, soumis à une limite d’âge) ni au réseau, la carte **yt-dlp** l’affiche et la [notification](notifications.md) **yt-dlp** le signale, avec le yt-dlp utilisé et la dernière erreur. Quand la mise à jour est désactivée, elle indique aussi qu’un yt-dlp plus récent est sorti. Le premier téléchargement YouTube qui fonctionne de nouveau envoie « fonctionne de nouveau ».

Quand la plupart de ces échecs viennent de la vérification anti-robot de YouTube (« Sign in to confirm you're not a bot »), le message arrive plutôt sous la forme de la notification **Cookies YouTube** et demande de nouveaux [cookies](youtube-cookies.md).

### Réparation automatique

Quand les téléchargements YouTube échouent sans arrêt, Downtify ne se contente pas de le dire. En quelques minutes, il essaie une solution après l’autre et s’arrête à la première qui passe le test :

1. vider le cache de yt-dlp (anciennes données du lecteur ou du solveur) ;
2. utiliser les clients de lecture propres à yt-dlp au lieu de la liste de Downtify, ou l’inverse. Aucun redémarrage n’est nécessaire, et **Utiliser les clients de Downtify** revient en arrière ;
3. la dernière version de yt-dlp, si elle est plus récente que celle utilisée ;
4. la dernière **version nightly** : yt-dlp y publie les correctifs YouTube des jours avant une version stable. Dès qu’une version stable plus récente passe le test, la vérification quotidienne y revient ;
5. un **Deno** plus récent, le programme avec lequel yt-dlp résout les vérifications JavaScript de YouTube, quand yt-dlp en demande un ou que son test montre qu’elles ne peuvent pas être résolues. Il vient du paquet `deno` de PyPI, est vérifié avec sa somme de contrôle et rangé dans `<data>/deno/`.

Les étapes 1 et 2 s’exécutent aussi quand la mise à jour est désactivée ; les étapes 3 à 5 demandent **Mettre à jour yt-dlp tout seul**. **Réparer maintenant** sur la carte yt-dlp lance les mêmes étapes tout de suite, et la carte affiche la dernière réparation. La notification **yt-dlp** dit ce qui a réglé le problème, ou ce qui a été essayé.

Chaque nouveau yt-dlp apporte aussi le solveur exact (`yt-dlp-ejs`) qu’il demande, et chaque test utilise les réglages des vrais téléchargements (clients de lecture, cookies, Deno) : une version qui passe le test télécharge donc aussi.

Quand la solution est un nouveau yt-dlp alors que YouTube échoue, Downtify n’attend pas que la file se vide : les téléchargements en cours ont cinq minutes, puis il redémarre et la file reprend là où elle s’était arrêtée. Les longues tâches (Doctor, mise à niveau de la bibliothèque, sauvegarde…) retardent toujours le redémarrage.
