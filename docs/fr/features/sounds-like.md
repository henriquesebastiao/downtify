---
icon: lucide/audio-waveform
---

# Dans le même style

[AudioMuse-AI](https://github.com/NeptuneHub/AudioMuse-AI) est un serveur gratuit que vous hébergez vous-même. Il écoute chaque titre de votre serveur Navidrome, Jellyfin ou autre et détermine lesquels se ressemblent, quoi que disent leurs tags de genre. Connectez-le à Downtify et le menu de chaque titre propose **Dans le même style** : un mix des titres de votre bibliothèque qui en sont les plus proches, à écouter ou à enregistrer comme playlist.

Il ne choisit que parmi la musique que vous avez déjà. Pour trouver des titres que vous n’avez pas encore, utilisez [Similaires](similar.md).

## Connecter AudioMuse-AI

AudioMuse-AI doit déjà être en marche et avoir terminé sa première analyse de votre bibliothèque.

1. En tant qu’administrateur, ouvrez **Paramètres → Apps → AudioMuse-AI** dans Downtify et activez **Utiliser AudioMuse-AI**.
2. Dans **URL d’AudioMuse-AI**, saisissez l’adresse à laquelle le serveur de Downtify le joint, par exemple `http://audiomuse:8000`.
3. Dans **Jeton d’API**, saisissez celui de la configuration d’AudioMuse-AI. Laissez vide si la connexion y est désactivée.
4. Appuyez sur **Tester la connexion**, puis enregistrez.

## Créer un mix

Ouvrez le menu d’un titre et choisissez **Dans le même style**. Le mix commence par ce titre, suivi des autres, les plus proches d’abord. Choisissez **25**, **50** ou **100** titres, puis écoutez-le ou appuyez sur **Enregistrer comme playlist**. Un mix enregistré est une playlist ordinaire : modifiez-la à votre guise, elle ne change pas toute seule.

## Bon à savoir

- Toute personne connectée peut créer des mix, à partir des titres visibles par son compte.
- AudioMuse-AI ne connaît un nouveau titre qu’après sa prochaine analyse. D’ici là, Downtify indique que le titre n’a pas encore été analysé.
- Downtify retrouve les titres cités par AudioMuse-AI d’après l’artiste et le titre. Ceux qui ne sont pas dans la bibliothèque de Downtify sont ignorés : un mix peut donc être plus court que demandé.
- Downtify envoie le titre et l’artiste d’un morceau à votre propre AudioMuse-AI et nulle part ailleurs. Il n’y lance et n’y modifie rien.

## API

Voir [`GET /api/library/sounds-like`](../api-reference.md#get-apilibrarysounds-like) dans la référence de l’API.
