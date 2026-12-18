---
icon: lucide/search-check
---

# Mauvais titres

Parfois, un téléchargement YouTube est le mauvais audio : une **version propre** aux jurons masqués par un bip, un clip avec une longue intro, un remix, un live ou une reprise. **Mauvais titres** les trouve parmi les titres téléchargés depuis YouTube et les liste pour que vous les écoutiez. Rien n’est remplacé sans votre accord.

Seuls les admins peuvent l’utiliser (voir [Utilisateurs et connexion](users.md#admins-and-users)).

## Vérifier

Ouvrez **Maintenance → Mauvais titres** et appuyez sur **Vérifier les téléchargements YouTube**. La première fois, un court message explique ce que fait la vérification avant que rien ne démarre. La vérification attend son tour dans la file de [Maintenance](maintenance.md). Les nouveaux téléchargements YouTube sont vérifiés dès qu’ils se terminent.

Un titre entre dans la liste quand :

- **Version propre** : le titre est explicite, mais l’envoi YouTube Music ne l’est pas.
- **Le titre de la vidéo indique une autre version** : le titre YouTube dit _live_, _remix_, _cover_, _karaoke_, _sped up_, etc., et le titre du morceau lui-même non.
- **Durée différente** : le fichier dure plus de 10 secondes et plus de 5 % de plus ou de moins que le titre.
- **Semble être un autre enregistrement** : [Écouter de plus près](#listen-deeper) a trouvé un enregistrement différent.
- **Peut-être propre** (en gris) : un envoi YouTube simple ne dit pas s’il est explicite, donc un titre explicite venant de YouTube simple n’est marqué que _peut-être_.

Pour les titres téléchargés avant l’existence de cette vérification, l’indication explicite et la durée viennent de Deezer.

## Décider

Chaque titre affiche sa pochette, un lecteur et ses raisons. Appuyez sur **C’est correct** pour le garder : il ne réapparaît pas, sauf si le fichier change. Appuyez sur **C’est faux** pour le déplacer vers **À remplacer**. **Annuler** remet un titre dans **À examiner**. Marquer un titre comme faux empêche aussi Downtify de choisir à nouveau ce même envoi YouTube pour lui.

## Écouter de plus près

**Écouter de plus près** prend l’empreinte de chaque titre de la liste et demande à AcoustID de quel enregistrement il s’agit. Il faut une clé d’application AcoustID ([Identifier les titres par le son](acoustid.md)). Un enregistrement différent ajoute **Semble être un autre enregistrement**. Le même enregistrement n’est qu’une note : une version propre a la même empreinte que le titre, elle reste donc dans la liste.

## Remplacer

Dans **À remplacer**, appuyez sur **Remplacer maintenant**, ou laissez les titres là pour plus tard. Chaque titre est d’abord essayé sur Soulseek, comme le fait [Améliorer les téléchargements YouTube](youtube-upgrade.md), quand [slskd](slskd-navidrome.md) et la [corbeille musicale](music-trash.md) sont activés. Sans bonne copie Soulseek, Downtify cherche un autre envoi YouTube, jamais celui que vous avez marqué comme faux, et remplace l’audio comme le fait [Remplacer l’audio](replace-audio.md). La nouvelle copie est vérifiée à nouveau : si elle semble encore fausse, elle revient dans **À examiner**.

Un titre qui n’a pas pu être remplacé reste dans **À remplacer** avec la raison, et **Réessayer** ne réessaie que celui-là. Tant que les téléchargements YouTube sont en pause parce que les cookies sont déconnectés ([Cookies YouTube](youtube-cookies.md)), l’étape YouTube attend.
