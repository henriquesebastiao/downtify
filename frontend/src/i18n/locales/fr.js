export default {
  artistSuggestions: {
    title: 'Artistes à suivre',
    listening: 'D’après vos écoutes',
    library: 'D’après votre bibliothèque',
    listeningHelp:
      'Les artistes que vous écoutez le plus. Les écoutes récentes comptent davantage : le poids d’une écoute est divisé par deux tous les {days} jours.',
    libraryHelp:
      'Les artistes qui ont le plus de morceaux, puis d’albums, dans votre bibliothèque.',
    listens: { one: '{count} écoute', other: '{count} écoutes' },
    tracks: { one: '{count} morceau', other: '{count} morceaux' },
    albums: { one: '{count} album', other: '{count} albums' },
    follow: 'Suivre',
    more: 'Afficher plus',
    loading: 'Chargement des suggestions…',
    empty: 'Aucun autre artiste à proposer pour le moment.',
    failed: 'Impossible de charger les suggestions.',
    retry: 'Réessayer',
    choose: 'Quel artiste est {name} ?',
    chooseHelp:
      'Plusieurs artistes YouTube Music pourraient être {name}. Comparez les photos ou ouvrez leurs profils, puis suivez le bon.',
    notFound:
      'Aucun artiste nommé {name} n’a été trouvé sur YouTube Music. Collez plutôt le lien de l’artiste.',
    lookupFailed:
      'La recherche d’artistes est indisponible. Vous pouvez toujours coller un lien.',
    followProfile: 'Suivre cet artiste',
    inspect: 'Ouvrir sur YouTube Music',
    manual: 'Coller un lien',
    cancel: 'Annuler',
  },
  trash: {
    title: 'Corbeille',
    subtitle:
      'Les morceaux retirés de la bibliothèque, gardés {days} jours après leur déplacement. Restaurez-les d’ici là.',
    adminOnly: 'Réservé aux administrateurs',
    adminOnlyHint:
      'Demandez à un administrateur de ce serveur de restaurer un morceau.',
    off: 'La corbeille est désactivée',
    offHint:
      'Sur ce serveur, les morceaux sont supprimés définitivement. La corbeille s’active dans la configuration du serveur (DOWNTIFY_TRASH).',
    inTrash: 'Dans la corbeille',
    exclusions: 'Exclus des téléchargements',
    search: 'Rechercher dans la corbeille',
    restoreSelected: {
      one: 'Restaurer {count} morceau',
      other: 'Restaurer {count} morceaux',
    },
    summary: {
      one: '{count} morceau · {size}',
      other: '{count} morceaux · {size}',
    },
    empty: 'La corbeille est vide',
    emptyHint:
      'Les morceaux mis à la corbeille depuis la bibliothèque apparaissent ici jusqu’à leur expiration.',
    noMatch: 'Rien dans la corbeille ne correspond',
    select: 'Sélectionner « {title} »',
    keptUntil: 'Gardé jusqu’au {date}',
    restore: 'Restaurer',
    retry: 'Réessayer',
    previous: 'Précédent',
    next: 'Suivant',
    exclusionsHint:
      'Les morceaux dont le délai dans la corbeille est écoulé. Les téléchargements automatiques (surveillance de playlists, suivis) les ignorent toujours, jusqu’à ce que vous les réautorisiez.',
    exclusionsEmpty: 'Rien n’est exclu des téléchargements',
    allowDownload: 'Réautoriser',
    allowTitle: 'Autoriser « {title} » à être téléchargé de nouveau ?',
    allowBody:
      'Les téléchargements automatiques pourront le récupérer de nouveau. Rien n’est téléchargé maintenant.',
    move: 'Mettre à la corbeille',
    preparing: 'Vérification des fichiers…',
    confirmTitle: {
      one: 'Mettre {count} morceau à la corbeille ?',
      other: 'Mettre {count} morceaux à la corbeille ?',
    },
    confirmBody:
      'Seuls ces fichiers sont déplacés, avec leurs fichiers de paroles. Ils quittent la bibliothèque pour tout le monde et peuvent être restaurés pendant {days} jours. Leurs playlists et favoris reviennent avec eux, et les téléchargements automatiques les ignorent en attendant.',
    confirmMore: {
      one: 'et {count} autre',
      other: 'et {count} autres',
    },
    pending: {
      one: 'Mise à la corbeille de {count} morceau',
      other: 'Mise à la corbeille de {count} morceaux',
    },
    downloadBlocked:
      'Dans la corbeille : un administrateur doit le réautoriser.',
    states: {
      preview: 'En attente de confirmation',
      pending: 'En attente de déplacement',
      moving: 'Déplacement',
      trashed: 'Dans la corbeille',
      restore_pending: 'En attente de restauration',
      restoring: 'Restauration',
      restored: 'Restauré',
      purging: 'Expiration',
      purged: 'Expiré',
      error: 'Arrêté — fichiers conservés',
    },
    errors: {
      unavailable:
        'La corbeille n’est pas disponible pour le moment. Rien n’a été déplacé.',
      admin_required: 'Seul un administrateur peut utiliser la corbeille.',
      admin_access_revoked:
        'Le compte qui l’a demandé n’est plus administrateur.',
      atomic_move_unsupported:
        'Ce stockage ne peut pas déplacer les fichiers en sécurité. Rien n’a été déplacé.',
      confirmation_expired:
        'La vérification a expiré. Choisissez de nouveau les morceaux.',
      confirmation_invalid:
        'Cette confirmation ne correspond pas à votre compte ou à votre sélection.',
      file_changed:
        'Le fichier a changé après la vérification. Il est resté en place ; choisissez-le de nouveau.',
      file_changed_during_move:
        'Le fichier a changé pendant le déplacement. Il est gardé dans la corbeille pour vérification.',
      file_missing: 'Un fichier manque. Vérifiez le stockage, puis réessayez.',
      filesystem_unavailable:
        'Le stockage n’est pas disponible. Vérifiez-le, puis réessayez.',
      identity_uncertain:
        'Les tags de ce morceau ne suffisent pas à l’exclure des téléchargements automatiques. Rien n’a été déplacé.',
      invalid_path:
        'Ce fichier est hors des dossiers couverts par la corbeille.',
      invalid_selection: 'Choisissez entre 1 et 200 morceaux.',
      item_not_found: 'Ce morceau n’est plus dans la bibliothèque.',
      library_task_active:
        'L’amélioration de la bibliothèque est en cours. Attendez-la ou mettez-la en pause.',
      nas_marker_changed:
        'Le stockage n’est pas celui qu’attend la corbeille. Rien n’a été déplacé.',
      nas_marker_missing:
        'Le stockage attendu n’est pas monté. Rien n’a été déplacé.',
      operation_already_pending: 'Ce morceau est déjà en route.',
      operation_in_progress:
        'Le déplacement est en cours. Attendez-le avant de restaurer.',
      operation_not_complete: 'Attendez la fin de l’étape en cours.',
      preview_busy:
        'Une autre vérification est en cours. Attendez qu’elle se termine.',
      preview_unavailable:
        'La vérification a été interrompue. Choisissez de nouveau les morceaux.',
      restore_collision:
        'Un autre fichier s’y trouve déjà. Rien n’a été écrasé ; le morceau reste dans la corbeille.',
      retention_expired: 'Son délai dans la corbeille est écoulé.',
      root_unavailable: 'Le dossier de musique n’est pas disponible.',
      track_is_playing:
        'Quelqu’un écoute ce morceau. Mettez-le en pause d’abord.',
      trash_file_changed:
        'La copie dans la corbeille a changé. Elle ne sera pas supprimée.',
      trash_file_missing: 'Un fichier de la corbeille manque.',
      trash_ignore_invalid:
        'Le fichier .ignore du dossier de la corbeille n’est pas vide. Rien n’a été déplacé.',
      trash_not_configured: 'La corbeille est désactivée sur ce serveur.',
      trash_permissions_unsafe:
        'D’autres peuvent lire le dossier de la corbeille. Vérifiez ses permissions.',
      unsafe_symlink:
        'Le chemin contient un lien symbolique : il n’est pas touché.',
      unsupported_collection:
        'Le dossier de ce morceau n’est pas couvert par la corbeille.',
      unsupported_lyrics_location:
        'Le dossier des paroles n’est pas couvert par la corbeille. Rien n’a été déplacé.',
    },
  },
  downloadPolicy: {
    block: 'Ne plus télécharger',
    blocked: 'Téléchargements suspendus pour ce titre.',
    confirm: 'Suspendre les téléchargements de ce titre ?',
    confirmHelp:
      'Les nouvelles tentatives seront bloquées. Un transfert partagé déjà lancé peut se terminer. Aucun fichier existant ne sera supprimé.',
    exclusions: 'Titres suspendus',
    empty: 'Aucun titre suspendu.',
    resume: 'Réautoriser',
    timeout: 'Limite de tentatives atteinte',
    manual: 'Suspendu manuellement',
    error: 'Impossible de modifier la suspension.',
    alreadyActive: 'Une tentative pour ce titre est déjà en cours.',
    budget: 'Limite cumulée des tentatives',
    budgetHelp:
      'Suspend automatiquement un titre après ce temps cumulé. Les périodes entre les tentatives ne comptent pas. 0 désactive la limite.',
  },
  playlistNames: { restore: 'Rétablir le nom source' },
  libraryOnly: {
    title: 'Mode bibliothèque seule',
    active: 'Seule la musique de la bibliothèque du serveur est disponible.',
    enable: 'Utiliser uniquement la bibliothèque',
    hint: 'La recherche et les morceaux similaires utilisent votre bibliothèque. Musique externe, aperçus, téléchargements et suivis automatiques sont désactivés.',
    serverHint:
      'S’applique à tous les comptes, navigateurs et clients Android. Attendez la fin des opérations externes avant de l’activer. Le téléphone doit encore joindre le serveur, sauf pour ses morceaux téléchargés.',
    empty: 'Aucun morceau correspondant dans la bibliothèque accessible.',
    similar:
      'Morceaux similaires selon les tags de votre bibliothèque. Aucun fournisseur externe n’est contacté.',
  },
  playlistFavorites: {
    title: 'Playlists favorites',
    add: 'Mettre la playlist en favoris',
    remove: 'Retirer la playlist des favoris',
  },
  savedLinks: {
    title: 'Liens enregistrés',
    hint: 'Les playlists et albums enregistrés depuis leur lien. Ils s’ouvrent en direct : les titres de votre bibliothèque sont lus depuis celle-ci, les autres en streaming. Rien n’est téléchargé.',
    save: 'Enregistrer',
    saved: 'Enregistré',
    saveHint:
      'Garder cette page dans Bibliothèque → Playlists pour l’écouter plus tard. Rien n’est téléchargé.',
    unsaveHint: 'Retirer de vos liens enregistrés',
    added: '« {name} » enregistré dans votre bibliothèque',
    removed: '« {name} » retiré de vos liens enregistrés',
    open: 'Ouvrir la bibliothèque',
    remove: 'Retirer',
  },
  normalization: {
    level: 'Niveau sonore',
    levelNormal: 'Normal',
    levelLouder: 'Plus fort',
    levelMaximum: 'Maximum',
    levelHint:
      'Le volume augmente dans les limites mesurées de chaque titre. Vos fichiers restent inchangés.',
    title: 'Normalisation du volume',
    hint: 'Lisez tous les morceaux à un volume semblable, sans modifier vos fichiers audio.',
    enable: 'Normaliser le volume de lecture',
    enableHint:
      'Utilise le volume mesuré de chaque morceau, amplifie de 12 dB au plus et évite la saturation des crêtes. Les morceaux pas encore mesurés gardent leur niveau d’origine.',
    analysisHint:
      'L’analyse lit chaque morceau une fois en arrière-plan ; les passages suivants ne mesurent que les fichiers nouveaux ou modifiés. Elle ne démarre jamais seule, même après un redémarrage.',
    progress: '{done} / {total} analysés · {failed} en échec',
    analyze: 'Analyser la bibliothèque',
    pause: 'Mettre l’analyse en pause',
    resume: 'Reprendre l’analyse',
    pausing: 'Fin des fichiers en cours avant la pause…',
    states: {
      ready: 'Volume mesuré appliqué au morceau en cours.',
      silent: 'Morceau silencieux : niveau d’origine conservé.',
      unanalysed:
        'Ce morceau n’est pas encore mesuré : niveau d’origine conservé.',
      unavailable: 'Normalisation indisponible : niveau d’origine conservé.',
    },
  },
  externalPlaylistImport: {
    open: 'Importer les playlists des dossiers',
    title: 'Playlists de vos dossiers de musique',
    hint: 'Choisissez les playlists à ajouter, 50 au maximum par ajout. Seuls les morceaux disponibles sont référencés. Les fichiers sources et les audios restent inchangés.',
    loading: 'Recherche des fichiers de playlists…',
    empty:
      'Aucun fichier de playlist M3U ou M3U8 trouvé dans les dossiers ajoutés.',
    counts:
      '{count} disponibles · {missing} indisponibles · {duplicates} entrées répétées',
    existing: 'Déjà ajoutée sous le nom {name}',
    preview: 'Aperçu des 30 premiers morceaux',
    truncated: 'La recherche a atteint sa limite ; cette liste est incomplète.',
    add: 'Ajouter la sélection ({count})',
    result:
      '{added} ajoutées · {existing} déjà présentes · {failed} à vérifier ou non importées',
  },
  collaboration: {
    canEdit: 'Peut ajouter et retirer des titres',
    copyHint:
      'Cette playlist suit sa source : personne d’autre ne peut modifier ses titres. Partagez plutôt une copie modifiable : elle reste à vous, et l’originale continue de suivre sa source.',
    copy: 'Partager une copie modifiable',
    byEditor: 'par {owner} · vous pouvez ajouter et retirer des titres',
  },
  language: {
    name: 'Français',
  },
  buy: {
    menu: 'Soutenir l’artiste',
    title: 'Soutenir l’artiste',
    body: 'Achetez la musique, ou visitez le site de l’artiste.',
    inStore: 'Ouvrir dans la boutique',
    search: 'Rechercher « {query} »',
    website: 'Site officiel',
    failed: 'Impossible d’interroger les boutiques.',
    note: 'Bandcamp reverse l’essentiel de chaque vente à l’artiste. Ce sont de simples liens : Downtify ne vend rien et n’en tire aucun revenu.',
  },
  playlistSearch: {
    placeholder: 'Rechercher dans cette playlist',
    all: 'Tous',
    missing: 'Manquants',
    failed: 'Échoués',
    notInNavidrome: 'Absents de Navidrome',
    fromFolders: 'Vos dossiers',
    unknownSource: 'Source inconnue',
    showing: '{count} sur {total}',
    noMatch: 'Aucun résultat',
    noMatchHint: 'Essayez d’autres mots ou un autre filtre.',
  },
  whatsNew: {
    title: 'Nouveautés de Downtify {version}',
    intro: 'Downtify a été mis à jour en {version}. Voici ce qui a changé :',
    noHighlights:
      'Downtify a été mis à jour en {version}. La liste complète des changements est sur GitHub.',
    changelog: 'Journal des modifications complet',
    gotIt: 'Compris',
    star: 'Vous aimez Downtify ? Donnez-lui une étoile sur GitHub',
    reopen: 'Nouveautés',
    reopenHint:
      'Les points forts de cette version et un lien vers son journal des modifications complet.',
  },
  common: {
    cancel: 'Annuler',
    confirm: 'Confirmer',
    close: 'Fermer',
    delete: 'Supprimer',
    refresh: 'Actualiser',
    retry: 'Réessayer',
    clear: 'Effacer',
    more: 'Plus',
    seeAll: 'Tout voir',
    show: 'Afficher',
    hide: 'Masquer',
    undo: 'Annuler',
    unknownArtist: 'Artiste inconnu',
    tracks: { one: '{count} titre', other: '{count} titres' },
    albums: { one: '{count} album', other: '{count} albums' },
    artists: { one: '{count} artiste', other: '{count} artistes' },
    lengthMinutes: '{minutes} min',
    lengthHours: '{hours} h {minutes} min',
  },
  nav: {
    main: 'Principal',
    home: 'Accueil',
    search: 'Recherche',
    library: 'Bibliothèque',
    queue: 'File d’attente',
    monitor: 'Surveillance',
    discover: 'Découvrir',
    stats: 'Statistiques',
    podcasts: 'Podcasts',
    charts: 'Classements',
    similar: 'Similaires',
    settings: 'Paramètres',
    more: 'Plus',
    playlists: 'Playlists',
    back: 'Retour',
    forward: 'Suivant',
    collapse: 'Réduire la barre latérale',
    expand: 'Déployer la barre latérale',
    updateAvailable: 'Mise à jour {version} disponible',
    signOut: 'Se déconnecter',
    signOutAs: 'Se déconnecter ({name})',
  },
  actions: {
    play: 'Lire',
    playAll: 'Tout lire',
    playItem: 'Lire {name}',
    playPreview: 'Écouter un extrait de {name}',
    pausePreview: "Mettre en pause l'extrait de {name}",
    previewLabel: 'Extrait',
    noPreview: 'Aucun extrait trouvé pour {name}',
    shuffle: 'Aléatoire',
    playNext: 'Lire ensuite',
    addToQueue: 'Ajouter à la file',
    addToPlaylist: 'Ajouter à la playlist',
    goToAlbum: 'Aller à l’album',
    goToArtist: 'Aller à l’artiste',
    download: 'Télécharger',
    downloadItem: 'Télécharger {name}',
    delete: 'Supprimer de la bibliothèque',
  },
  home: {
    greetingMorning: 'Bonjour',
    greetingAfternoon: 'Bon après-midi',
    greetingEvening: 'Bonsoir',
    greetingNight: 'Encore debout ?',
    lead: 'Collez un lien pour le télécharger, ou cherchez quelque chose de nouveau.',
    inputLabel: 'Lien ou recherche',
    inputPlaceholder:
      'Lien Spotify ou YouTube Music, ou un artiste, album, titre…',
    getIt: 'Récupérer',
    hintSpotify: 'Titres, albums, playlists et artistes',
    hintYoutube: 'Titres, albums, playlists et artistes YouTube Music',
    hintDeezer: 'Titres, albums, playlists et artistes Deezer',
    hintSoundcloud: 'Titres SoundCloud',
    hintCsv: 'Importer un CSV (Soundiiz, Exportify…)',
    downloading: 'Téléchargement en cours',
    waiting: {
      one: '{count} autre en attente',
      other: '{count} autres en attente',
    },
    openQueue: 'Ouvrir la file',
    yourLibrary: 'Votre bibliothèque',
    openLibrary: 'Ouvrir la bibliothèque',
    size: 'Sur le disque',
    jumpBackIn: 'Reprendre l’écoute',
    recentlyAdded: 'Ajouts récents',
    playlists: 'Vos playlists',
    kind: {
      album: 'Album',
      playlist: 'Playlist',
      artist: 'Artiste',
      library: 'Bibliothèque',
    },
    step1Title: 'Trouvez de la musique',
    step1Body:
      'Cherchez sur YouTube Music, ou collez un lien Spotify ou YouTube Music vers un titre, un album ou une playlist.',
    step2Title: 'Téléchargez-la',
    step2Body:
      'Downtify récupère l’audio et renseigne chaque fichier : titre, artiste, album, pochette et paroles.',
    step3Title: 'Écoutez partout',
    step3Body:
      'Écoutez ici, synchronisez des playlists avec la surveillance, ou pointez Jellyfin, Plex ou Navidrome vers votre bibliothèque.',
  },
  search: {
    title: 'Recherche',
    subtitle: 'Trouvez titres, albums et artistes sur YouTube Music.',
    placeholder: 'Cherchez, ou collez un lien Spotify ou YouTube Music',
    searchButton: 'Rechercher',
    open: 'Ouvrir',
    resultsFor: 'Résultats pour « {query} »',
    searching: 'Recherche…',
    failed: 'La recherche a échoué',
    noResults: 'Aucun résultat',
    noResultsHint:
      'Essayez d’autres mots — un artiste et un titre donnent souvent les meilleurs résultats.',
    all: 'Tout',
    songs: 'Titres',
    albums: 'Albums',
    artists: 'Artistes',
    artist: 'Artiste',
    showAllSongs: 'Afficher les {count} titres',
    recent: 'Recherches récentes',
    inLibrary: 'Dans la bibliothèque',
    explicit: 'Explicite',
    openSource: 'Ouvrir dans YouTube Music',
    typeAlbum: 'Album',
    typeSingle: 'Single',
    typeEp: 'EP',
    unsupportedLink:
      'Downtify ne peut pas télécharger ce lien. Collez un titre, un album ou une playlist Spotify, un lien YouTube Music ou un titre SoundCloud.',
    tipSearchTitle: 'Cherchez par nom',
    tipSearchBody:
      'Tapez un artiste, un album ou un titre — les résultats viennent de YouTube Music.',
    tipSpotifyTitle: 'Collez un lien Spotify',
    tipSpotifyBody:
      'Titres, albums et playlists entières, avec les tags et pochettes de Spotify.',
    tipYoutubeTitle: 'Collez un lien YouTube Music',
    tipYoutubeBody:
      'Titres, albums, playlists — ou la page d’un artiste pour voir toutes ses sorties.',
  },
  charts: {
    title: 'Classements',
    subtitle: 'Le classement mondial de Deezer : ce qui cartonne en ce moment.',
    failed: 'Impossible de charger le classement',
    empty: 'Rien dans le classement pour le moment',
    playlist: 'Playlist',
  },
  similar: {
    title: 'Similaires',
    subtitle:
      'Des morceaux proches de celui que vous nommez, via YouTube Music.',
    artist: 'Artiste',
    artistPlaceholder: 'Cher',
    track: 'Morceau',
    trackPlaceholder: 'Believe',
    searchButton: 'Trouver des similaires',
    resultsFor: 'Proches de « {track} » par {artist}',
    resultsForArtist: 'Proches de {artist}',
    resultsForTrack: 'Proches de « {track} »',
    failed: 'Impossible de trouver des morceaux similaires',
    noResults: 'Rien de similaire trouvé',
    noResultsHint: 'Vérifiez l’orthographe de l’artiste et du titre.',
    findSimilar: 'Trouver des morceaux similaires',
    noDownloadMatch: 'Aucun résultat téléchargeable pour « {name} »',
    resolveFailed: 'Impossible de préparer ce morceau au téléchargement',
    tipSimilarTitle: 'Partez d’un morceau',
    tipSimilarBody:
      'Tapez l’artiste ou le morceau — YouTube répond avec son mix pour lui.',
    tipDownloadTitle: 'Écoutez en entier',
    tipDownloadBody:
      'Chaque ligne se lit en entier dans le lecteur ; téléchargez vos préférés.',
  },
  stream: {
    failed: 'Impossible de lire « {name} ».',
  },
  finder: {
    placeholder: 'Cherchez un artiste, un album ou un titre',
    resultsFor: 'Résultats pour « {query} »',
    songsBy: 'Titres de {name}',
    path: 'Emplacement',
    artistColumn: 'Artiste',
    tracksColumn: 'Titres',
    resizeColumn: 'Redimensionner la colonne',
    collapseColumn: 'Réduire la colonne',
    expandColumn: 'Développer la colonne',
    resizeHint:
      'Faites glisser pour redimensionner · double-clic pour rétablir',
    discography: 'Discographie',
    failed: 'Impossible de charger ceci depuis Deezer',
    noArtist: 'Aucun artiste ouvert',
    noAlbums: 'Aucune sortie ici',
    pickAlbum: 'Choisissez un album',
    pickAlbumHint:
      "Ses titres s'affichent ici, prêts à être écoutés et téléchargés.",
    about: 'À propos',
    showMore: 'Afficher plus',
    showLess: 'Afficher moins',
    popular: 'Populaires',
    related: 'Les fans aiment aussi',
    downloadAlbum: "Télécharger l'album",
    typeCompilation: 'Compilation',
    released: 'Sortie',
    label: 'Label',
    genres: 'Genres',
    credits: 'Crédits',
  },
  link: {
    resolving: 'Lecture du lien…',
    failed: 'Impossible d’ouvrir ce lien',
    untitled: 'Sans titre',
    empty: 'Rien à télécharger ici',
    kind: {
      track: 'Titre',
      album: 'Album',
      playlist: 'Playlist',
      artist: 'Artiste',
    },
    releases: { one: '{count} sortie', other: '{count} sorties' },
    downloadAll: { one: 'Télécharger', other: 'Tout télécharger ({count})' },
    downloadNew: {
      one: 'Télécharger {count} nouveau',
      other: 'Télécharger {count} nouveaux',
    },
    redownloadAll: 'Tout retélécharger',
    downloadAsAlbum: 'Télécharger comme un album',
    downloadAsAlbumHint:
      'Enregistre tous les titres comme un seul album au nom de la playlist, attribué à Various Artists, dans un seul dossier.',
    downloadSelected: 'Télécharger la sélection',
    allInLibrary: 'Tout est dans votre bibliothèque',
    allHandled: 'Déjà dans votre bibliothèque ou dans la file',
    addPlaylist: 'Ajouter à mes playlists',
    noAvailableTracks:
      'Aucun titre téléchargé n’est encore disponible à ajouter.',
    saveAvailableHint:
      '{count} titres disponibles sur {total}. Les fichiers audio sont réutilisés ; les titres manquants ne seront pas téléchargés.',
    watchPlaylist: 'Surveiller les nouveaux titres',
    watchArtist: 'Surveiller les nouvelles sorties',
    openSpotify: 'Ouvrir dans Spotify',
    openYoutube: 'Ouvrir dans YouTube Music',
    openDeezer: 'Ouvrir sur Deezer',
    openSoundcloud: 'Ouvrir sur SoundCloud',
    filterAll: 'Tout',
    filterNew: 'Nouveaux',
    filterLibrary: 'Dans la bibliothèque',
    filterQueue: 'Dans la file',
    topSongs: 'Top Songs',
    topSongsOf: 'Top Songs of {artist}',
    topSongsEmpty: 'Aucun titre populaire trouvé pour cet artiste',
    createPlaylist: 'Créer la playlist',
    createPlaylistHint:
      'Enregistre les titres en playlist dans cet ordre, avec la photo de l’artiste comme pochette lorsque les pochettes de playlist sont activées.',
    selectAll: 'Tout sélectionner',
    playCountSpotify: 'Écoutes sur Spotify',
    playCountYoutubeMusic: 'Écoutes sur YouTube Music (approximatif)',
  },
  stillMissing: {
    hint: "Chaque morceau qui a échoué et n'a pas été téléchargé depuis, venant de vos suivis et de la file. La liste est enregistrée : elle reste après un rechargement ou un redémarrage. Un morceau quitte la liste dès qu'une source le télécharge. Après une mise à jour (correctif yt-dlp, nouvelle source), réessayez.",
    tryAll: 'Tout réessayer ({count})',
    tryOne: 'Réessayer',
    retrying: 'Nouvel essai',
    fromQueue: 'Depuis la file',
    attempts: {
      one: 'Échec {count} fois',
      other: 'Échec {count} fois',
    },
    since: 'premier {when}',
    last: 'dernier {when}',
    emptyTitle: 'Rien ne manque',
    emptyBody: 'Chaque morceau en échec a été téléchargé depuis.',
    started: {
      one: '{count} nouvel essai lancé',
      other: '{count} nouveaux essais lancés',
    },
    checkFailed: {
      one: 'Impossible de vérifier {count} suivi',
      other: 'Impossible de vérifier {count} suivis',
    },
  },
  slskdMisses: {
    title: "Pourquoi slskd n'a pas servi",
    hint: "Les chansons qu'une autre source a téléchargées, ou introuvables, quand slskd n'avait rien. Cliquez sur une raison pour des exemples et ce qu'il faut changer.",
    reset: 'Réinitialiser',
    resetTitle: 'Recommencer le décompte ?',
    resetBody:
      'Oublie toutes les raisons enregistrées jusqu’ici, pour que les prochains téléchargements montrent si un changement de réglage a aidé. Chansons et fichiers ne sont pas touchés.',
    empty:
      'Rien pour l’instant : depuis la dernière réinitialisation, slskd a fourni chaque téléchargement demandé.',
    since: '{count} chansons depuis {when}',
    usedInstead: 'Utilisé à la place :',
    nothingFound: 'rien trouvé',
    reason: {
      not_configured: 'slskd non configuré',
      unreachable: 'slskd injoignable',
      search_failed: 'La recherche n’a pas démarré',
      search_timeout: 'Recherche trop longue',
      no_results: 'Personne ne la partageait',
      no_match: 'Aucun fichier ne correspondait',
      low_confidence: 'Correspondance sous le score minimal',
      quality_filtered: 'Bloqué par les règles de qualité',
      timeout: 'Téléchargement trop long',
      transfer_failed: 'Transferts échoués',
      tag_mismatch: 'Mauvaise chanson dans le fichier',
      unknown: 'Inconnu',
      offline: 'slskd était hors du réseau Soulseek',
    },
    fix: {
      not_configured:
        'Renseignez l’URL du serveur et la clé API dans Réglages → Sources audio.',
      unreachable:
        'slskd était indisponible à ce moment. Vérifiez qu’il tourne et que l’URL est correcte.',
      search_failed:
        'slskd a refusé la recherche, souvent pendant qu’il se connecte encore au réseau Soulseek.',
      search_timeout:
        'Les recherches ont dépassé le délai. Augmentez le délai total dans Réglages → Sources audio.',
      no_results:
        'Personne n’avait la chanson avec une place d’envoi libre. Les chansons rares manquent souvent sur Soulseek ; un nouvel essai plus tard peut les trouver.',
      no_match:
        'Des fichiers sont revenus, mais aucun ne correspondait assez au titre, à l’artiste et à la durée.',
      low_confidence:
        'Un fichier proche est apparu, mais sous le seuil qui protège des mauvaises chansons (remix, versions live).',
      quality_filtered:
        'Des fichiers correspondants ont été trouvés, mais aucun n’a passé les règles de format et de débit. Autoriser plus de formats, un débit minimal plus bas ou les fichiers sans débit indiqué les laisse passer.',
      timeout:
        'Un fichier a été choisi mais n’est pas arrivé à temps. Augmentez le délai total ou d’attente.',
      transfer_failed:
        'Chaque fichier choisi a été refusé ou n’est jamais arrivé complet (pairs hors ligne, longues files). Plus de tentatives de candidats essaient plus de fichiers.',
      tag_mismatch:
        'Les tags du fichier téléchargé désignaient une autre chanson : il a été mis de côté et gardé dans le dossier de slskd.',
      unknown: 'Enregistré sans raison.',
      offline:
        'slskd tournait mais n’était pas connecté au réseau Soulseek (le serveur Soulseek était en panne, ou slskd a été déconnecté). slskd se reconnecte tout seul ; les téléchargements se mettent en pause après une série de ces cas (Réglages → Sources audio).',
    },
  },
  queue: {
    globalPause: 'Pause téléchargements et surveillances',
    globalResume: 'Reprendre téléchargements et surveillances',
    globalTitle: 'Activité du serveur',
    globalHint:
      'Les nouveaux téléchargements et contrôles attendent. Le travail actif se termine ; la file est conservée.',
    globalPaused: 'Téléchargements et surveillances en pause.',
    globalDraining: 'Fin du travail actif…',
    globalRetry: 'Vérifier l’état',
    globalFailed: 'Impossible de confirmer le changement.',
    globalAdmin: 'Une session web administrateur est nécessaire.',
    globalExpired: 'Session expirée. Reconnectez-vous.',
    title: 'File',
    tabActive: 'En cours',
    tabQueued: 'En attente',
    tabDone: 'Terminés',
    tabFailed: 'Échecs',
    tabMissing: 'Toujours manquants',
    tabAll: 'Tous',
    countActive: {
      one: '{count} en téléchargement',
      other: '{count} en téléchargement',
    },
    countQueued: { one: '{count} en attente', other: '{count} en attente' },
    countFailed: { one: '{count} échec', other: '{count} échecs' },
    retryFailed: 'Relancer les échecs ({count})',
    clearDone: 'Retirer les terminés ({count})',
    clearAll: 'Vider la file',
    pause: 'Mettre en pause',
    resume: 'Reprendre les téléchargements',
    pauseFailed: 'Impossible de modifier la file. Réessayez.',
    pausingTitle: 'Mise en pause…',
    pausingBody: {
      one: 'En attente de la fin de {count} téléchargement. Aucun nouveau téléchargement ne démarrera.',
      other:
        'En attente de la fin de {count} téléchargements. Aucun nouveau téléchargement ne démarrera.',
    },
    pausedTitle: 'Téléchargements en pause',
    pausedBody: 'Aucun nouveau téléchargement ne démarrera avant la reprise.',
    pausedKept:
      'Les morceaux en attente restent dans la file, même si Downtify redémarre ou est mis à jour.',
    emptyTitle: 'La file est vide',
    emptyBody:
      'Cherchez de la musique ou collez un lien — les téléchargements apparaissent ici.',
    emptyAction: 'Trouver de la musique',
    emptyTab: {
      active: 'Aucun téléchargement en cours',
      queued: 'Rien en attente',
      done: 'Rien de terminé pour l’instant',
      failed: 'Aucun échec',
      all: 'La file est vide',
    },
    waitingHint: {
      one: '{count} titre attend une place libre.',
      other: '{count} titres attendent une place libre.',
    },
    showMore: 'Afficher {count} de plus',
    statusQueued: 'En attente',
    statusPaused: 'En pause',
    statusDone: 'Téléchargé',
    retry: 'Réessayer',
    remove: 'Retirer de la file',
    failedGeneric: 'Le téléchargement a échoué.',
    overridePlaceholder:
      'Collez un lien YouTube ou SoundCloud à utiliser comme audio',
    useLink: 'Utiliser ce lien',
    invalidAudioLink:
      'Ceci ne ressemble pas à un lien de vidéo YouTube ou de titre SoundCloud.',
    playlistDownloads: 'Téléchargements de playlists',
    sources: 'Téléchargé depuis',
    fromWatch: 'De {name}',
    fromWatchTitle: 'Le Monitor le télécharge pour {name}. Ouvre le suivi.',
    watches: 'Téléchargements des suivis',
    watchesHint:
      'Les suivis du Monitor d’où viennent les chansons de cette file. Ouvrez-en un pour le mettre en pause ou l’arrêter.',
    watchWaiting: 'encore {count}',
    openWatchOriginal: 'Ouvrir l’original',
    noSourcesYet: 'Les téléchargements terminés indiquent leur source ici.',
    importTitle: 'Importer une bibliothèque',
    importHint:
      'Un export CSV de Soundiiz, TuneMyMusic, Exportify ou similaire.',
    importButton: 'Choisir un fichier CSV',
    importFailed: 'Impossible d’importer ce CSV.',
    bySourceSwitch: 'Afficher chaque source',
    bySourceSwitchHint:
      'Ce que chaque source audio a répondu pour ces morceaux, dans l’ordre où elles ont été essayées.',
    bySourceTitle: 'Échecs, par source',
    bySourceHint:
      'Chaque morceau compte une fois pour chaque source essayée. Une source qui échoue pour presque tous les morceaux désigne la source, pas les morceaux.',
    bySourceSongs: { one: '{count} morceau', other: '{count} morceaux' },
    sourcesTried: 'Sources essayées',
    sourceNothing: 'Rien trouvé',
    sourceNothingBecause: 'Rien d’utilisable trouvé',
    sourceSkipped: 'Fichier trouvé dans un format à éviter',
    sourceFailed: 'Échec du téléchargement',
    sourceRejected: 'Téléchargé, mais ne correspondait pas à la sortie',
    sourceNotRecorded: 'Non enregistré',
    sourceNotRecordedHint:
      'Échec avant que cette version garde les détails par source, ou avant qu’une source soit essayée.',
  },
  library: {
    title: 'Bibliothèque',
    tracks: 'Titres',
    albums: 'Albums',
    artists: 'Artistes',
    playlists: 'Playlists',
    allTracks: 'Tous les titres',
    filterPlaceholder: 'Filtrer',
    allFormats: 'Tous les formats',
    sortBy: 'Trier par',
    sortRecent: 'Ajouts récents',
    sortName: 'Nom',
    sortArtist: 'Artiste',
    sortYear: 'Année',
    sortTrackCount: 'Nombre de titres',
    trackSort: {
      order: 'Ordre de la playlist',
      addedNew: 'Ajoutés récemment',
      addedOld: 'Ajoutés il y a longtemps',
      titleAsc: 'Titre (A–Z)',
      titleDesc: 'Titre (Z–A)',
      artistAsc: 'Artiste (A–Z)',
      artistDesc: 'Artiste (Z–A)',
      albumAsc: 'Album (A–Z)',
      albumDesc: 'Album (Z–A)',
      releaseNewest: 'Sorties les plus récentes d’abord',
      releaseOldest: 'Sorties les plus anciennes d’abord',
      longest: 'Les plus longs d’abord',
      shortest: 'Les plus courts d’abord',
    },
    viewGrid: 'Grille',
    viewList: 'Liste',
    emptyTitle: 'Votre bibliothèque est vide',
    emptyBody:
      'La musique téléchargée apparaît ici, regroupée en albums, artistes et playlists.',
    emptyAction: 'Trouver de la musique',
    noMatches: 'Aucune correspondance',
    noMatchesHint: 'Essayez un autre filtre.',
    clearFilters: 'Effacer les filtres',
    loadFailed: 'Impossible de charger la bibliothèque',
    loadFailedHint: 'Vérifiez que Downtify fonctionne, puis réessayez.',
    maybeDeleted: 'Il a peut-être été supprimé ou renommé.',
    backToLibrary: 'Retour à la bibliothèque',
    selectAll: 'Tout sélectionner',
    selectAllCount: 'Sélectionner les {count}',
    selectTrack: 'Sélectionner {title}',
    select: 'Sélectionner',
    deselect: 'Désélectionner',
    selectedCount: {
      one: '{count} sélectionné',
      other: '{count} sélectionnés',
    },
    clearSelection: 'Effacer la sélection',
    downloadZip: 'Télécharger en ZIP',
    saveToDevice: 'Enregistrer sur cet appareil',
    upgrade: 'Améliorer la bibliothèque',
    storage: 'Stockage et utilisation',
  },
  likes: {
    like: 'Ajouter aux Titres likés',
    unlike: 'Retirer des Titres likés',
    playlist: 'Titres likés',
    created: 'Ajouté aux Titres likés : votre playlist est prête.',
    open: 'Ouvrir',
    removeAllTitle: 'Retirer tous les likes ?',
    removeAllBody:
      'Vos titres restent dans la bibliothèque. Seuls les cœurs et cette playlist sont retirés.',
    removeAll: 'Retirer tous les likes',
    cleared: 'Tous les likes ont été retirés',
    failed: 'Impossible de mettre à jour le like',
  },
  upgrade: {
    chooseRecording: 'Choisir une piste Deezer',
    chooseRecordingHint:
      'Vérifiez la version exacte si l’ancien album ne correspond pas. L’artiste et le titre complet doivent toujours correspondre.',
    recordingLink: 'Lien de la piste Deezer',
    previewRecording: 'Prévisualiser',
    recordingReviewHint:
      'Vérifiez l’album et la durée. Ce choix prépare une analyse d’un seul morceau ; le remplacement démarre après confirmation de cette analyse.',
    analyzeRecording: 'Analyser ce choix',
    recordingPreviewFailed: 'Impossible de prévisualiser cette piste Deezer.',
    replacementRescan:
      'Options modifiées : relancez l’analyse avant de démarrer.',
    deemixTitle: 'Remplacer les anciennes musiques avec Deemix',
    replaceAudio: 'Utiliser les versions Deemix vérifiées',
    replaceAudioHint:
      'Exiger le même artiste, titre et album. Conserver la musique dans le dossier Deemix. Une correspondance ambiguë garde l’original. Cette analyse remplace l’audio au lieu de réécrire ses étiquettes.',
    deleteOriginals: 'Nettoyer les anciennes copies Downtify après import',
    deleteOriginalsHint:
      'Supprimer uniquement chaque original vérifié après mise à jour des playlists, favoris et références de lecture. Les fichiers externes et paroles ne sont jamais supprimés.',
    replacementProgress:
      'En attente de publication ou nettoyage : {pending}. Anciennes copies supprimées : {removed}. Originaux conservés : {kept}.',
    audio: 'Versions Deemix',
    audioHint:
      'Vérifier la durée du catalogue et le décodage avant de mettre à jour les playlists et retirer l’ancienne copie.',
    title: 'Améliorer la bibliothèque',
    subtitle:
      'Améliorez la musique déjà téléchargée, au lieu de la télécharger à nouveau.',
    intro:
      'Downtify examine chaque morceau de votre bibliothèque et répare ceux qu’une version plus ancienne a laissés de côté : pochettes trop petites, paroles manquantes, étiquettes incomplètes.',
    audioNote:
      'Les fichiers audio ne sont jamais remplacés : seules les pochettes, les paroles et les étiquettes sont mises à jour. Un morceau téléchargé depuis la mauvaise source reste tel quel — supprimez-le et téléchargez-le à nouveau.',
    safeNote:
      'Chaque morceau est réécrit dans une copie qui doit passer la vérification avant de remplacer l’original : rien n’est perdu en cas d’échec.',
    scan: 'Analyser la bibliothèque',
    rescan: 'Analyser à nouveau',
    scanning: 'Analyse de votre bibliothèque',
    scanProgress: '{done} morceaux vérifiés sur {total}',
    scanResult: 'Résultat de l’analyse',
    libraryCount: { one: '{count} morceau', other: '{count} morceaux' },
    librarySize: 'Taille de la bibliothèque',
    nothingTitle: 'Rien à améliorer',
    nothingBody:
      'Tous les morceaux ont déjà une pochette à la taille voulue, des paroles et des étiquettes complètes.',
    nothingCheckedBody: {
      one: '{count} morceau a été vérifié récemment et ignoré. Analysez à nouveau sans cette mémoire pour tout parcourir.',
      other:
        '{count} morceaux ont été vérifiés récemment et ignorés. Analysez à nouveau sans cette mémoire pour tout parcourir.',
    },
    notScannedTitle: 'Analysez d’abord votre bibliothèque',
    notScannedBody:
      'Une analyse ne change rien — vous choisissez ensuite quoi réparer.',
    pick: 'Que faut-il réparer ?',
    artwork: 'Améliorer les pochettes',
    artworkHint:
      'Remplace les pochettes plus petites que votre taille cible par la plus grande dont disposent Spotify, Apple Music ou YouTube Music.',
    lyrics: 'Ajouter les paroles manquantes',
    lyricsHint:
      'Cherche des paroles pour les morceaux qui n’en ont aucune, via votre liste de fournisseurs, et intègre ce qui est trouvé.',
    metadata: 'Actualiser les étiquettes',
    metadataHint:
      'Complète l’album, l’artiste de l’album, la date de sortie et le numéro de piste depuis Spotify. Uniquement pour les morceaux dont Downtify connaît encore la piste Spotify.',
    tracksAffected: { one: '{count} morceau', other: '{count} morceaux' },
    options: 'Options',
    artworkMin: 'Améliorer les pochettes en dessous de',
    artworkMinHint:
      'Une pochette de cette taille ou plus est laissée telle quelle. Spotify publie jusqu’à 640px ; Apple Music propose souvent 1200px et plus.',
    artworkSource: 'Source des pochettes',
    highest: 'La plus haute résolution disponible',
    preferSpotify: 'Préférer Spotify',
    preferItunes: 'Préférer Apple Music',
    preferYoutube: 'Préférer YouTube Music',
    recheck: 'Ne pas revérifier un morceau pendant',
    recheckHint:
      'Un morceau vérifié récemment est ignoré à l’analyse suivante. Un Downtify plus récent revérifie toujours tout.',
    recheckDays: { one: '{count} jour', other: '{count} jours' },
    recheckNever: 'Toujours vérifier tous les morceaux',
    start: 'Démarrer',
    startCount: {
      one: 'Améliorer {count} morceau',
      other: 'Améliorer {count} morceaux',
    },
    pickSomething: 'Choisissez au moins une chose à réparer.',
    pause: 'Mettre en pause',
    resume: 'Reprendre',
    cancel: 'Arrêter',
    working: 'Amélioration de votre bibliothèque',
    ofTracks: '{done} morceaux sur {total}',
    ofBytes: '{done} sur {total}',
    longJob:
      'Une grande bibliothèque prend du temps. Vous pouvez quitter cette page, et un redémarrage reprend la file.',
    lyricsQuickTitle: 'Paroles manquantes',
    lyricsQuickHint:
      'Analyse la bibliothèque à la recherche de titres sans paroles et les cherche aussitôt, sans étape de choix. Les autres améliorations attendent un autre passage.',
    lyricsQuickButton: 'Analyser et trouver les paroles',
    isrc: 'Ajouter les ISRC',
    isrcHint:
      'Ajoute l’ISRC de l’enregistrement aux fichiers qui n’en ont pas, seulement quand Deezer le confirme sans aucun doute.',
    isrcQuickTitle: 'ISRC pour les anciens morceaux',
    isrcQuickHint:
      'Les morceaux téléchargés avant que Downtify n’écrive les ISRC n’en ont pas. L’ISRC est le code propre à l’enregistrement : il permet à Downtify de repérer les doublons et à la corbeille musicale de reconnaître un fichier. Seuls les codes que Deezer confirme sans aucun doute sont ajoutés (même artiste et titre, durée à 3 secondes près) ; tous les autres fichiers restent exactement tels quels. Recherchez-les d’abord pour voir la liste.',
    isrcLookupButton: 'Rechercher les ISRC (n’écrit rien)',
    isrcAddButton: 'Ajouter les ISRC',
    acoustid: 'Ajouter les ISRC par le son',
    acoustidHint:
      'Identifie les fichiers sans ISRC par leur son (AcoustID) et n’ajoute l’ISRC que si la correspondance est certaine.',
    acoustidQuickTitle: 'Identifier les titres par le son',
    acoustidQuickHint:
      'Pour les fichiers que Deezer ne sait pas placer : chacun reçoit une empreinte recherchée sur AcoustID. Un ISRC n’est ajouté que si AcoustID est sûr que le fichier est bien le titre de ses tags et que MusicBrainz lui connaît un seul ISRC. Les fichiers reconnus comme un autre titre, ou pas reconnus, restent tels quels, et aucun identifiant MusicBrainz n’est écrit. Recherchez-les d’abord pour voir la liste.',
    acoustidLookupButton: 'Rechercher par le son (n’écrit rien)',
    acoustidAddButton: 'Ajouter les ISRC par le son',
    acoustidOff: 'AcoustID est désactivé.',
    acoustidNoKey: 'Enregistrez d’abord votre clé d’API AcoustID.',
    acoustidNoTool:
      'Le serveur ne peut pas créer d’empreintes : installez fpcalc (Chromaprint).',
    acoustidOpenSettings: 'Ouvrir les réglages',
    replaygain: 'Ajouter les balises ReplayGain',
    replaygainHint:
      'Mesure le volume sonore des fichiers sans gain de piste et l’écrit en balises ReplayGain, pour Navidrome et d’autres lecteurs.',
    replaygainQuickTitle: 'ReplayGain pour les anciens morceaux',
    replaygainQuickHint:
      'Navidrome et beaucoup d’autres lecteurs égalisent le volume des morceaux grâce aux balises ReplayGain du fichier. Chaque morceau qui n’en a pas est mesuré avec FFmpeg, puis son gain de piste et son pic sont écrits (R128_TRACK_GAIN pour les fichiers Opus). Seules ces balises changent, via la même copie vérifiée que pour toute amélioration. La mesure lit chaque fichier en entier : une grande bibliothèque prend du temps ; un morceau déjà mesuré par le lecteur intégré n’est pas mesuré à nouveau.',
    replaygainAddButton: 'Ajouter les balises ReplayGain',
    lyricsPlainOnly:
      'Paroles non synchronisées seulement : {count} — remplacées par des synchronisées si trouvées',
    lyricsOutcome:
      'Paroles ajoutées : {added} · Introuvables : {notFound} · Échecs : {failed}',
    completed: 'Améliorés',
    skipped: 'Rien à faire',
    failed: 'Échecs',
    queued: 'En attente',
    running: 'En cours',
    done: 'Amélioration terminée',
    doneBody:
      '{completed} améliorés, {skipped} déjà corrects, {failed} en échec.',
    cancelled: 'Amélioration arrêtée',
    paused: 'Amélioration en pause',
    tracksTitle: 'Morceaux',
    stageMatching: 'Identification',
    stageArtwork: 'Recherche de la pochette',
    stageLyrics: 'Recherche des paroles',
    stageWriting: 'Écriture du fichier',
    stageFingerprint: 'Empreinte',
    stageMeasuring: 'Mesure du volume sonore',
    loadFailed: 'Impossible de charger l’amélioration de la bibliothèque',
  },
  stats: {
    title: 'Statistiques',
    subtitle: 'Ce que vous écoutez et ce que vous téléchargez.',
    allTime: 'Depuis le début',
    loading: 'Chargement de vos statistiques',
    loadFailed: 'Impossible de charger vos statistiques.',
    startsNowTitle: "Vos statistiques d'écoute commencent maintenant",
    startsNowBody:
      'Downtify ne gardait pas les titres que vous écoutiez auparavant : les écoutes comptent donc à partir de maintenant, et un titre compte une fois sa moitié (ou quatre minutes) écoutée. Vos téléchargements sont comptés depuis le début.',
    tilePlays: 'Écoutes',
    tileTime: "Temps d'écoute",
    tileSongs: 'Titres',
    tileArtists: 'Artistes',
    tileDownloads: 'Téléchargés',
    downloadsTileHint: 'Titres encore dans la bibliothèque',
    tileDisk: 'Espace disque',
    diskTileHint: 'Occupé par vos téléchargements',
    activityTitle: 'Au fil du temps',
    playsRow: 'Écoutes',
    downloadsRow: 'Titres téléchargés',
    perDay: 'Par jour',
    perWeek: 'Par semaine',
    perMonth: 'Par mois',
    topArtists: 'Artistes les plus écoutés',
    topTracks: 'Titres les plus écoutés',
    topAlbums: 'Albums les plus écoutés',
    noPlays: 'Rien écouté sur cette période.',
    genresTitle: 'Genres',
    genresHint: 'Vos écoutes selon le genre de chaque titre.',
    noGenres: "Aucun des titres écoutés n'a de genre dans ses tags.",
    otherGenres: { one: '{count} autre genre', other: '{count} autres genres' },
    noGenre: {
      one: '{count} écoute sans genre',
      other: '{count} écoutes sans genre',
    },
    downloadsTitle: 'Vos téléchargements',
    downloadsHint:
      'Les titres téléchargés sur cette période et encore dans la bibliothèque, par artiste.',
    noDownloads: 'Rien téléchargé sur cette période.',
    plays: { one: '{count} écoute', other: '{count} écoutes' },
    songs: { one: '{count} titre', other: '{count} titres' },
    trackedSince:
      'Écoutes comptées depuis le {date}. Vous seul voyez vos statistiques.',
    clear: 'Effacer les statistiques',
    clearTitle: 'Effacer vos statistiques ?',
    clearBody:
      "Les titres que vous avez écoutés sont oubliés et vos statistiques d'écoute repartent de zéro. Vos téléchargements et l'historique d'écoute de Découvrir restent tels quels.",
    cleared: 'Statistiques effacées',
    clearFailed: "Impossible d'effacer vos statistiques.",
  },
  yearRecap: {
    title: 'Votre année en musique',
    cardTitle: 'Votre {year} en musique',
    cardBody:
      'Vos artistes, titres et genres les plus écoutés, et combien vous avez écouté.',
    subtitle: 'Vos écoutes du {from} au {to}.',
    year: 'Année',
    share: 'Partager',
    loading: 'Chargement de votre année en musique',
    loadFailed: 'Impossible de charger votre année en musique.',
    since: 'Depuis le {date}',
    sinceBody:
      'Downtify compte les titres que vous écoutez depuis le {date} : votre année commence là.',
    emptyTitle: 'Aucune écoute en {year}',
    emptyBody:
      'Un titre compte une fois la moitié (ou quatre minutes) écoutée.',
    minutesListened: 'Minutes écoutées',
    listeningTime: '{time} de musique',
    tileAlbums: 'Albums',
    topArtist: 'Artiste le plus écouté',
    topGenre: 'Genre le plus écouté',
    topGenres: 'Genres les plus écoutés',
    monthsTitle: 'Mois par mois',
    biggestMonth: 'Mois le plus actif',
    busiestDay: 'Jour le plus actif',
    firstSong: "Premier titre de l'année",
    streak: 'Plus longue série',
    streakDays: {
      one: "{count} jour d'affilée",
      other: "{count} jours d'affilée",
    },
    newArtists: 'Nouveaux pour vous',
    newArtistsBody: {
      one: 'artiste écouté pour la première fois',
      other: 'artistes écoutés pour la première fois',
    },
    noNewArtists: "Aucun artiste n'était nouveau pour vous cette année.",
    privateNote:
      "Vous seul voyez cette page. L'image à partager est créée dans votre navigateur.",
    shareTitle: 'Partager votre année',
    shareBody:
      "L'image est créée ici, dans votre navigateur : rien n'est envoyé nulle part, sauf si vous la partagez.",
    formatStory: 'Story',
    formatSquare: 'Carré',
    saveImage: "Enregistrer l'image",
    making: 'Création de votre image',
    makeFailed: "Impossible de créer l'image.",
    shareFailed: "Impossible de partager l'image.",
    cardHeading: 'Mon {year} en musique',
    cardMinutes: 'minutes écoutées',
    imageAlt: 'Votre {year} en musique, en image',
  },
  usage: {
    title: 'Stockage et utilisation',
    subtitle: "La taille de la bibliothèque, sa croissance et d'où elle vient.",
    adminOnly: 'Réservé aux administrateurs',
    adminOnlyHint:
      'Demandez les chiffres de stockage à un administrateur de ce serveur.',
    loadFailed: 'Impossible de charger les chiffres de stockage.',
    tileLibrary: 'Bibliothèque',
    tileAdded: {
      one: 'Ajouté le dernier jour',
      other: 'Ajouté en {count} jours',
    },
    tileGrowth: 'Variation',
    tileFree: 'Espace libre',
    tileDownloads: 'Téléchargés',
    tileCleanup: 'Pourrait être libéré',
    songs: {
      one: '{count} titre',
      other: '{count} titres',
    },
    files: {
      one: '{count} fichier',
      other: '{count} fichiers',
    },
    perWeekRate: '{size} par semaine',
    ofTotal: 'sur {total}',
    daysLeft: {
      one: 'sur {total} · plein dans environ {count} jour à ce rythme',
      other: 'sur {total} · plein dans environ {count} jours à ce rythme',
    },
    downloadsShort: '{skipped} ignorés · {failed} en échec',
    growthTitle: 'Taille de la bibliothèque',
    growthHint:
      'La bibliothèque à la fin de chaque jour, sans les copies de travail de slskd.',
    estimated: 'Estimé à partir des dates des fichiers',
    estimatedNote:
      'Avant le {date}, la taille est estimée à partir des dates des titres encore dans la bibliothèque : les titres supprimés depuis n’y figurent pas.',
    allEstimatedNote:
      'Downtify note désormais la taille de la bibliothèque toutes les heures. Les jours précédents sont estimés à partir des dates des titres encore dans la bibliothèque.',
    addedPerDay: 'Ajouté par jour',
    addedPerWeek: 'Ajouté par semaine',
    sourcesTitle: 'Par source',
    sourcesHint: {
      one: "D'où vient l'audio, et ce que chaque source a ajouté le dernier jour.",
      other:
        "D'où vient l'audio, et ce que chaque source a ajouté ces {count} derniers jours.",
    },
    addedInPeriod: {
      one: '+{size} · {count} titre sur la période',
      other: '+{size} · {count} titres sur la période',
    },
    emptyLibrary: 'La bibliothèque est vide.',
    whereTitle: 'Où elle est stockée',
    byLocation: 'Dossier',
    byFormat: 'Format',
    location: {
      downloads: 'Dossier de téléchargements',
      slskd: 'Dossier slskd',
      folders: 'Dossiers de musique supplémentaires',
    },
    unknown: 'Inconnu',
    downloadsTitle: 'Téléchargements',
    downloadsHint: {
      one: 'Comment se sont terminés les téléchargements de la file et du Moniteur de playlists le dernier jour. Chaque tentative compte.',
      other:
        'Comment se sont terminés les téléchargements de la file et du Moniteur de playlists ces {count} derniers jours. Chaque tentative compte.',
    },
    outcome: {
      completed: 'Terminés',
      skipped: 'Ignorés',
      failed: 'En échec',
    },
    perDay: 'Par jour',
    perWeek: 'Par semaine',
    downloadedBySource: 'Téléchargé par source · {size}',
    noDownloads: "Rien n'a été téléchargé sur cette période.",
    logEmptyNote:
      "Aucun téléchargement n'a encore été compté : Downtify les compte à partir de cette version.",
    logSinceNote: 'Les téléchargements sont comptés depuis le {date}.',
    cleanupTitle: 'Pourrait être nettoyé',
    cleanupHint:
      "L'espace que Downtify sait redondant ou laissé de côté. Rien n'est supprimé d'ici.",
    duplicatesTitle: 'Titres en double',
    duplicatesHint:
      "{exact} stockés deux fois dans le même fichier, {likely} probablement le même titre venu d'une autre source. La taille est ce que garder seulement la plus grande copie libérerait.",
    duplicateKind: {
      exact: 'Même fichier',
      likely: 'Probablement le même titre',
    },
    workingTitle: 'Copies de travail slskd',
    workingHint:
      'Transferts Soulseek restés dans le dossier slskd après que Downtify les a copiés dans la bibliothèque.',
    workingInPlace:
      'Les fichiers slskd sont laissés sur place : le dossier slskd fait donc partie de la bibliothèque.',
    leftoversTitle: 'Fichiers temporaires restants',
    leftoversHint:
      "Téléchargements et conversions inachevés de plus d'une heure.",
    orphansTitle: 'Fichiers annexes orphelins',
    orphansHint:
      "Fichiers de paroles et pochettes d'album dont les titres ont disparu.",
    foldersTitle: 'Dossiers',
    foldersHint:
      'Tout ce que contiennent les dossiers où Downtify écrit, par type.',
    rescan: 'Analyser à nouveau',
    scanFailed: "Impossible d'analyser les dossiers.",
    scanning: 'Analyse des dossiers…',
    scannedAt: 'Analysé {when} en {seconds} s',
    folder: {
      downloads: 'Dossier de téléchargements',
      slskd: 'Dossier slskd',
      lyrics: 'Dossier des paroles',
    },
    kind: {
      audio: 'Titres',
      podcasts: 'Podcasts',
      lyrics: 'Paroles',
      images: 'Images',
      playlists: 'Playlists',
      metadata: "Photos et profils d'artistes",
      temporary: 'Fichiers temporaires',
      other: 'Autres',
    },
    forecast: {
      title: 'Quand le disque sera plein',
      hint: 'Calculé sur la croissance des {weeks} dernières semaines, quelle que soit la période choisie ci-dessus.',
      fullIn: 'Plein dans environ {span}',
      beyond: 'Pas plein avant plus de dix ans',
      notGrowing: 'Le disque ne se remplit pas',
      notGrowingHint:
        'La bibliothèque n’a pas grandi à son rythme habituel ces derniers temps, donc il n’y a pas de date à donner.',
      backlogTooBig: 'Ce qui reste à télécharger ne tiendra pas',
      backlogTooBigHint:
        'Il reste environ {size} à télécharger, et le disque a {free} de libre.',
      around: 'Vers le {date}, avec {free} de libre aujourd’hui.',
      range:
        'Entre le {soonest} si le rythme des deux dernières semaines se maintient et le {latest} au rythme plus lent.',
      tenYears: 'plus de dix ans',
      rough: {
        one: 'Seulement {count} jour d’historique pour l’instant, c’est donc une estimation grossière.',
        other:
          'Seulement {count} jours d’historique pour l’instant, c’est donc une estimation grossière.',
      },
      span: {
        day: { one: '{count} jour', other: '{count} jours' },
        week: { one: '{count} semaine', other: '{count} semaines' },
        month: { one: '{count} mois', other: '{count} mois' },
        year: { one: '{count} an', other: '{count} ans' },
      },
      usualPace: 'Rythme habituel',
      recentPace: { one: 'Dernier jour', other: '{count} derniers jours' },
      stillTitle: 'Reste à télécharger',
      stillHint:
        '{songs} morceaux, environ {size} à {each} par morceau, sont d’abord retirés de l’espace libre.',
      queue: 'En attente dans la file',
      leftOutTitle: 'Exclu du rythme habituel',
      leftOutHint:
        'Des pics ponctuels qui feraient croire que le disque se remplira bien plus tôt que prévu.',
      firstCheck: '{name} : premier téléchargement',
      busyWeek: 'Semaine chargée, {from} – {to}',
      driversTitle: 'Ce qui le fait grossir',
      driversHint:
        'Ce que chaque suivi a ajouté après son premier téléchargement, en moyenne par semaine sur les {weeks} dernières semaines.',
      moreWatches: {
        one: '{count} autre suivi',
        other: '{count} autres suivis',
      },
      otherGrowth:
        'Tout le reste (téléchargements manuels, moins les suppressions)',
    },
  },
  album: {
    kicker: 'Album',
    notFound: 'Album introuvable',
    moreBy: 'Plus de {artist}',
    searchMore: 'Chercher sur YouTube Music',
    delete: 'Supprimer l’album',
    markCompilation: 'Marquer comme Artistes divers',
    unmarkCompilation: 'Ne plus marquer comme Artistes divers',
    markedCompilation: 'Album marqué comme Artistes divers',
    unmarkedCompilation: 'L’album n’est plus marqué Artistes divers',
    compilationPartial: 'Certains titres n’ont pas pu être modifiés',
    compilationFailed: 'Impossible de modifier l’album',
  },
  completeAlbum: {
    menu: 'Compléter l’album',
    title: 'Compléter l’album',
    body: 'Téléchargez les titres qui manquent à cet album. Rien n’est téléchargé avant que vous confirmiez.',
    loading: 'Recherche de l’album…',
    owned: '{owned} sur {total} dans votre bibliothèque',
    edition: 'Édition',
    complete: 'Déjà complet : vous avez tous les titres de cette édition.',
    partial:
      'Certaines éditions n’ont pas pu être lues. Réessayez plus tard pour les voir toutes.',
    inLibrary: 'Dans votre bibliothèque',
    download: {
      one: 'Télécharger {count} titre',
      other: 'Télécharger {count} titres',
    },
    notFound: 'Downtify n’a pas trouvé cet album',
    notFoundBody:
      'Ni Deezer ni YouTube Music ne proposent {album} de {artist}. Vous pouvez quand même chercher ses titres sur YouTube Music.',
    failed: 'Impossible de rechercher cet album',
  },
  artist: {
    guest: 'Invité',
    kicker: 'Artiste',
    notFound: 'Artiste introuvable',
    findMore: 'En trouver plus',
    relatedArtists: 'Les fans aiment aussi',
    topSongsLink: 'Voir plus de titres populaires',
    linksTab: 'Liens',
    linksPlatforms: 'Plateformes de streaming',
    linksSocial: 'Réseaux sociaux',
  },
  artistArt: {
    editPhoto: 'Modifier la photo',
    editArtist: "Modifier l'artiste",
    titlePhoto: 'Photo de {name}',
    titleBanner: 'Bannière de {name}',
    tabBanner: 'Bannière',
    tabProfile: 'Profil',
    inUse: 'Utilisée',
    tabBio: 'Bio',
    tabSocial: 'Réseaux sociaux',
    titleBio: 'Biographie de {name}',
    titleSocial: 'Réseaux sociaux de {name}',
    bioDescription:
      'Rédigez ou modifiez vous-même la biographie de cet artiste',
    socialDescription:
      'Ajoutez des liens vers les réseaux sociaux et le site de cet artiste.',
    bioPlaceholder: 'Aucune biographie pour le moment — rédigez-en une ici',
    save: 'Enregistrer',
    bioSaved: 'Biographie enregistrée',
    bioSaveFailed: "Impossible d'enregistrer la biographie",
    socialSaved: 'Réseaux sociaux enregistrés',
    socialSaveFailed: "Impossible d'enregistrer les réseaux sociaux",
    socialTwitter: 'Twitter / X',
    socialFacebook: 'Facebook',
    socialYoutube: 'YouTube',
    socialInstagram: 'Instagram',
    socialWebsite: 'Site web',
    description:
      "Utilisez les images des principales plateformes de streaming, collez un lien d'image du web ou envoyez-en une depuis votre appareil.",
    searchPlaceholder: "Lien d'image internet ou nom de l'artiste",
    upload: 'Envoyer depuis votre appareil',
    noResults:
      "Aucun résultat pour l'instant — cherchez l'artiste ou collez un lien d'image.",
    saved: 'Image enregistrée',
    saveFailed: "Impossible d'enregistrer cette image",
    searchFailed: 'Impossible de rechercher des images',
    sourceLink: 'Lien',
    removePhoto: 'Retirer la photo',
    removeBanner: 'Retirer la bannière',
    removed: 'Image supprimée',
    removeFailed: 'Impossible de supprimer cette image',
  },
  artistBio: {
    title: 'Biographie',
    fetchAppleMusic: 'Récupérer depuis Apple Music',
    fetchDeezer: 'Récupérer depuis Deezer',
    formed: 'Formé en {year}',
    born: 'Naissance : {date}',
    genre: 'Genre :',
    empty: 'Aucune biographie pour le moment.',
    showMore: 'Afficher plus',
    showLess: 'Afficher moins',
    loaded: 'Biographie chargée — enregistrez pour la conserver',
    fetchFailed: 'Impossible de récupérer une biographie pour cet artiste',
  },
  playlists: {
    kicker: 'Playlist',
    diagnostics: {
      title: 'Diagnostic de la playlist',
      check: 'Vérifier',
      refresh: 'Actualiser',
      unavailable: 'Le diagnostic est indisponible pour cette playlist.',
      items: {
        spotify_tracks: 'Titres Spotify',
        downloaded: 'Téléchargés par Downtify',
        physical_files: 'Fichiers trouvés',
        track_index: 'Correspondances TrackIndex',
        monitor_history: 'Historique du Monitor',
        navidrome_matched: 'Trouvés dans Navidrome',
        navidrome_rows: 'Titres dans la playlist Navidrome',
        missing_files: 'Fichiers manquants',
        orphan_files: 'Fichiers orphelins',
      },
    },
    notFound: 'Playlist introuvable',
    progress: '{have} sur {total} téléchargés',
    missingShort: { one: '{count} manquant', other: '{count} manquants' },
    missingTitle: {
      one: '{count} titre pas encore téléchargé',
      other: '{count} titres pas encore téléchargés',
    },
    missingHint:
      'Ils sont dans la playlist mais pas dans votre bibliothèque — en échec ou ajoutés plus tard.',
    heldHint: {
      one: "{count} d'entre eux est déjà dans votre bibliothèque, sous un autre nom ou dans un autre dossier.",
      other:
        "{count} d'entre eux sont déjà dans votre bibliothèque, sous un autre nom ou dans un autre dossier.",
    },
    addFromLibrary: {
      one: 'Ajouter {count} depuis la bibliothèque',
      other: 'Ajouter {count} depuis la bibliothèque',
    },
    addedFromLibrary: {
      one: '{count} titre ajouté depuis votre bibliothèque',
      other: '{count} titres ajoutés depuis votre bibliothèque',
    },
    addedFromLibraryNone:
      'Aucun ne correspondait assez pour être ajouté : leur durée ou leur version diffère de celle de la playlist.',
    showMissing: 'Afficher les titres',
    downloadMissing: {
      one: 'Télécharger {count} manquant',
      other: 'Télécharger {count} manquants',
    },
    downloading: {
      one: '{count} en téléchargement',
      other: '{count} en téléchargement',
    },
    complete: 'Complète',
    watch: 'Surveiller les nouveaux titres',
    openSource: 'Ouvrir la playlist d’origine',
    delete: 'Supprimer la playlist',
    create: 'Nouvelle playlist',
    createTitle: 'Créer une playlist',
    createHint: 'Donnez-lui un nom. Vous pourrez ensuite y ajouter des titres.',
    name: 'Nom',
    namePlaceholder: 'Ma playlist',
    addSongs: 'Ajouter des titres',
    addSongsTitle: 'Ajouter des titres à « {name} »',
    addSongsHint: 'Titres téléchargés et titres des dossiers extra.',
    addTo: 'Ajouter à la playlist',
    new: 'Nouvelle playlist…',
    removeTrack: 'Retirer de la playlist',
    added: {
      one: 'Ajouté à « {name} »',
      other: '{count} titres ajoutés à « {name} »',
    },
    alreadyIn: 'Déjà dans « {name} »',
    addedSome: {
      one: '{count} titre ajouté à « {name} », {already} déjà dans la playlist',
      other:
        '{count} titres ajoutés à « {name} », {already} déjà dans la playlist',
    },
    removedTrack: 'Retiré de « {name} »',
    reorder: 'Réorganiser',
    reorderHint:
      'Faites glisser les titres ou utilisez les flèches, puis enregistrez le nouvel ordre.',
    reorderSave: 'Enregistrer l’ordre',
    reordered: 'Ordre enregistré',
    reorderStale:
      'Quelqu’un a modifié cette playlist entre-temps. Elle a été rechargée : réorganisez-la à nouveau.',
    moveUp: 'Monter',
    moveDown: 'Descendre',
    moveTop: 'Placer en premier',
    moveBottom: 'Placer en dernier',
    repeatTitle: 'Déjà dans cette playlist',
    repeatBody: {
      one: 'Ce titre est déjà dans « {name} ». L’ajouter à nouveau ?',
      other:
        '{count} de ces titres sont déjà dans « {name} ». Les ajouter à nouveau ?',
    },
    repeatConfirm: 'Ajouter quand même',
    repeatCancel: 'Ne pas ajouter',
    inPlaylist: 'Déjà ajouté',
    hideTrack: 'Masquer de la playlist',
    hiddenTrack: 'Masqué de « {name} »',
    hiddenTitle: {
      one: '{count} titre masqué',
      other: '{count} titres masqués',
    },
    hiddenHint:
      'Les titres que vous avez masqués de cette playlist. Ils restent dehors quand elle se synchronise avec sa source, et restent dans votre bibliothèque.',
    hiddenGone: 'N’est plus dans votre bibliothèque',
    unhide: 'Afficher à nouveau',
    unhidden: 'De retour dans « {name} »',
    unhiddenLater:
      'Il revient dans « {name} » quand la playlist télécharge ce qui lui manque',
    created: 'Créée « {name} »',
    rename: 'Renommer',
    renameTitle: 'Renommer la playlist',
    renameHint: 'Cela change uniquement le nom, pas les titres.',
    renamed: 'Renommée en « {name} »',
    nothingYet: 'Aucun titre téléchargé',
    nothingYetHint:
      'Les titres apparaissent ici à mesure qu’ils sont téléchargés.',
    nothingYetManualHint: 'Ajoutez des titres depuis votre bibliothèque.',
    uploadCover: 'Importer une pochette',
    removeCover: 'Supprimer la pochette',
    coverSaved: 'Pochette de la playlist enregistrée',
    coverRemoved: 'Pochette de la playlist supprimée',
    coverInvalid: 'Choisissez une image JPEG, PNG ou WebP.',
    coverTooLarge: 'L’image doit faire 10 Mio ou moins.',
  },
  track: {
    title: 'Titre',
    artist: 'Artiste',
    album: 'Album',
    trackNumber: 'Piste',
    year: 'Année',
    releaseDate: 'Date de sortie',
    length: 'Durée',
    format: 'Format',
    size: 'Taille',
    added: 'Ajouté',
    file: 'Fichier',
  },
  handoff: {
    continueHere: 'Continuer ici',
    moved: 'Lecture transférée vers {device}',
    failed: 'Impossible de reprendre ce titre ici',
  },
  player: {
    unlockLayout: 'Déverrouiller la disposition du lecteur',
    lockLayout: 'Verrouiller la disposition du lecteur',
    resetLayout: 'Réinitialiser la disposition du lecteur',
    resizeTrackSection: 'Redimensionner la section des informations du titre',
    resizeTransportSection:
      'Redimensionner la section des commandes de lecture',
    nowPlaying: 'Lecture en cours',
    openNowPlaying: 'Ouvrir la lecture en cours',
    moreControls: 'Plus de commandes',
    closePlayer: 'Fermer le lecteur',
    closeNowPlaying: 'Fermer la lecture en cours',
    queue: 'File',
    upNext: 'À suivre',
    hideUpNext: 'Masquer « À suivre »',
    showUpNext: 'Afficher « À suivre »',
    lyrics: 'Paroles',
    karaoke: 'Karaoké',
    karaokeWindow: 'Ouvrir dans une nouvelle fenêtre',
    karaokeWindowBlocked:
      'Le navigateur a bloqué la nouvelle fenêtre. Autorisez les fenêtres pop-up pour Downtify et réessayez.',
    karaokeWaiting:
      'En attente d’un titre depuis la fenêtre principale de Downtify',
    fullscreen: 'Plein écran',
    details: 'Détails',
    playing: 'En lecture',
    play: 'Lire',
    pause: 'Pause',
    previous: 'Précédent',
    next: 'Suivant',
    seek: 'Position',
    shuffle: 'Aléatoire',
    repeatOff: 'Répétition désactivée',
    repeatAll: 'Tout répéter',
    repeatOne: 'Répéter un titre',
    volume: 'Volume',
    mute: 'Couper le son',
    unmute: 'Rétablir le son',
    playingFrom: {
      album: 'Lecture de l’album',
      playlist: 'Lecture de la playlist',
      artist: 'Lecture de l’artiste',
      library: 'Lecture de votre bibliothèque',
      search: 'Lecture depuis la recherche',

      podcast: 'Lecture du podcast',
    },
    goToAlbum: 'Album',
    goToArtist: 'Artiste',
    clearUpcoming: 'Effacer',
    removeFromQueue: 'Retirer de la file',
    queueEnds: 'La file se termine après ce titre.',
    noLyrics: 'Pas de paroles pour ce titre',
    noLyricsHint:
      'Activez « Télécharger les paroles » dans les paramètres pour les enregistrer avec les prochains téléchargements.',
    lyricsNotSynced: 'Ces paroles ne sont pas synchronisées.',
    lyricsTiming: 'Ajuster la synchronisation des paroles',
    lyricsSooner: 'Afficher les paroles plus tôt',
    lyricsLater: 'Afficher les paroles plus tard',
    lyricsOffsetValue: '{value} s',
    lyricsOffsetHint:
      'Décalez les paroles jusqu’à ce qu’elles suivent le chant, puis enregistrez. Les autres lecteurs verront aussi la modification.',
    lyricsOffsetSave: 'Enregistrer',
    lyricsOffsetReset: 'Réinitialiser',
    lyricsOffsetSaved: 'Synchronisation des paroles enregistrée',
    lyricsOffsetFailed:
      'Impossible d’enregistrer la synchronisation des paroles',
    cannotPlay: 'Ce fichier ne peut pas être lu.',
    sleepTimer: 'Minuterie de veille',
    sleepMinutes: { one: 'Dans {count} minute', other: 'Dans {count} minutes' },
    sleepEndOfTrack: 'À la fin de ce titre',
    sleepEndOfTrackShort: 'Fin du titre',
    sleepOff: 'Désactiver la minuterie',
    minutesLeft: '{count} min',
    equalizer: 'Égaliseur',
    equalizerOn: 'Activé',
    equalizerOff: 'Désactivé',
    experimental: 'Expérimental',
    experimentalHint:
      'Cette fonction est encore en test et peut évoluer ou mal fonctionner dans certains navigateurs.',
    preset: 'Préréglage',
    presets: {
      flat: 'Neutre',
      bassBoost: 'Basses renforcées',
      trebleBoost: 'Aigus renforcés',
      vocal: 'Voix',
      rock: 'Rock',
      electronic: 'Électro',
      acoustic: 'Acoustique',
      custom: 'Personnalisé',
    },
    preamp: 'Préampli',
    preampShort: 'Pré',
    bandLabel: '{frequency} Hz',
    resetEqualizer: 'Réinitialiser',
    equalizerHint:
      'Faites glisser une bande vers le haut ou le bas pour modeler le son. Double-cliquez pour la remettre à zéro.',
    headroomHint:
      'Volume réduit de {amount} dB pour que les bandes renforcées ne saturent pas.',
    clipWarning:
      'Avec le préampli au-dessus de 0 dB, les passages forts peuvent saturer.',
    equalizerUnsupported: 'Ce navigateur ne prend pas en charge l’égaliseur.',
    equalizerError:
      'Impossible de démarrer l’égaliseur. La lecture continue sans lui.',
  },
  monitor: {
    select: 'Sélectionner',
    selectDone: 'Terminé',
    selectAllShown: 'Tout sélectionner (affichés)',
    selectWatch: 'Sélectionner {name}',
    selectedCount: {
      one: '{count} sélectionné',
      other: '{count} sélectionnés',
    },
    selectRangeHint: 'Maj+clic pour sélectionner une plage',
    bulkInterval: 'Changer la fréquence en…',
    bulkUpdated: {
      one: '{count} surveillance modifiée',
      other: '{count} surveillances modifiées',
    },
    bulkChecking: {
      one: 'Vérification de {count} surveillance…',
      other: 'Vérification de {count} surveillances…',
    },
    bulkStopped: {
      one: '{count} surveillance arrêtée',
      other: '{count} surveillances arrêtées',
    },
    tableColumns: 'Colonnes',
    resetTableColumns: 'Réinitialiser les colonnes',
    releaseTypes: 'Télécharger',
    releaseTypesAtLeastOne: 'Gardez au moins un type de sortie',
    release: { album: 'Albums', single: 'Singles', ep: 'EP' },
    newOnly: 'Nouvelles sorties uniquement',
    newOnlyHint:
      'Ignore tout ce que l’artiste a déjà sorti ; seul ce qui sort après le début du suivi est téléchargé.',
    newOnlyTurnOn:
      'Une fois enregistré, tout ce qui est déjà sorti est ignoré ; seules les sorties suivantes sont téléchargées.',
    newOnlyTurnOff:
      'Une fois enregistré, les sorties ignorées sont téléchargées à la prochaine vérification.',
    newOnlyBadge: 'Nouveautés',
    title: 'Surveillance de playlists',
    subtitle:
      'Les nouveaux titres de ces playlists et artistes sont téléchargés automatiquement.',
    interval: 'Vérifier toutes les',
    addFailed: 'Impossible de surveiller ce lien. Vérifiez-le et réessayez.',
    checkAll: 'Tout vérifier',
    checkNow: 'Vérifier maintenant',
    checking: 'Vérification de {name}…',
    filterAll: 'Tout',
    filterPlaylists: 'Playlists',
    filterArtists: 'Artistes',
    filterWanted: 'Recherchés',
    wantedSummary: 'Manquant : {songs} dans {releases}',
    wantedSongs: { one: '{count} titre', other: '{count} titres' },
    wantedReleases: { one: '{count} sortie', other: '{count} sorties' },
    wantedUpcoming: '{count} annoncés',
    wantedUnchecked: {
      one: '{count} sortie pas encore vérifiée',
      other: '{count} sorties pas encore vérifiées',
    },
    wantedCheckAll: 'Vérifier tous les artistes',
    wantedDownloadAll: 'Télécharger tout ce qui manque',
    wantedConfirmTitle: {
      one: 'Télécharger {count} titre manquant ?',
      other: 'Télécharger {count} titres manquants ?',
    },
    wantedConfirmUnchecked: {
      one: 'Plus ce qui manque dans {count} sortie pas encore vérifiée. Vérifie d’abord tous les artistes pour obtenir un nombre exact.',
      other:
        'Plus ce qui manque dans {count} sorties pas encore vérifiées. Vérifie d’abord tous les artistes pour obtenir un nombre exact.',
    },
    wantedConfirmBody:
      'Les titres manquants sont téléchargés un artiste à la fois. Tu peux les suivre dans la File.',
    wantedStop: 'Arrêter',
    wantedChecking: 'Vérification {done} sur {total} : {name}',
    wantedDownloading: 'Téléchargement {done} sur {total} : {name}',
    wantedFinished: {
      one: 'Terminé : {count} artiste',
      other: 'Terminé : {count} artistes',
    },
    wantedFailed: { one: '{count} échoué', other: '{count} échoués' },
    wantedSkipped: { one: '{count} ignoré', other: '{count} ignorés' },
    wantedStopped: 'Arrêté',
    wantedStoppingDownload: 'Arrêt après {name}…',
    wantedStoppingCheck: 'Arrêt…',
    wantedBusy:
      'Une vérification ou un téléchargement de tous les artistes est déjà en cours.',
    wantedNotChecked: 'Pas encore vérifiés : {names}',
    wantedMore: { one: 'et {count} autre', other: 'et {count} autres' },
    wantedUncheckedBadge: 'Pas encore vérifiée',
    wantedEmpty:
      'Rien ne manque : tous les artistes que tu suis sont complets.',
    wantedSearch: 'Rechercher des artistes ou des sorties',
    wantedAllTypes: 'Tous les types',
    filterPaused: 'En pause',
    sortAdded: 'Date d’ajout',
    sortName: 'Nom',
    sortChecked: 'Dernière vérification',
    sortInterval: 'Fréquence',
    sortSize: 'Taille',
    ascending: 'Croissant',
    descending: 'Décroissant',
    colSource: 'Source',
    colChecks: 'Vérifications',
    colLastChecked: 'Dernière vérification',
    colSize: 'Taille',
    colActive: 'Actif',
    kindPlaylist: 'Playlist',
    kindArtist: 'Artiste',
    never: 'Pas encore vérifié',
    releases: { one: '{count} sortie', other: '{count} sorties' },
    pause: 'Pause',
    resume: 'Reprendre',
    stop: 'Arrêter la surveillance',
    watched: 'Surveillé',
    personalMixTitle: 'Un mix Spotify fait pour une seule personne',
    personalMixBody:
      "Les Daily Mix, Découvertes de la semaine, Radar des sorties et les autres playlists « conçues pour vous » de Spotify ne montrent vos titres qu'à vous, une fois connecté. Downtify lit Spotify sans compte : il reçoit la version que Spotify montre à quelqu'un qui n'est pas connecté, souvent avec des titres complètement différents. Pour garder votre version, copiez ses titres dans une playlist à vous sur Spotify et utilisez celle-ci.",
    personalMixWatch: 'Surveiller quand même',
    personalMixBadge: 'Mix personnel',
    companionQueued:
      'Le compagnon Spotify lit « {name} » ensuite, puis la vérification suit',
    openSource: 'Ouvrir l’original',
    everyMinutes: { one: 'Chaque minute', other: 'Toutes les {count} minutes' },
    everyHours: { one: 'Chaque heure', other: 'Toutes les {count} heures' },
    everyDays: { one: 'Chaque jour', other: 'Tous les {count} jours' },
    everyWeeks: { one: 'Chaque semaine', other: 'Toutes les {count} semaines' },
    everyMonths: { one: 'Chaque mois', other: 'Tous les {count} mois' },
    urlLabelPlaylist: 'Lien de la playlist',
    urlLabelArtist: 'Lien de l’artiste',
    urlPlaceholderPlaylist:
      'Collez le lien d’une playlist Spotify, Deezer ou YouTube Music',
    urlPlaceholderArtist: 'Collez le lien d’un artiste ou tapez un nom',
    searchArtists: 'Rechercher',
    searchArtistsFor: 'Artistes nommés « {name} »',
    searchArtistsHelp:
      'Vérifiez la photo et ouvrez le profil en cas de doute, puis suivez le bon.',
    userLinkTitle: 'C’est un lien d’utilisateur Spotify, pas d’artiste',
    userLinkBody:
      'open.spotify.com/user/… est le compte d’un auditeur : les playlists que quelqu’un a créées, pas la musique d’un artiste. Downtify ne peut pas le suivre. Les sorties d’un artiste sont sur sa page d’artiste, open.spotify.com/artist/…, que possède tout artiste ayant de la musique sur Spotify.',
    userLinkYours: 'Votre lien',
    userLinkArtist: 'Lien d’artiste',
    userLinkHint:
      'Cherchez plutôt le nom de l’artiste et choisissez-le grâce à sa photo.',
    userLinkBack: 'Non, revenir',
    userLinkSearch: 'Trouver l’artiste',
    watchPlaylist: 'Surveiller la playlist',
    watchArtist: 'Surveiller l’artiste',
    explainerPlaylists:
      'Ajouter une playlist télécharge tout son contenu maintenant, puis la vérifie selon l’intervalle et télécharge les ajouts.',
    explainerArtists:
      'Ajouter un artiste télécharge toute sa discographie maintenant, puis le vérifie selon l’intervalle et télécharge chaque nouvelle sortie.',
    explainerArtistsNewOnly:
      'Ajouter un artiste ne télécharge rien pour l’instant ; il est vérifié selon l’intervalle et chaque nouvelle sortie des types choisis est téléchargée.',
    emptyPlaylistsTitle: 'Aucune playlist surveillée',
    emptyPlaylistsBody:
      'Collez ci-dessus le lien d’une playlist pour la garder synchronisée.',
    emptyArtistsTitle: 'Aucun artiste surveillé',
    emptyArtistsBody:
      'Collez ci-dessus le lien d’un artiste pour recevoir ses nouvelles sorties automatiquement.',
    searchPlaceholder: 'Filtrer par nom ou lien',
    colPlaylist: 'Playlist',
    colArtist: 'Artiste',
    sortReleases: 'Nombre de sorties',
    isArtistLink: 'C’est un lien d’artiste.',
    isPlaylistLink: 'C’est un lien de playlist.',
    addUnderArtists: 'L’ajouter dans Artistes',
    addUnderPlaylists: 'L’ajouter dans Playlists',
    checkingAllPlaylists: 'Vérification de toutes les playlists actives…',
    checkingAllArtists: 'Vérification de tous les artistes actifs…',
    edit: 'Modifier',
    editTitle: 'Modifier la surveillance',
    link: 'Lien',
    copyLink: 'Copier le lien',
    linkCopied: 'Lien copié',
    undoLink: 'Annuler la modification du lien',
    editLinkHintPlaylist:
      'Un autre lien vers cette même playlist met seulement l’adresse à jour. Un lien vers une autre playlist fait suivre celle-ci à la surveillance : elle est vérifiée depuis le début, et les titres déjà dans votre bibliothèque ne sont pas retéléchargés.',
    editLinkHintArtist:
      'Un autre lien vers ce même artiste met seulement l’adresse à jour. Un lien vers un autre artiste fait suivre celui-ci à la surveillance : ses sorties sont vérifiées depuis le début, et les titres déjà dans votre bibliothèque ne sont pas retéléchargés.',
    linkRequired: 'Collez un lien',
    needArtistLink:
      'Cette surveillance suit un artiste — collez un lien d’artiste.',
    needPlaylistLink:
      'Cette surveillance suit une playlist — collez un lien de playlist.',
    activeOn: 'Vérifiée selon l’intervalle',
    activeOff: 'En pause',
    added: 'Ajoutée le',
    save: 'Enregistrer',
    saved: 'Surveillance mise à jour',
    retargeted: 'Surveillance de {name}',
    filterCantRead: 'Illisible',
    cantRead: 'Illisible',
    cantReadLine:
      '{reason}. Les {count} dernières vérifications ont échoué, donc ce suivi ne reçoit plus de nouveaux morceaux tant qu’il ne peut pas être relu.',
    cantReadTitle:
      '{reason}. {count} vérifications d’affilée ont échoué (la première {when}) ; le suivi ne reçoit plus de nouveaux morceaux tant qu’il ne peut pas être lu. Erreur : {error}',
  },
  artistReleases: {
    title: 'Sorties',
    hint: 'Tout ce que YouTube Music, Deezer et MusicBrainz listent pour cet artiste, au dernier contrôle, et ce que votre bibliothèque en a. Activez une sortie pour la télécharger même si son type n’est pas suivi, ou désactivez-la pour ne plus la télécharger (ce qui est là reste).',
    empty: 'Aucune sortie pour l’instant',
    emptyHint: 'Elles apparaissent après le prochain contrôle.',
    summary:
      '{complete} complètes · {partly} en partie · {missing} encore vides',
    kinds: 'Depuis MusicBrainz, télécharger aussi',
    kindsHint:
      'Des types de sortie que seul MusicBrainz distingue. Les mixtapes et les bandes originales sont la musique de l’artiste ; les albums live, compilations et remixes la répètent surtout. Pour cet artiste seulement.',
    byYou: 'choisi par vous',
    switch: 'Télécharger {name}',
    switchedOn: '{name} activée',
    switchedOff: '{name} désactivée',
    noneHere: 'Rien ici.',
    check: 'Vérifier ce que j’ai',
    checking: 'Lecture des listes de titres : {done} sur {total}…',
    checkDone: 'Terminé : {count} listes lues, {failed} en échec',
    checkHint:
      'Lit la liste des titres de chaque sortie et la compare à toute votre bibliothèque, pour que les albums que vous aviez avant le suivi comptent aussi. Rien n’est téléchargé. Lent pour un gros artiste : MusicBrainz autorise une requête par seconde.',
    tracks: 'Titres de {name}',
    tracksNotRead:
      'Liste des titres pas encore lue : appuyez sur Vérifier ce que j’ai.',
    trackHave: 'Dans votre bibliothèque',
    trackMissing: 'Manquant',
    downloadMissing: 'Télécharger ce qui manque',
    downloadMissingCount: 'Télécharger {count} manquants',
    missingTitle: 'Télécharger ce qui manque ?',
    missingBody: {
      one: 'Morceaux manquants : {tracks}, d’une sortie que le suivi télécharge. Les morceaux déjà dans votre bibliothèque sont liés, pas retéléchargés.',
      other:
        'Morceaux manquants : {tracks}, de {count} sorties que le suivi télécharge. Les morceaux déjà dans votre bibliothèque sont liés, pas retéléchargés.',
    },
    missingBodyUnread: {
      one: 'Morceaux manquants : {tracks}, d’une sortie que le suivi télécharge, plus ceux des sorties dont la liste n’a pas encore été lue ({unread}). Les morceaux déjà dans votre bibliothèque sont liés, pas retéléchargés.',
      other:
        'Morceaux manquants : {tracks}, de {count} sorties que le suivi télécharge, plus ceux des sorties dont la liste n’a pas encore été lue ({unread}). Les morceaux déjà dans votre bibliothèque sont liés, pas retéléchargés.',
    },
    missingConfirm: 'Télécharger',
    missingStarted: 'Téléchargement de ce qui manque : suivez-le dans la file',
    busy: 'Cet artiste est en cours de contrôle : suivez-le dans la file.',
    missingHint:
      'Télécharger ce qui manque parcourt chaque sortie activée et récupère les morceaux que vous n’avez pas ; activez d’abord une sortie pour l’inclure.',
    kind: {
      mixtape: 'Mixtapes',
      soundtrack: 'Bandes originales',
      live: 'Albums live',
      compilation: 'Compilations',
      remix: 'Remixes',
      'dj-mix': 'Mixes DJ',
      demo: 'Démos',
    },
    section: {
      album: 'Albums',
      mixtape: 'Mixtapes',
      ep: 'EP',
      single: 'Singles',
      other: 'Live, compilations et remixes',
    },
    filter: {
      all: 'Toutes',
      missing: 'À télécharger',
      upcoming: 'À venir',
      partly: 'En partie',
      complete: 'Complètes',
      not_watched: 'Non suivies',
      off: 'Désactivées',
      not_own: 'Featurings',
    },
    state: {
      complete: 'Complète · {have}/{total}',
      partly: 'En partie · {have}/{total}',
      missing: 'À télécharger',
      upcoming: 'Sortie le {date}',
      upcomingNoDate: 'Bientôt',
      skipped: 'Sortie avant le suivi',
      not_watched: 'Non suivie',
      off: 'Désactivée',
      not_own: 'Featuring ou bootleg',
    },
  },
  watchProgress: {
    title: 'Progression des téléchargements',
    titleArtists: 'Artistes suivis : progression',
    titlePlaylists: 'Playlists suivies : progression',
    colProgress: 'Progression',
    done: 'Téléchargés',
    toGo: 'Restants',
    failed: 'Échoués',
    summary:
      '{done} titres téléchargés sur {total} · {complete} suivis complets sur {watches}',
    tooltip:
      '{done} titres téléchargés sur {total} · {toGo} restants · {failed} échoués',
    failedShort: '{count} échoués',
    failedHint:
      "Aucune source n'avait encore ces titres. Les suivis les retentent plus tard ; ouvrez la liste Toujours manquants de la file pour les retenter maintenant.",
    unread: 'Sorties pas encore comptées : {count}',
    unreadHint:
      "Leurs listes de pistes n'ont pas encore été lues, le total peut donc encore augmenter. Vérifier tous les artistes, dans l'onglet Recherchés, les lit sans rien télécharger.",
    repeats: 'Titres téléchargés plus d’une fois : {count}',
    repeatsHint:
      'Quelques-uns, c’est normal (un fichier supprimé puis téléchargé à nouveau). Beaucoup sur un même suivi peut signifier qu’il télécharge sans cesse les mêmes titres.',
    filterFailing: 'Titres en échec',
    sortProgress: 'Progression',
    sortFailed: 'Titres échoués',
    loadFailed: 'Impossible de charger la progression.',
  },
  watchStats: {
    colActivity: 'Activité',
    colStorage: 'Stockage',
    period: 'Période',
    days: { one: '{count} jour', other: '{count} jours' },
    totalNew: {
      one: 'Nouveaux titres sur le dernier jour',
      other: 'Nouveaux titres sur {count} jours',
    },
    totalSongs: 'Titres des surveillances',
    totalSize: 'Sur le disque',
    totalShared: 'Dans plusieurs surveillances',
    statsFailed: 'Impossible de charger les statistiques.',
    rateWeekShort: '{rate}/semaine',
    sharedShort: '+{count} partagés',
    activityTooltip:
      '{added} nouveaux sur les {count} derniers jours · {rate} par semaine · {trend}',
    storageTooltip:
      '{unique} uniquement dans cette surveillance · {shared} partagés avec d’autres surveillances',
    sortActivity: 'Activité récente',
    sortRate: 'Rythme moyen',
    sortGrowth: 'Croissance du stockage',
    sortStorage: 'Stockage propre',
    sortContributed: 'Titres téléchargés',
    details: 'Activité et titres',
    openInLibrary: 'Ouvrir dans la bibliothèque',
    notFound: 'Surveillance introuvable',
    notFoundHint:
      'Elle a peut-être été supprimée, ou elle appartient à un autre compte.',
    since: 'Surveillée depuis le {date}',
    tileSongs: 'Titres sur le disque',
    tileDownloaded: 'Téléchargés par elle',
    tileLinked: 'Déjà dans la bibliothèque',
    tileUnique: 'Uniquement ici',
    tileUniqueHint: {
      one: '{count} titre qu’aucune autre surveillance n’a',
      other: '{count} titres qu’aucune autre surveillance n’a',
    },
    tileShared: 'Partagés',
    tileSharedHint:
      '{size}, aussi dans d’autres surveillances, stockés une seule fois',
    tileFailing: 'En échec',
    unknownNote: {
      one: '{count} titre a été ajouté avant que Downtify note comment les titres entrent dans une surveillance.',
      other:
        '{count} titres ont été ajoutés avant que Downtify note comment les titres entrent dans une surveillance.',
    },
    missingNote: {
      one: '{count} titre noté par cette surveillance n’est plus sur le disque.',
      other:
        '{count} titres notés par cette surveillance ne sont plus sur le disque.',
    },
    activityTitle: 'Activité',
    activityHint:
      'Les nouveaux titres qu’elle a ajoutés : ni ceux déjà dans votre bibliothèque, ni ceux de sa première vérification.',
    newSongsLabel: {
      one: 'nouveau titre ajouté',
      other: 'nouveaux titres ajoutés',
    },
    rateDay: 'Par jour',
    rateWeek: 'Par semaine',
    rateMonth: 'Par mois',
    trendUp: 'En ajoute plus ces derniers temps',
    trendDown: 'En ajoute moins ces derniers temps',
    trendSteady: 'Rythme stable',
    trendIdle: 'Rien de nouveau récemment',
    trendNew: 'Trop récente pour le dire',
    periodGrowth: '{size} de nouvel audio',
    periodLinked: {
      one: '{count} autre était déjà dans votre bibliothèque',
      other: '{count} autres étaient déjà dans votre bibliothèque',
    },
    periodInitial: {
      one: '{count} est venu avec sa première vérification',
      other: '{count} sont venus avec sa première vérification',
    },
    periodUnknown: {
      one: '{count} d’entre eux a été noté avant que Downtify note comment',
      other:
        '{count} d’entre eux ont été notés avant que Downtify note comment',
    },
    barsPerDay: 'Nouveaux titres par jour',
    barsPerWeek: 'Nouveaux titres par semaine',
    providersTitle: 'D’où vient l’audio',
    failuresTitle: {
      one: '{count} titre échoue encore',
      other: '{count} titres échouent encore',
    },
    failuresClear: 'Vider',
    failuresClearHint:
      'Vider recommence la liste après un changement de réglage ; les chansons qui échouent encore reviennent à la prochaine vérification.',
    attempts: { one: '{count} essai', other: '{count} essais' },
    lastTried: 'dernier essai {when}',
    songsTitle: 'Titres de cette surveillance',
    songsHint:
      'Les plus récents d’abord, y compris ceux qui ont depuis quitté la playlist. Sélectionnez-en pour les écouter, les ajouter à une playlist ou les supprimer.',
    filter: {
      all: 'Tous',
      recent: { one: 'Dernier jour', other: '{count} derniers jours' },
      downloaded: 'Téléchargés par elle',
      linked: 'Déjà dans la bibliothèque',
      unknown: 'Avant le suivi',
    },
    noSongs: 'Aucun titre de cette surveillance sur le disque',
    noSongsHint:
      'Ils apparaissent ici dès qu’une vérification les télécharge ou les trouve dans votre bibliothèque.',
    nextTry: 'prochain essai {when}',
    nextTryNextCheck: 'réessayé à la prochaine vérification',
  },
  origin: {
    menu: 'D’où il vient',
    title: 'D’où vient ce titre',
    body: 'Les surveillances de playlists qui l’ont fait entrer dans votre bibliothèque.',
    failed: 'Impossible de charger l’origine de ce titre.',
    firstTitle: 'Téléchargé d’abord par',
    none: 'Aucune surveillance ne l’a téléchargé : il a été téléchargé à la main, ou avant que Downtify le note.',
    otherAccount: 'Une surveillance d’un autre compte',
    backfill: 'Première vérification',
    estimated: 'Probablement',
    gone: 'Cette surveillance a été supprimée ou suit désormais un autre lien.',
    watchesTitle: {
      one: 'Dans {count} surveillance',
      other: 'Dans {count} surveillances',
    },
    noWatches: 'Aucune surveillance ne l’a pour l’instant.',
    others: {
      one: '{count} d’entre elles appartient à un autre compte.',
      other: '{count} d’entre elles appartiennent à d’autres comptes.',
    },
    oneFile:
      'C’est un seul fichier : toutes les surveillances pointent vers la même copie.',
    outcome: {
      downloaded: 'L’a téléchargé',
      linked: 'Déjà dans la bibliothèque',
      unknown: 'Avant le suivi',
    },
  },
  sharing: {
    title: 'Partager « {name} »',
    hint: 'Les personnes avec qui vous la partagez peuvent l’écouter, la suivre et en enregistrer une copie. Seules celles que vous autorisez à la modifier peuvent ajouter ou retirer des titres.',
    private: 'Privée',
    privateHint: 'Vous seul pouvez la voir.',
    shared: 'Certaines personnes',
    sharedHint: 'Choisissez qui peut la voir.',
    public: 'Publique',
    publicHint: 'Tout le monde sur ce serveur peut la voir.',
    noOtherUsers: 'Il n’y a pas d’autre compte avec qui partager.',
    findUser: 'Chercher une personne',
    loadingUsers: 'Chargement des personnes…',
    saved: {
      private: '« {name} » est de nouveau privée',
      shared: '« {name} » partagée',
      public: '« {name} » est maintenant publique',
    },
    share: 'Partager…',
    new: 'Nouveau',
    following: 'Suivie',
    follow: 'Suivre',
    unfollow: 'Ne plus suivre',
    followed: 'Vous suivez « {name} »',
    unfollowed: 'Vous ne suivez plus « {name} »',
    saveCopy: 'Enregistrer une copie',
    copied: 'Copie enregistrée sous « {name} »',
    open: 'Ouvrir',
    detach: 'Détacher de la source',
    detachTitle: 'Détacher « {name} » de sa source ?',
    detachBody:
      'Vous pourrez ajouter et retirer des titres. Les titres restent tels quels, mais Downtify cesse de synchroniser la playlist avec Spotify ou YouTube Music et supprime sa surveillance, s’il y en a une.',
    detached: '« {name} » peut maintenant être modifiée',
    by: 'par {owner}',
    sharedWithCount: {
      one: 'Partagée avec {count} personne',
      other: 'Partagée avec {count} personnes',
    },
    sharedWithMe: 'Partagées avec moi',
    sharedWithMeHint:
      'Playlists que d’autres personnes ont partagées avec vous. Vous pouvez les écouter et, quand le propriétaire l’autorise, y ajouter ou retirer des titres.',
    publicPlaylists: 'Playlists publiques',
    publicPlaylistsHint:
      'Partagées avec tout le monde sur ce serveur. Suivez-en une pour la garder dans la barre latérale.',
    navTitle: 'Partagées avec vous',
    showMore: 'Afficher {count} de plus',
  },
  settings: {
    apps: 'Apps',
    title: 'Paramètres',
    subtitle: 'Comment Downtify trouve, télécharge et tague votre musique.',
    sections: 'Sections',
    general: 'Général',
    sources: 'Sources audio',
    files: 'Téléchargements et fichiers',
    tags: 'Tags et paroles',
    library: 'Bibliothèque',
    about: 'À propos',
    unsaved: 'Modifications non enregistrées',
    save: 'Enregistrer',
    discard: 'Annuler les modifications',
    saved: 'Paramètres enregistrés',
    required: 'Obligatoire',
    reset: 'Réinitialiser',
    custom: 'Valeur personnalisée',
    leaveTitle: 'Abandonner les modifications ?',
    leaveBody: 'Vos modifications des paramètres n’ont pas été enregistrées.',
    appearance: 'Apparence',
    theme: 'Thème',
    themeHint: 'Système suit le mode clair ou sombre de l’appareil.',
    themeDark: 'Sombre',
    themeLight: 'Clair',
    themeSystem: 'Système',
    language: 'Langue',
    languageHint: 'Utilisée dans toute l’interface.',
    playerGroup: 'Lecteur',
    showLyrics: 'Afficher les paroles dans le lecteur',
    showLyricsHint:
      'Désactivez pour masquer le panneau des paroles, son bouton et son raccourci. Vos fichiers conservent leurs paroles et les téléchargements continuent de les chercher.',
    playVideos: 'Lire les clips',
    playVideosHint:
      'Quand un titre a un clip, Lecture en cours l’affiche en arrière-plan, assombri et sans le son — la pochette, les paroles et le titre restent tels quels.',
    musicVideosGroup: 'Clips vidéo',
    musicVideos: 'Télécharger les clips',
    musicVideosHint:
      'Enregistre le clip officiel de chaque titre téléchargé dans le même dossier, pour Plex, Jellyfin et le lecteur. Les vidéos sont récupérées une à une après le titre, jusqu’en 1080p.',
    musicVideoName: 'Nom du fichier vidéo',
    musicVideoNameHint:
      'Sans l’extension. Variables : {variables}. Par défaut, le nom du fichier du titre suivi de « -video » : c’est ainsi que Plex lie une vidéo à sa piste.',
    musicVideoFormat: 'Format vidéo',
    musicVideoFormatHint:
      'Le MP4 se lit partout. Choisissez MKV si votre serveur multimédia affiche les vidéos MP4 comme des titres.',
    searchGroup: 'Recherche',
    searchPlaceholder: 'Rechercher dans les paramètres',
    searchLabel: 'Rechercher dans les paramètres',
    searchClear: 'Effacer la recherche',
    searchLoading: 'Recherche…',
    searchNothing: 'Rien dans les paramètres ne correspond à « {query} »',
    playlistsGroup: 'Playlists',
    showPublicPlaylists: 'Afficher les playlists publiques',
    showPublicPlaylistsHint:
      'Affiche les playlists publiques des autres dans la bibliothèque. Celles que vous suivez apparaissent toujours.',
    allowPlaylistSharing: 'Autoriser les utilisateurs à partager des playlists',
    allowPlaylistSharingHint:
      'Les utilisateurs peuvent partager leurs playlists avec d’autres ou les rendre publiques. Désactivé, toutes les playlists partagées restent masquées jusqu’à la réactivation.',
    perUserLibrary: 'Chaque utilisateur a sa propre bibliothèque',
    perUserLibraryHint:
      'Les utilisateurs ne voient que les titres qu’ils ont téléchargés, plus ceux des playlists qu’ils peuvent ouvrir. Les administrateurs voient toujours tout. Les titres que personne n’a téléchargés avec Downtify (ajoutés à la main dans le dossier) ne sont alors visibles que par les administrateurs.',
    searchAlbums: 'Afficher les albums dans les résultats',
    searchAlbumsHint:
      'Chercher aussi les albums, avec la possibilité de télécharger l’album entier.',
    shortcutsGroup: 'Clavier',
    shortcutsHint: 'Contrôlez la lecture et naviguez sans souris.',
    showShortcuts: 'Voir les raccourcis',
    sourcesTitle: 'Provenance de l’audio',
    sourcesHint:
      'Chaque titre essaie les sources activées dans cet ordre jusqu’à trouver une correspondance.',
    sourcesOwnServersOnly:
      "Seuls vos propres serveurs sont activés : un titre qu'ils n'ont pas échoue au lieu de venir de YouTube. Réactivez YouTube Music pour vous en servir en secours.",
    moveUp: 'Monter',
    moveDown: 'Descendre',
    sourceSlskd: 'Soulseek (slskd)',
    sourceSlskdHint: 'Votre propre serveur slskd — souvent sans perte',
    sourceYtm: 'YouTube Music',
    sourceYtmHint: 'Meilleures correspondances de métadonnées',
    sourceYt: 'YouTube',
    sourceYtHint: 'Solution de repli pour les titres absents de YouTube Music',
    sourceSoundcloud: 'SoundCloud',
    sourceSoundcloudHint:
      'Les mises en ligne absentes ailleurs, et le titre même des liens SoundCloud',
    sourceNeedsTitle: 'Ce que demande chaque source',
    sourceNeedsSlskd:
      'slskd : votre propre serveur slskd, relié au réseau gratuit Soulseek. Sans abonnement ; la qualité est ce que les gens partagent, souvent FLAC ou MP3 320.',
    sourceNeedsDeemix:
      'Deemix : votre propre serveur Deemix et votre propre compte Deezer. Un compte gratuit n’obtient que du MP3 128 kbps ; MP3 320 et FLAC demandent une offre Deezer payante. Downtify n’en fournit pas et n’en contourne pas.',
    sourceNeedsYoutube:
      'YouTube Music et YouTube : rien à configurer. Le son est avec perte (environ 128–160 kbps).',
    sourceNeedsSoundcloud:
      'SoundCloud : rien à configurer, aucun compte. Les flux sont en général à 128–160 kbps.',
    sourceNeedsCover:
      'Quelle que soit la source, la pochette intégrée est celle que Downtify récupère pour la chanson (Réglages → Téléchargements → Taille de la pochette).',
    deemixTitle: 'Deemix',
    deemixHint:
      'Télécharger avec votre serveur Deemix. La qualité demandée nécessite les droits Deezer correspondants.',
    deemixEnabled: 'Utiliser Deemix',
    deemixInPlace:
      'Conserver la musique, les pochettes et les paroles dans le dossier partagé Deemix, sans réécrire les tags. Configurer un fichier ARL privé sur le serveur ; ne pas le saisir ici.',
    deemixUrl: 'Adresse du serveur Deemix',
    deemixRemote: 'Dossier de téléchargement dans Deemix',
    deemixLocal: 'Même dossier dans Downtify (lecture seule acceptée)',
    deemixQuality: 'Qualité audio',
    slskdTitle: 'slskd',
    slskdFormats: 'Priorité des formats',
    slskdFormatsHint:
      'Extensions séparées par des virgules, de la plus prioritaire à la moins prioritaire (ex. flac, mp3).',
    slskdMinBitrate: 'Débit minimum des formats avec perte',
    slskdMinBitrateHint:
      'Les fichiers avec perte qui indiquent un débit inférieur sont ignorés. Ceux qui n’en indiquent aucun restent acceptés, sauf avec la priorité stricte des formats. En mode strict, FLAC est exempté.',
    slskdAttempts: 'Tentatives de candidats',
    slskdAttemptsHint:
      'En mode strict, ce nombre de candidats est essayé par format ; sinon, il s’applique au total.',
    slskdStrictPriority: 'Priorité stricte des formats',
    slskdStrictPriorityHint:
      'Essaie chaque format dans l’ordre et classe les correspondances dans chaque format.',
    slskdWhitelist: 'Autoriser uniquement les formats listés',
    slskdWhitelistHint:
      'Refuse les résultats dont l’extension ne figure pas dans la liste.',
    slskdHint:
      'Téléchargez depuis Soulseek via votre serveur slskd. Les titres introuvables passent à la source suivante.',
    slskdEnabled: 'Utiliser slskd',
    slskdEnabledHint: 'Nécessite l’URL du serveur et une clé d’API.',
    slskdUrl: 'URL du serveur',
    slskdKey: 'Clé d’API',
    slskdFolder: 'Dossier de téléchargement slskd',
    slskdFolderHint: 'Le chemin dans le conteneur Downtify, pas sur l’hôte.',
    slskdTimeout: 'Délai total',
    slskdQueuedTimeout: 'Délai en file',
    slskdTimeoutHint:
      'Durée maximale d’un téléchargement avant de passer au candidat suivant.',
    slskdQueuedTimeoutHint:
      'Durée d’attente dans la file d’envoi d’un autre utilisateur avant de passer à autre chose.',
    slskdProfile: 'Profil de qualité',
    slskdProfileHint:
      'Un point de départ pour la liste des formats. Modifiez n’importe quel champ ci-dessous pour l’adapter.',
    slskdProfileDefault: 'Par défaut',
    slskdProfileLossless: 'Sans perte d’abord',
    slskdProfileLossy: 'Avec perte uniquement',
    slskdAdvanced: 'Réglage fin de la qualité et de la correspondance',
    slskdAdvancedHint:
      'Règles de débit supplémentaires, tentatives et délais. Désactivé, les règles de débit supplémentaires ne sont pas utilisées.',
    slskdUnknownBitrate: 'Fichiers sans débit indiqué',
    slskdUnknownBitrateHint:
      'Certains utilisateurs de Soulseek ne partagent pas le débit. Par défaut, ces fichiers ne sont refusés qu’en mode strict avec un débit minimum.',
    slskdUnknownAuto: 'Par défaut',
    slskdUnknownAllow: 'Autoriser',
    slskdUnknownReject: 'Refuser',
    slskdPreferBitrate: 'Essayer d’abord le débit le plus élevé',
    slskdPreferBitrateHint:
      'Parmi les fichiers suffisamment proches, commencer par la meilleure qualité plutôt que par le nom de fichier le plus proche.',
    slskdFormatFloors: 'Débit minimum par format',
    slskdFormatFloorsHint:
      'Laissez vide pour utiliser le minimum ci-dessus. Les formats efficaces comme AAC (m4a) et Opus sonnent bien à des débits plus faibles que le MP3.',
    slskdMaxBitrate: 'Débit maximum',
    slskdMaxBitrateHint:
      '0 accepte tout. Environ 400 ignore l’audio sans perte dans les fichiers .m4a (ALAC) et garde des fichiers légers.',
    slskdInPlace: 'Laisser les fichiers dans le dossier slskd',
    slskdInPlaceHint:
      'Activé : tague les fichiers sur place et conserve-les. Désactivé : copie et tague dans Téléchargements ; la source est supprimée uniquement après un import réussi. En cas d’échec, la source est conservée.',
    slskdKeepCover: 'Garder la pochette du fichier si elle est plus grande',
    slskdKeepCoverHint:
      'Les fichiers partagés contiennent souvent la pochette de l’album en pleine taille. Activé : un fichier slskd garde sa pochette si elle est plus grande que celle que Downtify récupère (Spotify, YouTube Music). Désactivé : la pochette récupérée la remplace toujours.',
    youtubeTitle: 'YouTube',
    cookies: 'Cookies YouTube',
    cookiesHint:
      'Certains titres — surtout explicites — ne sont lisibles qu’avec un compte adulte connecté. Envoyez un cookies.txt exporté depuis un navigateur connecté à YouTube.',
    cookiesOn: 'Configuré',
    cookiesUpload: 'Envoyer cookies.txt',
    cookiesReplace: 'Remplacer',
    cookiesUpdated: 'Mis à jour {when}',
    cookiesSaved: 'Cookies enregistrés',
    cookiesDeleteTitle: 'Supprimer le cookies.txt enregistré ?',
    cookiesLocked:
      'Défini par la variable d’environnement DOWNTIFY_COOKIES_FILE.',
    cookiesEnvMissing:
      'Ce fichier n’existe pas dans le conteneur — vérifiez le chemin et le volume.',
    cookiesCheck: 'Vérifier',
    cookiesChecked: 'vérifié {when}',
    cookiesStateValid: 'Connecté',
    cookiesStateSignedOut: 'Déconnecté',
    cookiesStateNoAccount: 'Aucun compte',
    cookiesStateError: 'Échec de la vérification',
    cookiesStateUnknown: 'Pas encore vérifié',
    cookiesBotCheck: 'contrôle anti-bot {when}',
    cookiesSignedOutHint:
      "YouTube n'accepte plus ces cookies. Connectez-vous à YouTube dans une fenêtre privée, exportez un nouveau cookies.txt, fermez la fenêtre et importez le fichier ici.",
    cookiesKeepAliveHint:
      'Downtify garde ces cookies connectés en les renouvelant toutes les quelques minutes. Exportez-les depuis une fenêtre privée puis fermez-la : un onglet resté ouvert les fait tourner et déconnecte cette copie.',
    audioGroup: 'Audio',
    format: 'Format',
    formatHint:
      'Les fichiers téléchargés depuis YouTube sont convertis dans ce format.',
    formatOriginal: 'Original',
    formatOriginalHint:
      'Conserver le meilleur flux audio disponible sans le réencoder. L’extension du fichier dépend de la source.',
    bitrate: 'Qualité',
    bitrateHint: 'Débit pour les formats avec perte.',
    bitrateLossless: 'Non utilisé pour le FLAC, qui est sans perte.',
    bitrateOriginal:
      'Non utilisé lorsque le format audio original est conservé.',
    avoidFormats: 'Formats à éviter',
    avoidFormatsHint:
      'Les téléchargements n’ajoutent jamais un fichier dans ces formats à ta bibliothèque. slskd les ignore et cherche un autre fichier ; une source qui en fournit un quand même compte comme n’ayant rien trouvé, et la source suivante est essayée. Ton format de téléchargement ne peut pas en faire partie.',
    avoidFormatsLocked: 'Ton format de téléchargement ne peut pas être évité',
    verifyAudio: 'Vérifier l’audio téléchargé',
    verifyAudioHint:
      'Chaque titre téléchargé depuis YouTube ou SoundCloud est décodé une fois. Si l’audio est arrivé endommagé — mauvaise durée ou erreurs de décodage —, le meilleur format suivant est téléchargé à la place. Prend un instant par titre.',
    filesGroup: 'Fichiers',
    template: 'Nom de fichier',
    templateHint: 'Utilisez / pour créer des dossiers.',
    templatePreview: 'Exemple :',
    byArtist: 'Classer par artiste',
    byArtistHint:
      'Enregistrer les titres dans un dossier par artiste — ceux des playlists aussi.',
    byAlbum: 'Classer par album',
    byAlbumHint:
      'Enregistrer les titres dans un dossier par album. Avec « par artiste », cela donne Artiste/Album.',
    matchFolderCase:
      'Réutiliser les dossiers et fichiers qui ne diffèrent que par la casse',
    matchFolderCaseHint:
      'Sur un disque sensible à la casse, un nouveau téléchargement va dans le dossier existant dont le nom ne diffère que par les majuscules et minuscules (« LINKIN PARK » dans « Linkin Park ») au lieu d’en créer un second, et un fichier dont le nom ne diffère que par la casse est pris pour le fichier du titre au lieu de l’enregistrer deux fois. Les tags ne changent pas.',
    overwrite: 'Retélécharger si le fichier existe',
    overwriteHint:
      'Désactivez pour ignorer les titres déjà présents et économiser de la bande passante.',
    overwriteKeepBetter: 'Remplacer uniquement par un audio égal ou meilleur',
    overwriteKeepBetterHint:
      'Un titre retéléchargé ne remplace votre fichier que si son audio est au moins aussi bon : le sans perte l’emporte sur l’audio avec perte, puis le débit décide. Sinon, votre fichier est conservé tel quel.',
    completeAlbums: 'Garder chaque album complet',
    completeAlbumsHint:
      "Le suivi d'artistes retélécharge un titre pour chaque sortie où il figure (un album, un best-of, une édition deluxe) au lieu de lier la copie que vous avez déjà. Prend plus de place sur le disque.",
    artistWatchDeezer: "Le suivi d'artistes lit aussi Deezer",
    artistWatchDeezerHint:
      "Ajoute les sorties que la page de l'artiste sur YouTube Music omet. Activé plus tard, la vérification suivante parcourt toutes les sorties que Deezer liste ; les titres que vous avez déjà sont liés.",
    artistWatchMusicbrainz: "Le suivi d'artistes lit aussi MusicBrainz",
    artistWatchMusicbrainzHint:
      "Ajoute les mixtapes et les sorties anciennes que ni YouTube Music ni Deezer ne listent. Activé plus tard, la vérification suivante parcourt toutes les sorties qu'il ajoute ; la première vérification d'un grand artiste prend quelques minutes.",
    artistWatchKinds: 'Types de sortie MusicBrainz',
    artistWatchKindsHint:
      'Téléchargés en plus des albums, EP et singles, sauf si un suivi choisit les siens sur sa page.',
    m3u: 'Écrire des playlists M3U',
    m3uHint:
      'Enregistre un .m3u pour chaque playlist téléchargée, pour Jellyfin, Plex, Navidrome et d’autres.',
    playlistCover: 'Enregistrer la pochette de la playlist',
    playlistCoverHint:
      'Écrit la pochette de la playlist à côté de son .m3u, pour que les serveurs multimédias l’affichent au lieu d’une icône générique.',
    pacingGroup: 'Cadence',
    parallel: 'Téléchargements simultanés',
    parallelHint: 'Nombre de titres téléchargés ou synchronisés en même temps.',
    delay: 'Pause entre téléchargements',
    delayHint:
      'Attendre entre les titres pour ressembler moins à un robot sur les grandes playlists.',
    maxDuration: 'Durée maximale',
    maxDurationHint:
      'Les morceaux plus longs ne sont ni téléchargés ni lus. 0 accepte tout.',
    unlimited: 'Illimité',
    syncDelay: 'Pause entre les recherches de synchro',
    syncDelayHint:
      'Attend après chaque lot de titres importés (taille = Téléchargements simultanés) avant de chercher paroles, pochette et genre. Évite les limites de débit sur les gros dossiers.',
    loudnessGroup: 'Volume sonore',
    replaygain: 'Écrire les balises ReplayGain',
    replaygainHint:
      'Mesure chaque nouveau téléchargement et écrit son gain de piste et son pic dans le fichier, pour que Navidrome et d’autres lecteurs égalisent le volume. Ajoute quelques secondes par morceau. Les anciens fichiers les obtiennent via Bibliothèque → Améliorer la bibliothèque. Désactivé par défaut.',
    idsGroup: 'Identifiants des titres',
    isrc: 'Écrire les codes ISRC',
    isrcHint:
      'Enregistre l’ISRC de chaque nouveau téléchargement, le code qui désigne un enregistrement, pour reconnaître le même titre sous un autre nom. Recherché sur Deezer ; omis s’il n’est pas certain.',
    acoustid: 'Identifier les titres par le son (AcoustID)',
    acoustidHint:
      'Permet à Bibliothèque → Améliorer la bibliothèque d’identifier les anciens fichiers par leur empreinte audio et d’ajouter leur ISRC quand la correspondance est certaine. Nécessite votre propre clé d’API AcoustID gratuite. Désactivé par défaut.',
    acoustidKey: 'Clé d’API AcoustID',
    acoustidKeyHint:
      'Enregistrez une application sur AcoustID (gratuit) et collez sa clé d’API ici. Elle est gardée à part des autres réglages et n’est plus jamais affichée en entier.',
    acoustidKeyPlaceholder: 'Collez votre clé d’API',
    acoustidBad: 'Ceci ne ressemble pas à une clé d’API',
    acoustidSaveKey: 'Enregistrer la clé',
    acoustidTest: 'Tester la clé',
    acoustidRemoveKey: 'Retirer la clé',
    acoustidKeyWorks: 'AcoustID a accepté la clé.',
    acoustidKeyRefused:
      'AcoustID a refusé la clé. Utilisez la clé API d’une application (acoustid.org → Your applications), pas la clé API utilisateur de la page de votre compte.',
    acoustidSaveFailed: 'Impossible de joindre le serveur',
    acoustidToolFpcalc: 'Les empreintes sont créées avec fpcalc.',
    acoustidToolFfmpeg:
      'Les empreintes sont créées avec Chromaprint de FFmpeg.',
    acoustidToolMissing:
      'Aucun outil d’empreinte trouvé : installez fpcalc (Chromaprint) sur le serveur.',
    artGroup: 'Pochette',
    coverArt: 'Intégrer la pochette',
    coverArtHint:
      'Désactivez pour des fichiers plus légers et des téléchargements plus rapides.',
    coverMin: 'Taille minimale de la pochette',
    coverMinHint:
      'Relève l’objectif de taille de pochette ci-dessus à au moins cette valeur. Désactivé : seule la taille de pochette fixe l’objectif.',
    coverMinOff: 'Désactivé',
    coverLargest: 'Toujours utiliser la plus grande pochette',
    coverLargestHint:
      'À chaque téléchargement, Spotify, iTunes et YouTube Music sont interrogés pour la pochette de la sortie et la plus grande est intégrée (souvent 1200 px depuis iTunes). Un peu plus lent par titre. Désactivé : la pochette de la source du titre, sauf si elle est sous le minimum.',
    coverSize: 'Taille de la pochette',
    coverSizeHint:
      'La taille visée par la pochette de chaque téléchargement. Une plus petite – la plus grande de Spotify fait 640 px – est remplacée par la plus grande que Spotify, iTunes, YouTube Music ou Deezer ont pour le même titre. Les pochettes ne sont jamais agrandies.',
    coverSizeRaised:
      'La taille minimale de pochette ci-dessous la porte à {px} px ; les tailles plus petites sont donc grisées.',
    coverSizeRaisedShort: 'Portée à {px} px par la taille minimale de pochette',
    artistCover: "Obtenir automatiquement les photos d'artiste",
    artistCoverHint:
      "Enregistre la photo d'artiste la plus nette trouvée (Apple Music, Spotify, YouTube Music ou Deezer) dans .metadata/ArtistImage ; utilisable aussi par des services comme Navidrome. Les petites photos enregistrées avant sont remplacées par des plus nettes une fois par jour.",
    artistCoverBanner: "Obtenir automatiquement les bannières d'artiste",
    artistCoverBannerHint:
      'Enregistre la bannière large la plus nette trouvée (Spotify, YouTube Music ou Apple Music) dans .metadata/ArtistBannerImage. Les petites bannières ou les bannières vides enregistrées avant sont remplacées par des plus nettes une fois par jour.',
    lyricsGroup: 'Paroles',
    lyrics: 'Télécharger les paroles',
    lyricsHint:
      'Intègre les paroles dans chaque fichier. Les versions synchronisées sont aussi enregistrées en .lrc.',
    lyricsLrcBeside: 'Garder le .lrc à côté de l’audio',
    lyricsLrcBesideHint:
      'Désactivez pour écrire les .lrc dans leur propre dossier, pas à côté de chaque MP3.',
    lyricsLrcFolder: 'Dossier des paroles',
    lyricsLrcFolderHint:
      'Hors des téléchargements et des dossiers de musique extra. La même arborescence relative que l’audio est recréée ici.',
    lyricsLrcFolderPlaceholder: '/data/lyrics',
    lyricsProviders: 'Fournisseurs',
    lyricsProvidersHint:
      'Chaque titre essaie les fournisseurs activés dans cet ordre jusqu’à ce que l’un ait des paroles. Ce qu’un fournisseur n’avait pas est retenu un mois, pour ne pas l’interroger à chaque téléchargement.',
    lyricsLrclibHint: 'Base communautaire — paroles simples et synchronisées',
    lyricsNetease: 'NetEase Cloud Music',
    lyricsNeteaseHint: 'Vaste catalogue, généralement synchronisé',
    lyricsKugou: 'Kugou Music',
    lyricsKugouHint: 'Grand catalogue, synchronisées',
    lyricsSyncedOnly: 'Paroles synchronisées uniquement',
    lyricsSyncedOnlyHint:
      'Ignore les paroles sans horodatage et interroge le fournisseur suivant. Améliorer la bibliothèque compte alors les titres n’ayant que des paroles simples comme sans paroles. Les paroles synchronisées les remplacent, y compris dans les tags du fichier.',
    ratingsGroup: 'Notes depuis Deezer',
    ratingsHint:
      'Attribue à tes morceaux dans Navidrome de 0 à 5 étoiles selon leur popularité sur Deezer, comme dztnr. Les étoiles appartiennent au compte Navidrome ci-dessus.',
    ratingsRepeat: 'Répéter',
    ratingsRepeatOff: 'Désactivé',
    ratingsRepeatDaily: 'Tous les jours',
    ratingsRepeatWeekly: 'Toutes les semaines',
    ratingsRepeatMonthly: 'Tous les mois',
    ratingsSkipRated: 'Ignorer les morceaux qui ont déjà des étoiles',
    ratingsSkipRatedHint:
      'Les étoiles que tu as mises toi-même sont conservées. Les exécutions suivantes ignorent tout morceau qui a déjà des étoiles.',
    ratingsSkipStarred: 'Ignorer les favoris',
    ratingsGrading: 'Notation',
    ratingsGradingAbsolute: 'Popularité mondiale',
    ratingsGradingArtist: "Par rapport au meilleur morceau de l'artiste",
    ratingsGradingAlbum: "Par rapport au meilleur morceau de l'album",
    ratingsGradingHint:
      "La comparaison avec le meilleur morceau de l'artiste donne aussi 5 étoiles aux tubes des artistes peu connus.",
    ratingsRun: 'Lancer maintenant',
    ratingsPreview: 'Aperçu',
    ratingsStop: 'Arrêter',
    ratingsReading: 'Lecture de ta bibliothèque Navidrome…',
    ratingsProgress: '{done} sur {total} morceaux',
    ratingsLast:
      'Dernière exécution {when} : {rated} notés, {skipped} ignorés, {notFound} introuvables sur Deezer',
    ratingsLastPreview:
      'Aperçu {when} : {rated} seraient notés, {skipped} ignorés, {notFound} introuvables sur Deezer',
    ratingsStopped: 'Arrêtée',
    ratingsNext: 'Prochaine exécution {when}',
    ratingsNextSoon: "Prochaine exécution dans l'heure",
    ratingsNever: 'Pas encore exécutée',
    ratingsFailedDeezer:
      'Deezer n’a pas répondu pendant plusieurs minutes. Les étoiles déjà attribuées sont conservées, et la prochaine exécution reprend là où celle-ci s’est arrêtée.',
    ratingsFailedNavidrome: 'Erreur Navidrome : {message}',
    ratingsFailed: 'La notation a échoué : {message}',
    ratingsNotConfigured: "Enregistre d'abord la connexion à Navidrome.",
    ratingsBusy: 'Une notation est déjà en cours.',
    ratingsColSong: 'Morceau',
    ratingsColRank: 'Popularité sur Deezer',
    ratingsColStars: 'Étoiles',
    ratingsUnmatched: 'Introuvables sur Deezer ({count})',
    ratingsFirstRows: 'Affichage des {count} premiers morceaux.',
    navidromeTitle: 'Navidrome',
    navidromeHint:
      'Reproduit les playlists téléchargées dans Navidrome. Son dossier musical doit inclure les téléchargements de Downtify.',
    navidromeEnabled: 'Utiliser Navidrome',
    navidromeEnabledHint:
      'Nécessite l’URL du serveur, un identifiant et un mot de passe.',
    navidromeUrl: 'URL du serveur',
    navidromeUser: 'Identifiant',
    navidromePassword: 'Mot de passe',
    navidromeAdminUser: 'Identifiant administrateur',
    navidromeAdminPassword: 'Mot de passe administrateur',
    navidromeAdminHint:
      'Facultatif — permet à Downtify de lancer un scan pour que les nouveaux titres apparaissent plus vite.',
    test: {
      connection_not_deemix:
        'Le serveur ne r\u00e9pond pas comme une instance Deemix compatible.',
      quality_unavailable:
        'Le compte Deezer ne permet pas la qualit\u00e9 demand\u00e9e.',
      button: 'Tester la connexion',
      testing: 'Test en cours…',
      needFields: 'Remplissez d’abord les champs ci-dessus.',
      requestFailed:
        'Le test n’a pas pu s’exécuter. Downtify est-il toujours joignable ?',
      connected: 'Connecté à {server}.',
      unknown: 'Réponse inattendue du test ({code}).',
      config_missing: 'Remplissez d’abord les champs obligatoires.',
      connection_unreachable:
        'Impossible de joindre {url}. Vérifiez l’adresse, et que le serveur tourne et est joignable depuis Downtify.',
      connection_timeout: '{url} n’a pas répondu à temps.',
      connection_bad_url:
        'Cette adresse n’est pas valide. Commencez par http:// ou https://.',
      connection_tls:
        'Le certificat HTTPS n’est pas de confiance. Utilisez http://, ou un certificat d’une autorité de confiance.',
      connection_not_slskd:
        'Quelque chose répond sur {url}, mais cela ne ressemble pas à slskd. Vérifiez l’adresse et le port.',
      connection_not_navidrome:
        'Quelque chose répond sur {url}, mais cela ne ressemble pas à Navidrome. Vérifiez l’adresse et le port.',
      connection_http_error: 'Le serveur a répondu par une erreur ({detail}).',
      auth_bad_key: 'slskd a refusé la clé d’API.',
      auth_bad_credentials:
        'Navidrome a refusé le nom d’utilisateur ou le mot de passe.',
      auth_api_error: 'Navidrome a répondu : {detail}',
      soulseek_ok: 'slskd est connecté à Soulseek.',
      soulseek_offline:
        'slskd n’est pas connecté à Soulseek. Il ne trouvera rien tant qu’il ne l’est pas.',
      folder_ok: 'Downtify peut lire {detail}.',
      folder_missing:
        'Downtify ne peut pas lire {detail}. Ce doit être le dossier où slskd télécharge, monté dans ce conteneur.',
      scan_ok: 'Ce compte peut lancer des analyses de la bibliothèque.',
      scan_not_admin:
        'Ce compte ne peut pas lancer d’analyse de la bibliothèque : Navidrome la réserve aux administrateurs. Renseignez l’identifiant et le mot de passe administrateur pour que les nouveaux morceaux apparaissent plus vite.',
      scan_not_admin_separate:
        'Le compte administrateur indiqué n’est pas administrateur, il ne peut donc pas lancer d’analyses de la bibliothèque.',
      scan_bad_admin:
        'Navidrome a refusé le nom d’utilisateur ou le mot de passe de l’administrateur.',
    },
    navidromeSync: 'Créer les playlists dans Navidrome',
    navidromeSyncHint:
      'Après les téléchargements de playlists et les vérifications, maintient une playlist du même nom dans Navidrome.',
    doctor: 'Docteur',
    navidromeM3uImport: 'Laisser Navidrome importer les playlists M3U',
    navidromeM3uImportHint:
      'Navidrome transforme chaque M3U écrit par Downtify en playlist avec sa pochette. Activé, Downtify n’en crée pas une deuxième via l’API.',
    discoverNavidromePlays: 'Utiliser les écoutes Navidrome dans Découvrir',
    discoverNavidromePlaysHint:
      'Ce que ce compte Navidrome écoute et met en favori compte dans les suggestions de Découvrir, pour les administrateurs (Navidrome n’indique que les écoutes du compte lui-même).',
    navidromeScanWhenIdle: 'Attendre que personne n’écoute pour analyser',
    navidromeScanWhenIdleHint:
      'Tant qu’une app Navidrome joue, l’analyse que Downtify lance après les téléchargements attend (vérifié chaque minute), pour ne pas couper la lecture. Les nouvelles chansons apparaissent dans Navidrome dès la fin de la lecture.',
    navidromePublic: 'Rendre publiques les playlists Navidrome',
    primaryLibrary: 'Dossier principal',
    primaryLibraryHint:
      'Préférer ce dossier pour les chansons du même artiste et du même album. Les fichiers et les chemins des playlists sont conservés ; aucune suppression.',
    libraryGroup: 'Bibliothèque',
    coverCache: 'Cache des pochettes',
    coverCacheHint:
      'Garde les pochettes extraites sur le disque pour accélérer la bibliothèque. Utilise de l’espace.',
    reconcile: 'Réparer les chemins',
    reconcileHint:
      'Fichiers déplacés ou renommés hors de Downtify ? Ceci met à jour les chemins enregistrés et réécrit les playlists M3U et Navidrome si elles sont activées.',
    reconcileButton: 'Réparer les chemins',
    reconcilePaths: {
      one: '{count} chemin mis à jour.',
      other: '{count} chemins mis à jour.',
    },
    reconcilePruned: {
      one: '{count} entrée de fichier manquant supprimée.',
      other: '{count} entrées de fichiers manquants supprimées.',
    },
    reconcileIndexed: {
      one: '{count} titre indexé.',
      other: '{count} titres indexés.',
    },
    reconcilePlaylists: 'Playlists actualisées : {playlists}.',
    reconcileNone: 'Tout était déjà à jour.',
    reconcileError: 'Impossible de réparer les chemins de la bibliothèque.',
    externalLibraryTitle: 'Dossiers de musique existants',
    externalLibraryHint:
      'Dossiers d’audio que vous avez déjà. Les fichiers restent en place ; Downtify lit leurs balises et les range sous les artistes correspondants. Dans Docker, utilisez le chemin dans le conteneur et montez le dossier de l’hôte.',
    externalLibraryFolder: 'Dossier',
    externalLibraryFolderHint:
      'Le chemin dans le conteneur Downtify, pas sur l’hôte.',
    externalLibraryPlaceholder: '/music/collection',
    externalLibraryAdd: 'Ajouter un dossier',
    externalLibraryRemove: 'Retirer le dossier',
    externalLibrarySync: 'Synchroniser les dossiers',
    externalLibrarySyncing: 'Synchronisation des dossiers…',
    externalLibrarySyncProgress: '{done} sur {total} titres',
    externalLibraryUnmapError:
      'Impossible de retirer ce dossier de la bibliothèque.',
    externalLibrarySynced: {
      one: '{count} titre ajouté.',
      other: '{count} titres ajoutés.',
    },
    externalLibrarySkipped: {
      one: '{count} déjà présent dans la bibliothèque a été ignoré.',
      other: '{count} déjà présents dans la bibliothèque ont été ignorés.',
    },
    externalLibraryMissing: {
      one: '{count} dossier n’a pas pu être lu.',
      other: '{count} dossiers n’ont pas pu être lus.',
    },
    externalLibraryLyrics: {
      one: 'Paroles intégrées sur {count} titre.',
      other: 'Paroles intégrées sur {count} titres.',
    },
    externalLibraryCovers: {
      one: 'Pochette récupérée pour {count} titre.',
      other: 'Pochettes récupérées pour {count} titres.',
    },
    externalLibrarySyncError: 'Impossible de synchroniser ces dossiers.',
    externalLibraryErrors: {
      one: '{count} titre a rencontré une erreur.',
      other: '{count} titres ont rencontré une erreur.',
    },
    externalLibraryLogTitle: 'Journal de la dernière synchro',
    externalLibraryLogImported: 'Importé · {artist} — {title}',
    externalLibraryLogDuplicate: 'Doublon · {artist} — {title}',
    externalLibraryLogDuplicateFolder: 'Déjà listé · {artist} — {title}',
    externalLibraryLogError: 'Erreur · {artist} — {title}',
    externalLibraryLogMissingFolder: 'Dossier introuvable · {file}',
    externalLibraryLogUnknownArtist: 'Artiste inconnu',
    externalLibraryLogNoteLyrics: 'paroles',
    externalLibraryLogNoteCover: 'pochette',
    externalLibraryLogNoteGenre: 'genre',
    externalLibraryLogNoteNoLyrics: 'paroles introuvables',
    version: 'Version {version}',
    upToDate: 'À jour',
    source: 'Code source',
    sourceHint: 'Downtify est open source.',
    docs: 'Documentation',
    docsHint: 'Installation, paramètres et référence de l’API.',
    openDocs: 'Ouvrir la documentation',
    users: 'Utilisateurs',
    activity: 'Activité',
    personalHint:
      'Rien qu’à vous : ils suivent votre compte dans chaque navigateur et ne changent rien pour les autres.',
    notifications: 'Notifications',
    server: 'Serveur',
    networkGroup: 'Réseau',
    networkHint: 'Comment joindre ce serveur. Seuls les admins voient ceci.',
    experimental: 'Expérimental',
    experimentalHint:
      'Les applis mobiles sont encore en construction. L’appli Android n’a pas encore de version publiée, et la façon d’associer et de diffuser peut encore changer d’une version de Downtify à l’autre.',
    themeGrey: 'Gris',
    slskdOutagePause:
      'Mettre les téléchargements en pause quand slskd est indisponible',
    slskdOutagePauseHint:
      'Après ce nombre de morceaux d’affilée que slskd n’a pas pu chercher (hors ligne, ou coupé du réseau Soulseek), la file se met en pause au lieu de les prendre sur YouTube, et les canaux de notification sont prévenus. Elle reprend toute seule dès que slskd revient. 0 désactive cette option.',
    ytdlpTitle: 'yt-dlp',
    ytdlpHint:
      'Le programme qui télécharge depuis YouTube. YouTube change souvent, et un yt-dlp trop ancien fait alors échouer tous les téléchargements jusqu’à sa mise à jour.',
    ytdlpRunning: 'Utilisé : {version}',
    ytdlpFromImage: 'intégré',
    ytdlpFromUpdate: 'mis à jour',
    ytdlpLatest: 'Plus récent : {version}',
    ytdlpChecked: 'vérifié {when}',
    ytdlpAuto: 'Mettre à jour yt-dlp tout seul',
    ytdlpAutoHint:
      'Une fois par jour, Downtify cherche un yt-dlp plus récent, le télécharge depuis PyPI, le vérifie avec sa somme de contrôle publiée et le teste sur une vidéo YouTube. Seule une version qui réussit est utilisée ; la précédente est conservée.',
    ytdlpAutoRestart: 'Redémarrer quand c’est calme',
    ytdlpAutoRestartHint:
      'Un nouveau yt-dlp est chargé au démarrage de Downtify. Avec cette option, Downtify redémarre tout seul dès que rien ne se télécharge ni ne tourne.',
    ytdlpCheck: 'Vérifier maintenant',
    ytdlpChecking: 'Vérification…',
    ytdlpDownloading: 'Téléchargement…',
    ytdlpTesting: 'Test…',
    ytdlpRestart: 'Redémarrer maintenant',
    ytdlpRestarting: 'Redémarrage de Downtify…',
    ytdlpPending:
      'yt-dlp {version} est prêt et sera chargé au prochain redémarrage.',
    ytdlpPendingImage:
      'Le yt-dlp intégré sera rechargé au prochain redémarrage.',
    ytdlpUsePrevious: 'Revenir à {version}',
    ytdlpUseImage: 'Utiliser la version intégrée',
    ytdlpUseImageConfirm:
      'Revenir au yt-dlp fourni avec Downtify ? La mise à jour automatique est aussi désactivée.',
    ytdlpUpdateOut:
      'yt-dlp {version} est sorti. Activez la mise à jour automatique pour l’utiliser avant la prochaine version de Downtify.',
    ytdlpFailing:
      'Les téléchargements YouTube échouent sans cesse ({count} d’affilée). Dernière erreur : {error}',
    ytdlpBootError: 'Le yt-dlp mis à jour n’a pas pu être chargé : {error}',
    ytdlpNotify:
      'Réglages > Notifications peut vous prévenir quand les téléchargements YouTube échouent sans cesse, quand yt-dlp est mis à jour et quand les cookies sont déconnectés.',
    diskSpaceGroup: 'Espace disque',
    minFreeSpace:
      'Mettre les téléchargements en pause sous cet espace libre (Go)',
    minFreeSpaceHint:
      'Vérifié toutes les 30 secondes sur les dossiers de téléchargement et de données. Les téléchargements reprennent tout seuls dès qu’il y a 1 Go de plus. 0 désactive cette option.',
  },
  shortcuts: {
    title: 'Raccourcis clavier',
    equalizer: 'Égaliseur',
    playPause: 'Lecture / pause',
    seek: 'Avancer/reculer de 5 secondes',
    next: 'Titre suivant',
    previous: 'Titre précédent',
    volume: 'Volume',
    mute: 'Couper le son',
    shuffle: 'Aléatoire',
    repeat: 'Répéter',
    lyrics: 'Paroles',
    queue: 'À suivre',
    search: 'Recherche',
    findInPlaylist: 'Rechercher dans la playlist (sur sa page)',
    goLibrary: 'Aller à la bibliothèque',
    goQueue: 'Aller à la file',
    close: 'Fermer la lecture en cours',
    help: 'Voir les raccourcis',
  },
  auth: {
    signInTitle: 'Se connecter à Downtify',
    signInBody:
      'Connectez-vous avec votre nom d’utilisateur et votre mot de passe.',
    signInBodyOidcOnly: 'Connectez-vous avec votre fournisseur d’identité.',
    username: 'Nom d’utilisateur',
    password: 'Mot de passe',
    signIn: 'Se connecter',
    oidcSignIn: 'Continuer avec le fournisseur d’identité',
    or: 'ou',
    oidcFailed:
      'Connexion au fournisseur d’identité impossible. Veuillez réessayer.',
    wrongPassword: 'Nom d’utilisateur ou mot de passe incorrect',
    tooMany: 'Trop de tentatives. Patientez quelques minutes et réessayez.',
    forgotHint:
      'Mot de passe admin oublié ? Lancez « python main.py auth-reset » sur le serveur.',
    noticeTitle: 'Downtify a maintenant des comptes utilisateur',
    noticeBody:
      'Chacun se connecte désormais avec un nom d’utilisateur et un mot de passe, et un admin peut créer des comptes pour d’autres personnes dans Réglages → Utilisateurs. Connectez-vous avec :',
    noticeKeptPassword: 'le mot de passe défini auparavant',
    noticeChange: 'Changez ensuite le mot de passe dans Réglages → Général.',
    noticeOk: 'Compris',
  },
  companion: {
    title: 'Compagnon Spotify',
    hint: "Fait suivre aux surveillances votre propre version des mix personnels de Spotify (Daily Mix, Discover Weekly, mix d'humeur…), pas la version générique que Downtify voit sans être connecté. Le compagnon est une extension de navigateur qui les lit dans un navigateur connecté à votre compte Spotify, sur votre ordinateur ou dans un conteneur de navigateur sur votre serveur. Votre connexion Spotify reste dans ce navigateur.",
    enable: 'Lire les mix personnels avec le compagnon',
    enableHint:
      'Tant que c’est activé, les mix personnels ne sont jamais lus sans connexion : si le compagnon ne peut pas les lire, ils attendent.',
    status: 'État',
    status_off: 'Désactivé',
    status_never_connected: "En attente de l'extension",
    status_ready: 'Prêt',
    status_signed_out: 'Déconnecté de Spotify',
    status_no_player: "Pas d'onglet Spotify",
    status_other_account: 'Autre compte',
    status_away: 'Sans nouvelles',
    status_error: 'Un problème est survenu',
    signedInAs: 'Connecté en tant que {name}',
    lastSeen: 'dernier signe de vie {when}',
    counts: '{mixes} mix personnels · {due} à lire · {reads} lus aujourd’hui',
    readingNow: 'Lecture de {name}…',
    nextSlot: 'Prochain créneau : {name}, {time}',
    otherAccount:
      'Le navigateur du compagnon est connecté à {name}, pas à {expected}. Vos surveillances de mix personnels attendent que vous vous reconnectiez, ou que vous changiez ici.',
    useAccount: 'Lire pour {name} à la place',
    slots: 'Créneaux horaires',
    slotsHint:
      'Les mix ne sont lus que pendant ces créneaux, un à la fois et répartis sur le créneau. Places indique combien de mix un créneau peut lire.',
    slotName: 'Nom',
    slotNamePlaceholder: 'Créneau {n}',
    start: 'De',
    end: "Jusqu'à",
    seats: 'Places',
    days: 'Jours',
    removeSlot: 'Retirer ce créneau',
    addSlot: 'Ajouter un créneau',
    seatsUsed: 'Ouvert : {used} places sur {seats} utilisées',
    kind_daily: 'Daily Mix',
    kind_weekly: 'Discover Weekly et Release Radar',
    kind_mixes: 'Autres mix et radios',
    problemDays: 'Choisissez au moins un jour.',
    problemKinds: 'Choisissez au moins un type de mix.',
    problemTimes: 'Le début et la fin doivent différer.',
    minGap: 'Écart minimal entre deux lectures',
    minGapHint: 'Secondes (20 à 3600).',
    awayAlert: 'Me prévenir après ce silence',
    awayAlertHint:
      'Heures. Envoyé comme notification « Compagnon Spotify » (Réglages > Notifications), comme les déconnexions, les changements de compte et son retour.',
    save: 'Enregistrer',
    saved: 'Enregistré',
    download: 'Télécharger le compagnon',
    downloadHint:
      "L'extension de navigateur en ZIP, avec l'adresse de ce serveur et une nouvelle clé (listée dans Apps associées, où vous pouvez la révoquer). Gardez-la privée. Chargez le dossier décompressé dans Chrome, Brave ou Edge (Extensions > Mode développeur > Charger l'extension non empaquetée), ou dans un conteneur de navigateur sur votre serveur.",
    guide: "Guide d'installation",
    badgeYours: 'Votre version',
    badgeYoursHint:
      'Un mix Spotify fait pour un seul auditeur, lu par le compagnon Spotify dans votre version.',
    badgeHeld: 'En attente',
    badgeHeldHint:
      'Un mix Spotify fait pour un seul auditeur. Le compagnon Spotify ne peut pas le lire pour le moment, il attend donc : voir Réglages > Apps > Compagnon Spotify.',
    agent: 'Configurer avec un agent IA',
    agentHint:
      'Des instructions pour qu’un agent IA sur votre serveur (Hermes, OpenClaw, Claude Code…) installe le compagnon dans un navigateur sur place, un conteneur de navigateur ou un Chromium headless, et vérifie qu’il fonctionne. Elles contiennent un lien privé valable un jour : l’agent télécharge l’extension avec et suit son état. Vous vous connectez toujours à Spotify vous-même ; l’agent a pour consigne de ne jamais demander votre mot de passe.',
    agentAddress: 'Adresse qu’utilisera le navigateur',
    agentAddressHint:
      'Facultatif. Laissez vide pour l’adresse de cette page. Depuis un conteneur, utilisez l’adresse réseau du serveur, pas localhost.',
    agentMake: 'Créer les instructions',
    agentReady:
      'Collez ceci dans votre agent IA. Son lien fonctionne jusqu’à {time} ; gardez-le privé.',
    agentCopy: 'Copier',
    agentCopied: 'Copié',
  },
  aurral: {
    title: 'Aurral',
    hint: "Laissez Aurral télécharger de la musique via Downtify. Facultatif : rien ne change tant que vous ne l'activez pas.",
    enable: 'Laisser Aurral télécharger via Downtify',
    enableHint:
      "Le plugin Downtify d'Aurral peut alors chercher ici et récupérer des titres et des albums. Ses téléchargements vont dans un dossier à part, pas dans votre bibliothèque, et sont supprimés une fois qu'Aurral les a.",
    key: 'Clé pour Aurral',
    keyHint:
      "Collez-la dans les réglages du plugin Downtify d'Aurral, avec l'adresse de ce serveur. Elle apparaît dans Apps associées, où vous pouvez la révoquer.",
    makeKey: 'Créer une clé',
    plugin: "Le plugin d'Aurral",
    keyOnce: "Copiez-la maintenant : elle n'est plus affichée ensuite.",
    copy: 'Copier',
    copied: 'Copiée',
  },
  apps: {
    serverGroup: 'Ce serveur',
    serverGroupHint: 'Comment les apps Downtify voient ce serveur.',
    serverName: 'Nom du serveur',
    serverNameHint:
      'Affiché dans les apps et quand elles cherchent des serveurs sur votre réseau.',
    serverId: 'ID du serveur {id}',
    save: 'Enregistrer',
    saved: 'Enregistré',
    devicesGroup: 'Apps associées',
    devicesGroupHint:
      'Téléphones et autres appareils qui peuvent lire votre bibliothèque.',
    deviceCount: {
      one: '{count} app associée',
      other: '{count} apps associées',
    },
    pair: 'Associer un téléphone',
    revoke: 'Dissocier',
    revokeTitle: 'Dissocier {name} ?',
    revokeBody:
      'Il cesse de fonctionner immédiatement, jusqu’à une nouvelle association.',
    lastSeen: 'vu {when}',
    signOutEverywhere: 'Se déconnecter partout',
    signOutEverywhereButton: 'Se déconnecter partout',
    signOutEverywhereTitle: 'Se déconnecter partout ?',
    pairTitle: 'Associer un téléphone',
    pairBody:
      'Dans l’app Downtify, choisissez « Scanner le code » et pointez l’appareil photo ici.',
    qrLabel: 'Code QR d’association',
    orTypeCode: 'ou saisissez ce code',
    expiresIn: 'Expire dans {time}',
    paired: '{name} est associé',
    pairExpired: 'Ce code a expiré.',
    newCode: 'Nouveau code',
    devicesGroupAdminHint:
      'Téléphones et autres appareils qui peuvent lire la bibliothèque - ceux de tout le monde. Les applis que vous associez appartiennent à votre compte.',
    ownedBy: 'de {name}',
    signOutGroup: 'Déconnexion',
    signOutEverywhereHint:
      'Dissocie toutes vos applis et vous déconnecte de tous vos navigateurs, y compris celui-ci.',
    signOutEverywhereBody:
      'Vos applis devront être associées à nouveau, et vous devrez vous reconnecter dans chaque navigateur.',
    androidGroup: 'Downtify pour Android',
    androidHint:
      'Une appli qui parcourt et lit votre bibliothèque directement depuis ce serveur.',
    androidBody:
      'L’appli s’associe en scannant un code de cette page. Elle parcourt ensuite votre bibliothèque, la lit en qualité d’origine ou dans une qualité réduite pour les données mobiles, garde des titres sur le téléphone pour l’écoute hors ligne et les envoie vers un Chromecast. Tout ce qui est sur cette page — l’association, le nom du serveur, les applis associées — en est la partie serveur, et fonctionne déjà.',
    androidUnreleased:
      'Aucune version n’a encore été publiée : l’appli est toujours en développement, il n’y a donc rien à installer pour l’instant.',
    androidRepo: 'Voir le dépôt',
    iosGroup: 'Downtify pour iOS',
    iosHint:
      'Une application iPhone et iPad pour parcourir et écouter votre bibliothèque depuis ce serveur.',
    iosBody:
      'Connectez-vous avec votre compte ou associez l’application avec un code de cette page. Parcourez et écoutez votre bibliothèque, gardez des titres hors ligne et contrôlez la lecture depuis l’écran verrouillé.',
    iosRepo: 'Voir le dépôt',
  },
  replace: {
    menu: 'Remplacer l’audio…',
    title: 'Remplacer l’audio',
    body: 'Mauvais titre ou mauvaise version ? Choisissez la bonne. Le fichier garde son nom, ses tags, sa pochette et ses paroles, et reste dans ses playlists.',
    current: 'Actuel',
    search: 'Rechercher',
    searchHint: 'Ou collez un lien YouTube, YouTube Music ou SoundCloud.',
    searchButton: 'Rechercher',
    results: 'Versions au choix',
    none: 'Rien trouvé. Essayez d’autres mots ou collez un lien.',
    open: 'Ouvrir sur YouTube pour vérifier',
    confirm: 'Remplacer l’audio',
    running: 'Remplacement de l’audio…',
    done: 'Audio remplacé',
    failed: 'Impossible de remplacer l’audio',
    handReplaced:
      'Vous avez remplacé cet audio à la main le {date}. Les téléchargements laissent ce fichier tel quel.',
    unprotect: 'Laisser les téléchargements le remplacer',
    unprotected: 'Les téléchargements peuvent de nouveau remplacer ce fichier',
    uploading: 'Envoi du fichier…',
    fileTitle: 'Ou utilisez un fichier de votre appareil',
    fileHint:
      'Un fichier {format} est utilisé tel quel. Les autres fichiers audio (MP3, FLAC, M4A, WAV…) sont convertis en {format}.',
    fileChoose: 'Choisir un fichier…',
    fileOther: 'Choisir un autre fichier…',
    fileConverted: 'Converti en {format}',
    source: {
      'youtube-music': 'YouTube Music',
      youtube: 'YouTube',
      link: 'Lien',
    },
  },
  backup: {
    title: 'Sauvegardes',
    hint: 'Les paramètres, chaque suivi avec ses options et la liste de tous les morceaux de la bibliothèque (artiste, titre, album, provenance). Pas les fichiers audio : s’ils sont perdus, une installation restaurée sait quels morceaux elle avait et les télécharge de nouveau.',
    schedule: 'Sauvegardes automatiques',
    scheduleHint:
      'Les {keep} sauvegardes les plus récentes sont gardées. Une nouvelle est écrite et vérifiée avant que la plus ancienne soit supprimée.',
    every0: 'Désactivé',
    every24: 'Chaque jour',
    every72: 'Tous les 3 jours',
    every168: 'Chaque semaine',
    saved: 'Sauvegardes enregistrées',
    savedHint:
      'Gardées dans le dossier backups à côté de settings.json. Téléchargez-en une pour avoir une copie hors de ce serveur. Elle contient vos paramètres tels quels, mots de passe et clés d’API compris : gardez-la privée.',
    now: 'Sauvegarder maintenant',
    done: 'Sauvegarde enregistrée',
    failed: 'La dernière sauvegarde a échoué : {error}',
    none: 'Aucune sauvegarde pour l’instant.',
    counts: 'Suivis : {watches} · Morceaux : {songs} · {size}',
    download: 'Télécharger',
    restore: 'Restaurer',
    fromFile: 'Restaurer un fichier de sauvegarde',
    fromFileHint:
      'Chargez une sauvegarde de ce Downtify ou d’un autre, par exemple dans une nouvelle installation. Les suivis qui existent déjà ici ne sont pas modifiés.',
    part_settings: 'Paramètres',
    part_watches: 'Suivis',
    part_songs: 'Retélécharger les morceaux absents de la bibliothèque',
    chooseFile: 'Choisir un fichier de sauvegarde…',
    confirmTitle: 'Restaurer cette sauvegarde ?',
    confirmBody:
      'Ceci rétablit : {parts}. Vos paramètres actuels sont remplacés par ceux de la sauvegarde.',
    restored: 'Sauvegarde restaurée',
    resultSettings: 'Paramètres restaurés',
    resultWatches: '{added} suivis ajoutés, {present} déjà présents',
    resultSongs:
      '{missing} morceaux manquants, {queued} mis en file de téléchargement',
    resultNoSongs: 'Aucun morceau ne manquait',
  },
  notify: {
    title: 'Notifications',
    hint: 'Des messages sur les longues tâches et les téléchargements, envoyés à Discord, ntfy, Gotify ou un webhook. Désactivé tant que vous ne l’activez pas. Les messages sont en anglais.',
    enabled: 'Envoyer des notifications',
    enabledHint:
      'L’interrupteur principal. Chaque canal ci-dessous a aussi le sien.',
    progressEvery: 'Progression',
    progressEveryHint:
      'À quelle fréquence la progression d’une tâche en cours est mise à jour. Sur Discord, un message par tâche est modifié sur place ; les autres canaux reçoivent une ligne à chaque quart.',
    channel_discord: 'Discord',
    channel_discordHint:
      'Un webhook publie dans un salon. Un bot publie aussi et répond à des commandes comme /status.',
    channel_ntfy: 'ntfy',
    channel_ntfyHint:
      'Des notifications push vers l’app ntfy, sur ntfy.sh ou votre propre serveur.',
    channel_gotify: 'Gotify',
    channel_gotifyHint: 'Des notifications push vers votre serveur Gotify.',
    channel_webhook: 'Webhook',
    channel_webhookHint:
      'Un POST JSON vers n’importe quelle adresse. Une adresse /notify d’Apprise API fonctionne telle quelle.',
    channelOn: 'Utiliser ce canal',
    discordMode: 'Comment Downtify se connecte',
    discordModeHint:
      'Webhook : envoi seulement. Bot : envoi et réponse aux commandes ; il faut un bot du Discord Developer Portal invité sur votre serveur.',
    modeWebhook: 'Webhook (envoi seulement)',
    modeBot: 'Bot (envoi + commandes)',
    webhookUrl: 'URL du webhook',
    webhookUrlHint:
      'Discord : paramètres du salon → Intégrations → Webhooks → Copier l’URL du webhook. Gardée sur le serveur ; elle n’est plus jamais affichée.',
    botToken: 'Jeton du bot',
    botTokenHint:
      'Discord Developer Portal → votre application → Bot → Reset token. Gardé sur le serveur ; il n’est plus jamais affiché.',
    channelId: 'ID du salon',
    channelIdHint:
      'Où le bot publie et répond. Dans Discord, activez le mode développeur, puis clic droit sur le salon → Copier l’identifiant du salon.',
    commands: 'Répondre aux commandes',
    commandsHint:
      'Les commandes ne font que lire : personne dans Discord ne peut lancer, arrêter ou modifier quoi que ce soit dans Downtify.',
    allowedUsers: 'Utilisateurs autorisés',
    allowedUsersHint:
      'Les ID d’utilisateurs Discord qui peuvent utiliser les commandes, séparés par des espaces. Vide : tout le monde dans le salon.',
    botState: 'Bot',
    bot_off: 'Désactivé',
    bot_connecting: 'Connexion…',
    bot_connected: 'Connecté',
    bot_error: 'Arrêté',
    invite: 'Inviter le bot sur votre serveur',
    commandList: 'Les commandes que vous pouvez envoyer dans le salon :',
    server: 'Serveur',
    topic: 'Sujet',
    topicHint:
      'Sur un serveur public, quiconque connaît le sujet peut le lire : choisissez quelque chose de difficile à deviner.',
    accessToken: 'Jeton d’accès',
    optional: 'Facultatif.',
    appToken: 'Jeton d’application',
    appTokenHint:
      'Gotify → Apps → Create application. Gardé sur le serveur ; il n’est plus jamais affiché.',
    genericHint:
      'Gardée sur le serveur ; elle n’est plus jamais affichée. Le corps contient title, body, type, event et fields.',
    what: 'Quoi envoyer',
    whatHint:
      'Choisissez les tâches, à quels moments, et les autres événements.',
    group_tasks: 'Tâches',
    group_phases: 'Quand',
    group_events: 'Autres événements',
    task_doctor: 'Docteur',
    task_upgrade: 'Mise à niveau de la bibliothèque (pochettes, paroles, tags)',
    task_ratings: 'Notes en étoiles',
    task_wanted: 'Rattrapage des manquants',
    task_backup: 'Sauvegardes',
    phase_start: 'Démarrée',
    phase_progress: 'Progression',
    phase_finish: 'Terminée',
    phase_fail: 'Échouée',
    event_download_failed: 'Téléchargement échoué',
    event_download_done: 'Morceaux téléchargés',
    event_new_releases: 'Nouvelles sorties trouvées',
    event_watch_done: 'Téléchargements des suivis',
    event_spotify_companion:
      'Compagnon Spotify : déconnecté, autre compte, silencieux ou de retour',
    event_youtube_cookies: 'Cookies YouTube : déconnectés ou reconnectés',
    test: 'Test',
    testHint:
      'Envoie un message maintenant avec ce qui est rempli ci-dessus, enregistré ou non.',
    sendTest: 'Envoyer un test',
    testSent: 'Message de test envoyé',
    testFailed: 'Le test a échoué : {error}',
    lastError: 'Le dernier message a échoué : {error}',
    secretSaved: 'Enregistré (tapez pour remplacer)',
    remove: 'Supprimer',
    save: 'Enregistrer les notifications',
    saved: 'Notifications enregistrées',
    unsaved: 'Modifications non enregistrées',
    event_slskd_outage:
      'slskd hors de Soulseek : téléchargements en pause ou repris',
    event_ytdlp:
      'yt-dlp : téléchargements YouTube en échec ou rétablis, mis à jour, nouvelle version sortie',
    event_youtube_cookies: 'Cookies YouTube déconnectés, ou connexion demandée',
    event_watch_failing: 'Un suivi est illisible, ou fonctionne à nouveau',
    event_disk_space:
      'Disque presque plein : téléchargements en pause ou repris',
    event_spotify: 'Spotify a changé son lecteur : réparé tout seul, ou cassé',
  },
  port: {
    label: 'Port',
    hint: 'Le port sur lequel Downtify écoute. Il s’applique au démarrage du serveur, ou tout de suite avec « Enregistrer et redémarrer ».',
    locked:
      'Défini par {source} sur le serveur. Retirez-le pour choisir le port ici.',
    save: 'Enregistrer',
    saveRestart: 'Enregistrer et redémarrer',
    listening: 'À l’écoute sur le port {port}',
    nextStart: 'prochain démarrage : {port}',
    saved: 'Port {port} enregistré pour le prochain démarrage',
    invalid: 'Utilisez un port de {min} à {max}',
    dockerWarning:
      'Downtify tourne dans Docker : changez la redirection de ports vers le même port (ports: NOUVEAU:NOUVEAU) et recréez le conteneur, ou utilisez network_mode: host - sinon Downtify devient injoignable. Définir DOWNTIFY_PORT remet l’ancien port.',
    proxyWarning:
      'Vous accédez à Downtify par une autre adresse (un proxy inverse ou une redirection de ports) : dirigez-la aussi vers le nouveau port.',
    confirmTitle: 'Redémarrer sur le port {port} ?',
    confirmBody:
      'Les téléchargements en cours sont arrêtés, et chaque page et appli se reconnecte sur le nouveau port.',
    restartingTitle: 'Redémarrage sur le port {port}',
    restartingBody:
      'En attente du retour de Downtify… Cette page ouvrira la nouvelle adresse d’elle-même.',
    unreachable:
      'Downtify ne répond pas encore sur le nouveau port. Essayez la nouvelle adresse ou consultez les journaux du serveur.',
    openNew: 'Downtify redémarre. Ouvrez-le à sa nouvelle adresse :',
  },
  account: {
    title: 'Compte',
    hint: 'Qui est connecté dans ce navigateur.',
    roleAdmin: 'Admin',
    roleUser: 'Utilisateur',
    signOut: 'Se déconnecter',
    defaultPasswordWarning:
      'Vous utilisez encore le mot de passe par défaut. Changez-le ci-dessous pour que personne d’autre ne puisse se connecter à votre place.',
    username: 'Nom d’utilisateur',
    usernameHint: 'De 3 à 32 lettres, chiffres, points, tirets ou tirets bas.',
    password: 'Mot de passe',
    passwordHint: 'Au moins {count} caractères.',
    currentPassword: 'Mot de passe actuel',
    newPassword: 'Nouveau mot de passe',
    confirmPassword: 'Répétez le nouveau mot de passe',
    passwordsDiffer: 'Les nouveaux mots de passe ne correspondent pas',
    wrongCurrentPassword: 'Le mot de passe actuel est incorrect',
    passwordSaved: 'Mot de passe changé',
    saved: 'Enregistré',
    needsAdmin: 'Seul un admin peut faire cela',
    defaultPasswordTitle: 'Changez le mot de passe par défaut',
    defaultPasswordBody:
      '{name} est connecté avec le mot de passe par défaut, connu de quiconque connaît Downtify. Changez-le dans Réglages → Général.',
    later: 'Plus tard',
    changePassword: 'Changer le mot de passe',
  },
  visibility: {
    hide: 'Masquer aux utilisateurs',
    show: 'Afficher aux utilisateurs',
    hiddenShort: 'Masqué',
    hidden: {
      one: 'Masqué aux utilisateurs',
      other: '{count} éléments masqués aux utilisateurs',
    },
    shown: {
      one: 'Affiché aux utilisateurs',
      other: '{count} éléments affichés aux utilisateurs',
    },
    hiddenBy: {
      track: 'Masqué aux utilisateurs',
      album: 'Masqué aux utilisateurs avec son album',
      artist: 'Masqué aux utilisateurs avec son artiste',
    },
    title: 'Masqué aux utilisateurs',
    hint: 'Tout le monde voit tous les morceaux téléchargés. Ce que vous masquez ici disparaît pour les utilisateurs ; les admins voient toujours tout. Masquez des morceaux, albums ou artistes depuis la Bibliothèque.',
    none: 'Rien n’est masqué. Utilisez « Masquer aux utilisateurs » sur un morceau, un album ou un artiste dans la Bibliothèque.',
    group: {
      artists: 'Artistes',
      albums: 'Albums',
      tracks: 'Morceaux',
    },
  },
  users: {
    title: 'Utilisateurs',
    hint: 'Qui peut se connecter à ce serveur. Les admins peuvent tout changer ; les utilisateurs peuvent écouter, chercher, télécharger et modifier leur propre compte.',
    count: {
      one: '{count} utilisateur',
      other: '{count} utilisateurs',
    },
    add: 'Ajouter un utilisateur',
    you: 'Vous',
    edit: 'Modifier {name}',
    delete: 'Supprimer {name}',
    everyoneGroup: 'Tout le monde',
    signOutAll: 'Déconnecter tout le monde',
    signOutAllHint:
      'Dissocie toutes les applis et déconnecte tous les navigateurs, de tous les utilisateurs - vous compris.',
    signOutAllTitle: 'Déconnecter tout le monde ?',
    signOutAllBody:
      'Chaque utilisateur devra se reconnecter et associer à nouveau ses applis.',
    editTitle: 'Modifier {name}',
    addTitle: 'Ajouter un utilisateur',
    newPassword: 'Nouveau mot de passe',
    newPasswordHint:
      'Laissez vide pour garder l’actuel. Un nouveau mot de passe le déconnecte de ses navigateurs.',
    role: 'Rôle',
    roleAdminHint:
      'Tout : tous les réglages, tous les utilisateurs et le journal d’activité.',
    roleUserHint:
      'Écouter, chercher, télécharger et aimer ; dans les Réglages, seulement Général, Applis et À propos.',
    lastSignIn: 'connecté {when}',
    neverSignedIn: 'jamais connecté',
    defaultPassword: 'mot de passe par défaut',
    tracksStat: { one: '{count} morceau', other: '{count} morceaux' },
    likesStat: { one: '{count} coup de cœur', other: '{count} coups de cœur' },
    playlistsStat: { one: '{count} playlist', other: '{count} playlists' },
    trafficStat: 'entrant {down} · sortant {up}',
    usageTotal: 'Totaux',
    deleteTitle: 'Supprimer {name} ?',
    deleteBody:
      'Ses applis sont dissociées et ses navigateurs déconnectés. Ses téléchargements restent dans la bibliothèque.',
    deleteConfirm: 'Supprimer',
  },
  activity: {
    nowTitle: 'En cours de lecture',
    nowHint:
      'Ce que lit chaque navigateur et appli. Mis à jour toutes les quelques secondes.',
    nowEmpty: 'Rien n’est en lecture pour le moment.',
    paused: 'En pause',
    logTitle: 'Historique',
    logHint:
      'Ce que chacun a fait : connexions, titres écoutés, téléchargements, modifications. Conservé 90 jours.',
    filterUser: 'Utilisateur',
    filterKind: 'Quoi',
    logEmpty: 'Rien pour l’instant.',
    someone: 'Quelqu’un',
    more: 'Afficher plus',
    allUsers: 'Tous les utilisateurs',
    allKinds: 'Tout',
    kinds: {
      login: 'Connexions',
      login_failed: 'Connexions refusées',
      logout: 'Déconnexions',
      playback: 'Titres écoutés',
      download: 'Téléchargements',
      like: 'J’aime',
      unlike: 'J’aime retirés',
      delete: 'Fichiers supprimés',
      audio_replaced: 'Audios remplacés',
      album_compilation: 'Compilations marquées',
      lyrics_offset: 'Synchronisation des paroles ajustée',
      library_hidden: 'Éléments masqués aux utilisateurs',
      library_shown: 'Éléments affichés aux utilisateurs',
      device_paired: 'Applis associées',
      device_unpaired: 'Applis dissociées',
      user_created: 'Utilisateurs ajoutés',
      user_updated: 'Utilisateurs modifiés',
      user_deleted: 'Utilisateurs supprimés',
      password_changed: 'Mots de passe changés',
      settings_changed: 'Réglages modifiés',
    },
    did: {
      login: 's’est connecté',
      login_failed: 'n’a pas pu se connecter (mauvais mot de passe)',
      logout: 's’est déconnecté',
      playback: 'a écouté {what}',
      download: 'a téléchargé {what}',
      like: 'a aimé {what}',
      unlike: 'n’aime plus {what}',
      delete: 'a supprimé {what}',
      audio_replaced: 'a remplacé l’audio de {what}',
      album_compilation:
        'a changé si {what} est une compilation d’Artistes divers',
      lyrics_offset: 'a ajusté la synchronisation des paroles de {what}',
      library_hidden: 'a masqué {what} aux utilisateurs',
      library_shown: 'a affiché {what} aux utilisateurs',
      device_paired: 'a associé {what}',
      device_unpaired: 'a dissocié {what}',
      user_created: 'a ajouté l’utilisateur {what}',
      user_updated: 'a modifié l’utilisateur {what}',
      user_deleted: 'a supprimé l’utilisateur {what}',
      password_changed: 'a changé le mot de passe de {what}',
      settings_changed: 'a modifié des réglages : {what}',
    },
  },
  discover: {
    title: 'Découvrir',
    subtitle:
      'Des artistes que vous n’avez pas encore, choisis d’après votre bibliothèque et ce que vous écoutez.',
    refresh: 'Actualiser',
    hiddenButton: 'Artistes masqués ({count})',
    emptyLibraryTitle: 'Rien sur quoi s’appuyer pour l’instant',
    emptyLibraryBody:
      'Découvrir suggère des artistes d’après ceux de votre bibliothèque. Téléchargez d’abord un peu de musique.',
    findMusic: 'Trouver de la musique',
    failed: 'Impossible de charger les suggestions',
    noneTitle: 'Aucune nouvelle suggestion',
    noneBody:
      'Tous les artistes suggérés pour votre bibliothèque y sont déjà ou sont masqués. Téléchargez ou écoutez davantage pour en obtenir de nouveaux.',
    partial:
      'Certains de vos artistes n’ont pas pu être vérifiés pour le moment, la liste est donc plus courte que d’habitude. Réessayez plus tard.',
    because: 'Parce que vous aimez {names}',
    moreFor: 'Plus d’options pour {name}',
    findSongs: 'Trouver des titres',
    openDeezer: 'Ouvrir sur Deezer',
    notInterested: 'Pas intéressé',
    hidden: '{name} ne sera plus suggéré',
    undo: 'Annuler',
    actionFailed: 'Une erreur est survenue. Réessayez.',
    hiddenTitle: 'Artistes masqués',
    hiddenBody: 'Ces artistes ne sont jamais suggérés dans Découvrir.',
    hideByName: 'Masquer un artiste',
    hideByNamePlaceholder: 'Nom de l’artiste',
    hide: 'Masquer',
    unhide: 'Afficher à nouveau',
    hiddenEmpty: 'Aucun artiste masqué.',
    listensBody:
      'Un titre compte pour Découvrir une fois qu’il a été écouté à moitié (ou pendant quatre minutes).',
    clearListens: 'Effacer l’historique d’écoute',
    clearListensTitle: 'Effacer l’historique d’écoute ?',
    clearListensBody:
      'Découvrir oublie ce que vous avez écouté. Votre bibliothèque et vos titres aimés restent inchangés.',
    listensCleared: 'Historique d’écoute effacé',
    artistsTitle: 'Artistes pour vous',
    showAll: 'Tout afficher ({count})',
    showLess: 'Afficher moins',
    albumsTitle: 'Albums pour vous',
    albumsBody: 'L’album le plus connu d’artistes qui pourraient vous plaire.',
    moreAlbumsTitle: 'Plus de vos artistes',
    moreAlbumsBody:
      'Albums populaires d’artistes que vous avez déjà, pas encore dans votre bibliothèque.',
    playlistsTitle: 'Playlists pour vous',
    playlistsBody:
      'L’essentiel d’artistes que vous pourriez aimer : les playlists « 100% » de Deezer et « This Is » de Spotify.',
    onPlatform: 'Sur {name}',
    essentialsOf: 'L’essentiel de {name}',
    collectionsFailed:
      'Impossible de charger les albums et playlists pour le moment. Réessayez plus tard.',
    poweredBy:
      'Les artistes viennent des artistes similaires de Deezer ; les albums, de Deezer et Spotify ; les playlists, de chacun.',
  },
  podcasts: {
    title: 'Podcasts',
    subtitle:
      'Abonnez-vous à une émission et ses nouveaux épisodes se téléchargent seuls.',
    addTitle: 'Ajouter un podcast',
    addBody:
      "Collez l'URL d'un flux RSS, un lien d'émission ou d'épisode Spotify, ou tapez un nom pour rechercher.",
    findPlaceholder: 'Flux RSS, lien Spotify, ou le nom d’une émission',
    find: 'Rechercher',
    noResults: 'Aucune émission trouvée',
    findFailed: "Ce lien ou cette recherche n'a pas fonctionné — réessayez",
    alreadySubscribed: 'Vous êtes déjà abonné à cette émission',
    keep: 'Garder',
    retentionAll: 'Chaque nouvel épisode',
    retentionCount: {
      one: 'Dernier épisode',
      other: '{count} derniers épisodes',
    },
    subscribe: "S'abonner",
    subscribed: 'Abonné à {name}',
    emptyTitle: 'Aucun podcast pour le moment',
    emptyBody:
      'Abonnez-vous à une émission ci-dessus et ses épisodes apparaîtront ici.',
    kicker: 'Podcast',
    notFound: "Vous n'êtes plus abonné à cette émission",
    noEpisodesTitle: "Aucun épisode pour l'instant",
    noEpisodesBody: 'Downtify vérifie ce flux selon son propre calendrier.',
    download: "Télécharger l'épisode",
    downloadFailed: "L'épisode n'a pas pu être téléchargé",
    played: 'Écouté',
    markPlayed: 'Marquer comme écouté',
    markUnplayed: 'Marquer comme non écouté',
    removeDownload: 'Retirer le téléchargement',
    resumeAt: 'Reprendre à {time}',
    unsubscribe: 'Se désabonner',
    unsubscribeKeepFiles: 'Se désabonner, garder les épisodes téléchargés',
    skipBack: 'Reculer de 15 secondes',
    skipForward: 'Avancer de 30 secondes',
    playbackSpeed: 'Vitesse de lecture',
  },
  confirm: {
    stopWatchingManyTitle: {
      one: 'Arrêter {count} surveillance ?',
      other: 'Arrêter {count} surveillances ?',
    },
    deleteTrackTitle: 'Supprimer « {title} » ?',
    deleteTracksTitle: 'Supprimer {count} titres ?',
    deleteTracksBody:
      'Les fichiers sont supprimés du disque. Les playlists qui les contiennent sont mises à jour.',
    deletePlaylistTitle: 'Supprimer la playlist « {name} » ?',
    deletePlaylistBody:
      'Ses titres sont supprimés du disque — y compris ceux utilisés par d’autres playlists — ainsi que son fichier M3U.',
    deleteManualPlaylistBody:
      'La playlist est retirée. Les morceaux restent dans votre bibliothèque.',
    clearQueueTitle: 'Vider la file ?',
    clearQueueBody:
      'Les éléments en attente et terminés sont retirés de la liste. Les fichiers téléchargés restent.',
    stopWatchingTitle: 'Arrêter de surveiller « {name} » ?',
    stopWatchingBody: 'Les titres téléchargés restent dans votre bibliothèque.',
    removeEpisodeTitle: 'Retirer le téléchargement de « {name} » ?',
    removeEpisodeBody:
      "Il ne sera pas retéléchargé automatiquement — retéléchargez-le à tout moment depuis la page de l'émission.",
    unsubscribeTitle: 'Se désabonner de « {name} » ?',
    unsubscribeBody: 'Ses épisodes téléchargés sont aussi supprimés.',
    unsubscribeKeepBody:
      'Les épisodes téléchargés restent ; seul l’abonnement est supprimé.',
    removeArtistPhotoTitle: 'Retirer la photo de « {name} » ?',
    removeArtistBannerTitle: 'Retirer la bannière de « {name} » ?',
    removeArtistArtBody:
      "Cela ne supprime que le fichier image enregistré — rien d'autre n'est affecté.",
  },
  toast: {
    playingNext: { one: 'Lu ensuite', other: '{count} titres lus ensuite' },
    addedToQueue: {
      one: 'Ajouté à la file',
      other: '{count} titres ajoutés à la file',
    },
    deleted: { one: 'Titre supprimé', other: '{count} titres supprimés' },
    releasedShared: {
      one: '{count} morceau reste dans la bibliothèque partagée (quelqu’un d’autre l’a aussi téléchargé)',
      other:
        '{count} morceaux restent dans la bibliothèque partagée (d’autres les ont aussi téléchargés)',
    },
    deletePartial: {
      one: '{count} fichier n’a pas pu être supprimé',
      other: '{count} fichiers n’ont pas pu être supprimés',
    },
    deleteFailed: 'Suppression impossible',
    zipStarted: {
      one: 'Préparation du téléchargement…',
      other: 'Préparation de {count} titres en ZIP…',
    },
    zipFailed: 'Impossible de préparer le ZIP',
    queuedTracks: {
      one: '{name} ajouté à la file',
      other: '{count} titres de {name} ajoutés à la file',
    },
    queuedMissing: {
      one: '{count} titre manquant ajouté à la file',
      other: '{count} titres manquants ajoutés à la file',
    },
    playlistComplete: 'Rien ne manque — la playlist est complète',
    playlistDeleted: '« {name} » supprimée',
    csvQueued: {
      one: '{count} titre du CSV ajouté à la file',
      other: '{count} titres du CSV ajoutés à la file',
    },
    watching: 'Surveillance de {name}',
    actionFailed: 'Une erreur est survenue',
  },
  source: {
    from: 'Téléchargé depuis {source}',
  },
  doctor: {
    formatsTitle: 'Formats à convertir',
    formatsHint:
      'Des fichiers de la bibliothèque dans des formats dont tu ne veux pas, comme des FLAC d’avant tes règles de format. Chacun devient un MP3 à ta qualité de téléchargement qui reprend ses playlists, j’aime et suivis, comme une fusion de doublons.',
    formatsPick: 'Formats',
    formatsPickHint:
      'Choisis les formats à chercher. Un format sans perte (FLAC, WAV, AIFF, APE, WavPack) converti en MP3 320 sonne pareil ; un format avec perte (M4A, OGG, Opus) reconverti perd un peu.',
    formatsFind: 'Chercher les fichiers',
    formatsNone: 'Aucun fichier {formats} dans la bibliothèque.',
    formatsFound: 'Fichiers en {formats} : {count}, {size} au total.',
    formatsEstimate:
      'En MP3 {bitrate}k : environ {size}, soit environ {saved} de gagnés.',
    formatsDuplicatesFirst:
      'Fusionne d’abord les morceaux en double, pour que chaque morceau ne soit converti qu’une fois.',
    formatsLeftovers:
      '{count} autres fichiers {formats} ({size}) se trouvent dans le dossier de téléchargement de slskd. La page Bibliothèque les compte, mais ce sont des restes de slskd, pas des morceaux de la bibliothèque : la section « Restes de slskd » retire ceux que la bibliothèque a déjà.',
    formatsListLabel: 'Fichiers à convertir',
    formatsAbout: 'environ {size}',
    formatsConvert: 'Convertir en MP3 {bitrate}k ({count})',
    formatsConvertTitle: 'Convertir ces fichiers ?',
    formatsConvertBody:
      'Fichiers à convertir : {count}. Chacun devient un MP3 à {bitrate}k avec les mêmes tags, pochette et paroles, reprend ses playlists, j’aime et suivis, et l’original part {where}. Cela peut prendre du temps ; tu peux arrêter entre deux fichiers.',
    formatsConvertConfirm: 'Convertir',
    formatsConverted: 'Convertis : {count}. Gagné : {saved}.',
    formatsStopped: 'Arrêté. Laissés tels quels : {count}.',
    formatsInTrash:
      'Les originaux sont dans la corbeille musicale pendant 30 jours.',
    formatsDeleted: 'Les originaux ont été supprimés.',
    formatsFailed: 'Impossibles à convertir, laissés tels quels : {count}',
    broken: {
      title: 'Morceaux cassés',
      hint: 'Des morceaux qui ne se lisent pas : fichiers vides, ou illisibles comme audio, souvent laissés par un téléchargement interrompu en cours de route. Chacun peut être retéléchargé comme n’importe quel morceau, et le nouveau fichier reprend ses playlists, j’aime et surveillances. Trouve aussi les restes de téléchargements inachevés (.part, .ytdl, .webm).',
      find: 'Chercher les morceaux cassés',
      none: 'Aucun morceau cassé.',
      found: 'Morceaux cassés : {count}.',
      unknownNote:
        'Downtify ne sait pas de quels morceaux il s’agit (ni enregistrement, ni tags, ni nom « Artiste - Titre »), ils ne peuvent donc pas être retéléchargés : {count}.',
      reasonEmpty: 'fichier vide',
      reasonUnreadable: 'illisible comme audio',
      reasonDamaged: 'joue abîmé',
      thorough: 'Vérification approfondie : décoder chaque titre une fois',
      thoroughHint:
        'Trouve aussi les titres lisibles mais qui jouent abîmés (bien plus courts qu’annoncé ou pleins d’erreurs de décodage), comme arrive parfois le flux Premium Opus de YouTube. Lent : décoder toute une bibliothèque peut prendre des heures sur un petit serveur. Inutile à chaque fois ; lancez-la après une série de mauvais téléchargements YouTube, ou de temps en temps.',
      unknown: 'morceau inconnu',
      listLabel: 'Morceaux cassés',
      again: 'Retélécharger ({count})',
      againTitle: 'Retélécharger ces morceaux ?',
      againBody:
        'Morceaux à retélécharger : {count}. Chacun est téléchargé depuis vos sources dans votre ordre, le nouveau fichier reprend les playlists, j’aime et surveillances du fichier cassé, et le fichier cassé va {where}. Un morceau qui ne se télécharge pas garde son fichier tel quel. Cela peut prendre du temps ; vous pouvez arrêter entre deux morceaux.',
      againConfirm: 'Retélécharger',
      replaced: 'Retéléchargés : {count}.',
      stopped: 'Arrêté. Laissés tels quels : {count}.',
      failed: 'Impossible de les retélécharger, laissés tels quels : {count}',
      leftovers: 'Restes de téléchargements inachevés : {count} · {size}',
      leftoversNone: 'Aucun reste de téléchargement inachevé.',
      leftoversRemove: 'Supprimer les restes',
      leftoversTitle: 'Supprimer ces restes ?',
      leftoversBody:
        'Fichiers à supprimer définitivement : {count} ({size}). Ce sont des morceaux de téléchargements jamais terminés (.part, .ytdl, .webm…), pas des chansons.',
      leftoversConfirm: 'Supprimer',
      leftoversRemoved: 'Supprimés : {count} · {size}.',
      badge: 'À réparer : {count}',
      error: {
        missing: 'le fichier n’est plus là',
        broken_plays: 'il se lit maintenant',
        broken_unknown: 'Downtify ne sait pas de quel morceau il s’agit',
        broken_download_failed: 'aucune de vos sources ne l’avait',
      },
    },
    albums: {
      title: 'Albums incomplets',
      hint: 'Les albums dont vous n’avez que quelques morceaux, tels que les laisse l’import de playlists. Chaque album est recherché comme le fait Compléter l’album (Deezer, sinon YouTube Music), et un morceau ne compte que si vous l’avez sur cet album. Ce que trouve chaque recherche est conservé quelques semaines, donc revérifier est rapide.',
      scope: 'Albums à vérifier',
      scopeEvery: 'Tous les albums',
      scopeAtLeast: 'Au moins {count} morceaux',
      compilations: 'Inclure les compilations (Various Artists)',
      scopeHint:
        'La première vérification recherche chaque album, au rythme que Deezer autorise, donc une grande bibliothèque prend du temps ; vous pouvez l’arrêter à tout moment. Les suivantes ne recherchent que les nouveaux albums.',
      check: 'Vérifier les albums',
      checked: {
        one: '{count} album vérifié · {when}',
        other: '{count} albums vérifiés · {when}',
      },
      count: {
        incomplete: 'Incomplets : {count}',
        complete: 'Complets : {count}',
        not_found: 'Introuvables : {count}',
        failed: 'Non vérifiés : {count}',
        ignored: 'Sans intérêt : {count}',
      },
      lookups:
        'Recherchés maintenant : {looked} · Vérifications précédentes : {kept}',
      stopped: 'Arrêté. Non vérifiés : {count}.',
      failedHint:
        'Recherche impossible (Deezer n’a pas répondu et YouTube Music n’avait rien) ; revérifiez plus tard : {names}',
      capped:
        'Listés : les {count} les plus proches d’être complets. Téléchargez-en ou mettez-en de côté, puis revérifiez pour les autres.',
      none: 'Aucun album incomplet.',
      selectAll: 'Tout sélectionner ({count})',
      selectHint:
        'Cochez des albums pour télécharger ce qui leur manque, ou examinez-en un pour choisir les morceaux ou une autre édition.',
      selectAlbum: 'Sélectionner {title}',
      listLabel: 'Albums incomplets',
      owned: '{owned} sur {total}',
      missing: {
        one: '{count} manquant',
        other: '{count} manquants',
      },
      queued: {
        one: '{count} morceau en file d’attente',
        other: '{count} morceaux en file d’attente',
      },
      review: 'Examiner',
      ignore: 'Pas intéressé',
      ignoredToast: '{album} ne sera plus listé.',
      ignored: 'Sans intérêt : {count} (non listés)',
      listAgain: 'Les lister à nouveau',
      selected: {
        one: '{count} album · morceaux manquants : {songs}',
        other: '{count} albums · morceaux manquants : {songs}',
      },
      download: {
        one: 'Télécharger {count} morceau manquant',
        other: 'Télécharger {count} morceaux manquants',
      },
      downloadTitle: 'Télécharger les morceaux manquants ?',
      downloadBody:
        'Morceaux à télécharger : {songs}, depuis albums : {count}. Ils sont téléchargés depuis vos sources dans votre ordre et rejoignent leur album (et son dossier), comme le fait Compléter l’album. Les morceaux arrivés dans la bibliothèque depuis la vérification sont ignorés.',
      downloadConfirm: 'Télécharger',
      queuedToast: 'Morceaux en file d’attente : {count} (albums : {albums}).',
      skippedOwned:
        'Déjà dans la bibliothèque depuis la vérification : {count}.',
      failedAlbums: 'Non mis en file : {names}.',
      badge: '{count} incomplets',
      error: {
        albums_not_listed: 'absent de la dernière vérification',
        albums_not_in_library: 'n’est plus dans la bibliothèque',
        albums_check_again: 'revérifiez d’abord',
        albums_edition_unknown: 'cette édition est introuvable',
      },
    },
    convertError: {
      missing: 'le fichier a disparu',
      convert_failed: 'ffmpeg n’a pas pu le lire',
      convert_length: 'le MP3 n’a pas la même durée',
      convert_exists: 'un MP3 de ce nom existe déjà',
      convert_no_ffmpeg: 'ffmpeg n’est pas installé',
      convert_trash: 'la corbeille musicale ne couvre pas son dossier',
      convert_remove: 'l’original n’a pas pu être retiré, les deux sont gardés',
      convert_playing: 'il était en lecture, il a donc été laissé tel quel',
      convert_busy:
        '« Améliorer la bibliothèque » tournait, il a donc été laissé tel quel ; relance la conversion quand elle aura fini',
      convert_error:
        'un problème inattendu est survenu ; le journal du serveur a les détails',
      dedupe_missing: 'le fichier a disparu',
      dedupe_invalid: 'pas un fichier de la bibliothèque',
      dedupe_replacement_pending: 'Remplacer l’audio travaille encore dessus',
    },
    title: 'Docteur',
    intro:
      'Les nouvelles versions de Downtify corrigent les problèmes à partir de là, mais les fichiers et playlists écrits par une ancienne version restent tels quels. Le Docteur retrouve ces restes et répare ce qu’il peut prouver sûr.',
    checkup: 'Bilan de santé',
    checkupHint:
      'Examine les restes de slskd, les chansons et playlists en double et ce que montre Navidrome. Ne change rien.',
    lastCheckup: 'Dernier bilan : {when}',
    runCheckup: 'Lancer le bilan',
    stop: 'Arrêter',
    step: {
      convert: 'Conversion des fichiers…',
      convert_publish: 'Mise à jour de la bibliothèque…',
      broken_list: 'Liste des fichiers de la bibliothèque…',
      broken_read: 'Vérification de chaque morceau…',
      broken_decode: 'Décodage de chaque titre…',
      redownload: 'Retéléchargement des morceaux…',
      leftovers_clean: 'Suppression des restes…',
      albums_list: 'Lecture de la bibliothèque…',
      albums_check: 'Recherche des albums…',
      starting: 'Démarrage…',
      library: 'Lecture de la bibliothèque…',
      playlists: 'Lecture des playlists…',
      duplicates: 'Recherche de chansons en double…',
      monitor: 'Vérification des playlists suivies…',
      navidrome: 'Interrogation de Navidrome…',
      pausing: 'Attente de la fin des téléchargements en cours…',
      listing: 'Inventaire du dossier de slskd…',
      verifying: 'Comparaison de l’audio avec la bibliothèque…',
      deleting: 'Suppression…',
      navidrome_scan: 'Attente du nouveau scan de Navidrome…',
      dedupe_check: 'Vérification des copies…',
      dedupe_relink: 'Déplacement des playlists, favoris et surveillances…',
      dedupe_remove: 'Suppression des autres copies…',
      dedupe_group: 'Fusion des chansons en double…',
      dedupe_publish: 'Mise à jour de la bibliothèque…',
      merging: 'Fusion des playlists…',
    },
    slskdTitle: 'Restes de slskd',
    slskdHint:
      'Les anciennes versions laissaient chaque fichier Soulseek dans le dossier de slskd après l’avoir copié dans la bibliothèque. Seul un fichier dont l’audio est identique à une chanson de la bibliothèque peut être supprimé.',
    slskdLeftovers: 'Fichiers dans le dossier de slskd',
    slskdNotChecked: 'Lancez le bilan pour les compter.',
    slskdInPlace:
      'Les fichiers restent dans le dossier de slskd, qui fait donc partie de la bibliothèque. Rien à nettoyer.',
    slskdFound: 'Hors bibliothèque : {files} · {size}',
    slskdCheck: 'Mettre en pause et vérifier',
    slskdCheckTitle: 'Vérifier les restes de slskd ?',
    slskdCheckBody:
      'Les téléchargements sont d’abord mis en pause et ceux en cours terminés, pour que rien ne soit écrit pendant la comparaison. Rien n’est supprimé sans votre confirmation.',
    queueHeld:
      'Les téléchargements sont en pause pendant que vous décidez. Ils reprennent seuls au bout d’une heure.',
    slskdKeepResume: 'Les garder et reprendre',
    status: {
      verified: 'Identique dans la bibliothèque',
      different: 'Proche, pas identique',
      unmatched: 'Absent de la bibliothèque',
      unreadable: 'Illisible',
      recent: 'Modifié récemment',
      missing: 'Disparu',
    },
    slskdVerifiedHint:
      'Chacun a un audio identique au bit près au fichier de la bibliothèque indiqué dessous.',
    showMore: 'Afficher plus',
    slskdDelete: 'Supprimer les copies identiques ({files} · {size})',
    slskdDeleteTitle: 'Supprimer les copies identiques ?',
    slskdDeleteBody:
      'Fichiers à retirer du dossier de slskd : {files} ({size}). Chacun est revérifié juste avant : inchangé, et sa copie toujours dans la bibliothèque. Les téléchargements reprennent ensuite.',
    slskdDeleteConfirm: 'Supprimer',
    slskdCleaned: 'Supprimés : {files} · libérés : {size}',
    slskdKeptChanged:
      'Gardés car modifiés, ou leur copie de bibliothèque avait disparu : {files}',
    checkGone: 'Les fichiers ne sont plus sur le disque',
    checkQueueResumed: 'Téléchargements repris',
    checkNavidromeScan: 'Navidrome a refait un scan',
    playlistsTitle: 'Playlists en double',
    playlistsHint:
      'Deux fichiers M3U pour une playlist, par exemple un laissé là où une ancienne version l’écrivait. La fusion garde chaque chanson une fois, la pochette et un seul fichier. Les originaux sont sauvegardés avant.',
    playlistsOk: 'Chaque playlist a un seul M3U.',
    groupReason: {
      name: 'Même nom',
      songs: 'Mêmes chansons',
      manual: 'Votre choix',
      assistant: 'Choisi par l’assistant',
    },
    songsCount: 'Chansons : {count}',
    hasCover: 'A une pochette',
    keeps: 'Gardé',
    ai: {
      title: 'Assistant IA',
      hint: 'Laissez un assistant IA comme Claude passer en revue avec vous ce que le Docteur a trouvé. Dites-lui simplement ce que vous voulez : il explique chaque groupe et propose quoi faire, et c’est vous qui décidez.',
      helper: 'Assistant IA',
      offHint:
        'Désactivé. Lancez-le quand vous voulez de l’aide. Il s’arrête tout seul après 2 heures sans utilisation et au redémarrage de Downtify.',
      connected:
        'Activé · {client} est connecté · s’arrête après {minutes} min sans utilisation',
      waitingForAi:
        'Activé · en attente d’un assistant · s’arrête après {minutes} min sans utilisation',
      start: 'Lancer l’assistant IA',
      stop: 'Arrêter',
      on: 'Activé',
      waitingBadge: '{count} à examiner',
      whoTitle: 'Quelles applis IA peuvent se connecter',
      whoCode:
        'Claude Code (dans un terminal ou l’appli de bureau Claude) sur un ordinateur qui atteint ce serveur, sur votre réseau local ou via Tailscale.',
      whoDesktop:
        'Claude Desktop, via une petite passerelle (Node.js requis sur cet ordinateur).',
      whoWeb:
        'Claude sur le web ou le téléphone : seulement si ce serveur est joignable depuis Internet en HTTPS (par exemple avec Tailscale Funnel ou Cloudflare Tunnel).',
      whoChatgpt:
        'ChatGPT : nécessite son mode développeur (pas dans toutes les offres) et le même accès Internet.',
      scope:
        'Il couvre toutes les sections du Docteur : playlists en double, morceaux en double (y compris les remix et autres versions que la vérification ne regroupe pas), morceaux retéléchargés sous un nouvel identifiant Spotify, restes slskd et Navidrome. Il regarde et propose ; rien ne change tant qu’une suggestion n’est pas appliquée.',
      connectTitle: 'Connecter votre assistant',
      clientCode: 'Claude Code',
      clientDesktop: 'Claude Desktop',
      clientOther: 'Autres applis',
      codeHint:
        'Lancez ceci une fois dans un terminal, puis ouvrez Claude Code et collez le premier message ci-dessous.',
      desktopHint:
        'Ajoutez ceci à claude_desktop_config.json (Paramètres › Développeur › Modifier la configuration), enregistrez et redémarrez Claude Desktop.',
      otherHint:
        'Toute appli qui parle MCP en HTTP : donnez-lui cette adresse et cet en-tête.',
      keyHint:
        'La clé change à chaque lancement de l’assistant et ne marche plus quand vous l’arrêtez. Gardez-la pour vous : tant que l’assistant tourne, quiconque l’a peut modifier vos playlists.',
      copy: 'Copier',
      copied: 'Copié',
      copyFailed:
        'Copie impossible. Sélectionnez le texte et copiez-le à la main.',
      firstTitle: 'Premier message pour votre assistant',
      firstHint:
        'Collez ceci pour commencer, puis dites ce que vous voulez avec vos mots.',
      firstMessage:
        'Utilise les outils downtify-doctor pour m’aider à ranger ma bibliothèque Downtify. Commence par get_overview (lance une vérification si elle est ancienne), puis dis-moi simplement ce que le Docteur a trouvé dans chaque section. Avance une section à la fois : pour chaque résultat, explique ce qu’il contient, ce qui diffère et ce que tu recommandes. N’applique rien : fais des suggestions pour que je les examine dans Downtify.',
      canApply:
        'Laisser l’assistant appliquer ce que vous acceptez dans le chat',
      canApplyHint:
        'Désactivé : vous appuyez sur Appliquer ici. Activé : une fois que vous dites oui dans le chat, l’assistant peut appliquer lui-même ces suggestions. Se désactive à chaque lancement de l’assistant.',
      suggestionsTitle: 'Suggestions de l’assistant',
      none: 'Pas encore de suggestion.',
      decisionMerge: 'Fusionner',
      decisionApart: 'Playlists différentes',
      why: 'Pourquoi :',
      apply: 'Appliquer',
      dismiss: 'Écarter',
      applyAll: 'Tout appliquer ({count})',
      clear: 'Retirer les terminées',
      state: {
        queued: 'En attente',
        waiting: 'En attente de vous',
        applying: 'Application…',
        applied: 'Fait',
        failed: 'Échec',
      },
      decisionKeep: 'Garder une copie',
      decisionSongsApart: 'Morceaux différents',
      decisionClean: 'Supprimer les restes',
      decisionNavidrome: 'Ranger Navidrome',
      songsTrash:
        'Les autres copies vont dans la corbeille musicale, où elles restent récupérables 30 jours. Leurs playlists, favoris et suivis passent d’abord sur la copie gardée.',
      songsForGood:
        'La corbeille musicale est désactivée : les autres copies sont supprimées définitivement. Leurs playlists, favoris et suivis passent d’abord sur la copie gardée.',
      slskdSummary:
        '{count} fichiers · {size}, chacun avec le même son qu’un fichier de la bibliothèque',
      andMore: 'et {count} de plus',
      ndRemoved: 'Supprimée',
      ndImport:
        'Active aussi « Laisser Navidrome importer les playlists M3U », pour que Downtify cesse de créer une seconde copie.',
      lockedHint:
        'Une réparation a modifié cette section. Relancez la vérification avant de les appliquer.',
      section: {
        playlists: 'Playlists en double',
        songs: 'Morceaux en double',
        slskd: 'Restes slskd',
        navidrome: 'Navidrome',
      },
      ndKind: {
        import: 'Importée d’un M3U',
        downtify: 'Copie de Downtify',
        other: 'Autre',
      },
    },
    outOfDate: 'Périmé',
    staleHint:
      'Une réparation dans une autre section a pu changer ce qui a été trouvé ici. Vérifiez à nouveau avant de modifier quoi que ce soit ici.',
    checkAgain: 'Vérifier à nouveau',
    coverOf: 'Pochette de {name}',
    noCover: 'Pas de pochette',
    decideMerge: 'Fusionner',
    decideApart: 'Playlists différentes',
    decideHint: 'Choisissez pour chaque groupe, puis appliquez tout d’un coup.',
    kindLabel: 'Afficher',
    kindAll: 'Tous',
    applyCounts: '{merge} à fusionner · {apart} gardés à part',
    applyChanges: 'Appliquer les changements',
    clearChoices: 'Effacer les choix',
    applyTitle: 'Appliquer ces changements ?',
    applyBody:
      'Fusionner {merge} groupes et garder {apart} à part. Les M3U d’origine sont sauvegardés d’abord, et Navidrome est réanalysé une seule fois à la fin.',
    appliedMerged: '{count} groupes fusionnés.',
    appliedApart: '{count} groupes restent à part et ne seront plus listés.',
    appliedFailed: 'Fusion impossible : {names}',
    playlistsKeptApart:
      '{count} groupes marqués comme playlists différentes ne sont pas listés',
    folder: {
      title: 'Ce que contient le dossier de slskd',
      total: '{files} fichiers · {size}',
      files: '{count} fichiers',
      library: 'Chansons de la bibliothèque',
      libraryHint: 'Ce que la page de stockage compte comme chansons slskd.',
      leftover: 'Restes',
      leftoverHint:
        'Copies que la vérification slskd ci-dessus compare à la bibliothèque.',
      unlisted_audio: 'Audio que Downtify ne connaît pas',
      unlisted_audioHint:
        'Jamais importé, ou gardé après un import échoué. Absent de la bibliothèque et compté nulle part ailleurs.',
      other: 'Autres fichiers',
      otherHint: 'Pochettes, paroles et tout ce qui n’est pas une chanson.',
      otherKinds: 'Autres fichiers par type :',
      unlisted_audioList:
        'Plus gros fichiers audio que Downtify ne connaît pas',
      otherList: 'Plus gros autres fichiers',
      units:
        'Les tailles comptent 1 Go comme 1024³ octets ; certains explorateurs comptent 1000³, le même dossier peut donc y paraître plus gros.',
    },
    badge: {
      toConvert: '{count} · {size}',
      notChecked: 'Non vérifié',
      allGood: 'Tout va bien',
      toDelete: '{count} à supprimer',
      leftovers: '{size} en trop',
      off: 'Désactivé',
      unreachable: 'Injoignable',
      toFix: '{count} à corriger',
      toMerge: '{count} à fusionner',
      toReview: '{count} à examiner',
      songsFound: '{count} chansons',
    },
    mergePlan:
      'Résultat : {songs} chansons. Elles ont {overlap} % de chansons en commun.',
    mergeUnsafe:
      'Seulement {overlap} % des chansons correspondent ; ce sont peut-être des playlists différentes. Pas de fusion.',
    merge: 'Fusionner',
    mergeTitle: 'Fusionner ces playlists ?',
    mergeBody:
      '{keeper} contiendra les {songs} chansons et la pochette ; les autres fichiers sont retirés après sauvegarde.',
    merged: '{path} contient maintenant {songs} chansons.',
    checkOthersGone: 'Les autres M3U ont disparu',
    checkCover: 'La pochette est à côté',
    checkNavidromeOne:
      'Navidrome affiche cette playlist une fois (trouvées : {count})',
    backupAt: 'Sauvegarde : {path}',
    manualTitle: 'Choisir les playlists',
    manualHint:
      'Choisissez deux M3U ou plus qui devraient n’en faire qu’un. Ils ne sont fusionnés que si la plupart des chansons correspondent.',
    manualFilter: 'Filtrer les playlists',
    manualCompare: 'Comparer',
    navidromeHint:
      'Ce que Navidrome, et chaque appli connectée, affiche réellement.',
    navidromeOff: 'Navidrome n’est pas configuré.',
    navidromeDown: 'Navidrome n’a pas répondu.',
    navidromeNoAdmin:
      'Ajoutez un compte administrateur dans Réglages → Navidrome pour que le Docteur voie les playlists importées et leurs fichiers.',
    navidromeSummary: 'Playlists',
    navidromeCounts:
      'En double : {duplicates} · M3U disparu : {orphans} · Chansons manquantes : {incomplete}',
    navidromeFix: 'Corriger',
    navidromeFixTitle: 'Corriger les playlists Navidrome ?',
    navidromeFixBody:
      'Les playlists marquées « sera supprimée » sont supprimées ({count}), puis Navidrome refait un scan.',
    navidromeFixImport:
      'Downtify cesse aussi de créer sa propre copie des playlists que Navidrome importe.',
    navidromeSuggestImport:
      'Navidrome importe les M3U de Downtify (avec pochette) et Downtify crée aussi les mêmes playlists via l’API : chacune apparaît deux fois.',
    reason: {
      m3u_and_api: 'M3U importé et copie de Downtify',
      imports: 'Importée deux fois',
      api: 'Créée deux fois',
      name: 'Même nom',
      orphan: 'Son M3U a disparu',
    },
    kind: {
      import: 'Importée d’un M3U',
      downtify: 'Créée par Downtify',
      other: 'Autre',
    },
    willRemove: 'sera supprimée',
    wouldLoseSongs: 'gardée : a des chansons absentes de l’import',
    incomplete: 'Navidrome affiche {songs} des {m3u} chansons de son M3U.',
    incompleteOutside:
      'Chansons hors du dossier musique de Navidrome : {count}.',
    navidromeSongDupes: 'Chansons en double dans Navidrome',
    songDupesCounts:
      'Chansons listées plusieurs fois : {groups} · copies en trop : {extra} · dans un dossier slskd : {slskd}',
    ndRemoved: 'Playlists supprimées : {count}',
    ndRemaining: 'Restant : en double {duplicates}, M3U disparu {orphans}',
    duplicatesTitle: 'Chansons en double',
    duplicatesHint:
      'Fichiers de la bibliothèque contenant le même morceau. Écoutez chaque copie et gardez la meilleure : ses playlists, favoris et surveillances reprennent ceux des autres, rien ne manque ni n’est retéléchargé. Les copies qui sont vraiment des versions différentes peuvent toutes être gardées.',
    duplicatesExact: 'Même fichier',
    duplicatesLikely: 'Sans doute la même chanson',
    duplicatesCounts:
      'Chansons : {groups} · fichiers en trop : {files} · {size}',
    dupeKeep: 'Garder cette copie',
    dupeIn: 'Dans {playlists}',
    dupeInNone: 'Dans aucune playlist',
    dupeTags: 'Tags : {title} · {album}',
    dupeMerge: 'Garder la copie choisie',
    dupeKeepAll: 'Tout garder, elles sont différentes',
    dupeMergeTitle: 'Garder seulement cette copie ?',
    dupeMergeBody:
      '{keep} reste. Les autres copies ({count}) sont supprimées {where}. Chaque playlist, favori et surveillance qui les utilisait utilise désormais celle que vous gardez : rien n’est retéléchargé.',
    dupeToTrash: 'vers la corbeille musicale, pendant 30 jours',
    dupeForGood: 'définitivement',
    dupeMergeConfirm: 'Garder et supprimer les autres',
    dupeMerged: '{keep} gardée · copies supprimées : {count}',
    dupeMergedPlaylists: 'Playlists mises à jour : {playlists}',
    dupeCheckClean: 'Plus rien ne pointe vers les copies supprimées',
    dupeLeftovers:
      'Quelque chose pointe encore vers une copie supprimée ({where}). Relancez le bilan.',
    dupeFailed: 'Non supprimées : {files}',
    dupeKeptApart: 'Gardées comme morceaux différents : {count}',
    dupeListAgain: 'Les afficher à nouveau',
    dupeKeptAllDone:
      'Toutes gardées. Elles ne réapparaissent que si une autre copie arrive.',
    dupeSelectAll: 'Tout sélectionner ({count})',
    dupeSelectHint:
      'Fusionnez les groupes sélectionnés d’un coup. Chacun garde sa copie choisie.',
    dupeSelectGroup: 'Sélectionner {title}',
    dupeSelected: {
      one: '{count} groupe sélectionné · copies à supprimer : {copies}',
      other: '{count} groupes sélectionnés · copies à supprimer : {copies}',
    },
    dupeSelectNone: 'Tout désélectionner',
    dupeMergeMany: {
      one: 'Fusionner {count} groupe',
      other: 'Fusionner {count} groupes',
    },
    dupeMergeManyTitle: {
      one: 'Fusionner {count} groupe ?',
      other: 'Fusionner {count} groupes ?',
    },
    dupeMergeManyBody:
      'Chaque groupe garde sa copie choisie : celle que vous avez sélectionnée, ou celle proposée. Les autres copies ({copies}) sont supprimées {where}. Chaque playlist, favori et surveillance qui les utilisait utilise désormais la copie gardée : rien n’est retéléchargé.',
    dupeMergedMany:
      'Groupes fusionnés : {count} · copies supprimées : {copies}',
    dupeStopped: {
      one: 'Arrêté. {count} groupe est resté tel quel.',
      other: 'Arrêté. {count} groupes sont restés tels quels.',
    },
    dupeNotMerged: 'Non fusionnés : {count}',
    relinkedTitle: 'Retéléchargée sous un nouvel ID Spotify',
    relinkedHint:
      'Spotify remplace parfois un titre d’une playlist par la même chanson sous un autre ID. Une playlist suivie la télécharge alors à nouveau.',
    relinkedLabel: 'Même chanson, plusieurs ID',
    relinkedCounts: 'Chansons : {songs} · fichiers en trop : {extra}',
    error: {
      formats_none: 'Choisis au moins un format.',
      convert_no_ffmpeg:
        'ffmpeg n’est pas installé sur le serveur, rien ne peut être converti.',
      ai_not_running: 'L’assistant IA est désactivé. Lancez-le d’abord.',
      albums_unreachable:
        'Ni Deezer ni YouTube Music ne répondent : plusieurs albums d’affilée n’ont pas pu être recherchés. Vérifiez la connexion du serveur et réessayez.',
      doctor_busy: 'Le Docteur est déjà au travail.',
      broken_no_ffmpeg:
        'ffmpeg n’est pas installé sur le serveur, les titres ne peuvent donc pas être décodés. Lancez la vérification sans l’option approfondie.',
      rescan_first:
        'Une réparation ailleurs a modifié cette section. Vérifiez-la d’abord à nouveau.',
      m3u_twice:
        'Une playlist figure dans deux des groupes à fusionner. Relancez le bilan.',
      doctor_failed:
        'Le Docteur s’est arrêté sur une erreur. Voir le journal du serveur.',
      queue_busy:
        'Les téléchargements en cours n’ont pas fini à temps. Réessayez plus tard.',
      scan_first: 'Revérifiez d’abord les restes.',
      m3u_not_found: 'Ce M3U a disparu. Relancez le bilan.',
      m3u_manual:
        'Les playlists créées dans la Bibliothèque ne sont pas fusionnées.',
      need_two: 'Choisissez au moins deux playlists.',
      playlists_differ:
        'Trop peu de chansons correspondent ; ce sont sans doute des playlists différentes.',
      not_flagged: 'Relancez d’abord le bilan.',
      dedupe_rescan: 'La liste n’est plus à jour. Relancez le bilan.',
      dedupe_missing: 'Un des fichiers a disparu. Relancez le bilan.',
      dedupe_invalid: 'Choisissez une copie à garder.',
      dedupe_trash:
        'La corbeille musicale ne peut pas prendre une des copies (son dossier n’est pas couvert, ou elle est en lecture). Rien n’a été modifié.',
      dedupe_replacement_pending:
        'Remplacer l’audio travaille encore sur un de ces fichiers.',
      dedupe_twice:
        'Une chanson figure dans deux des groupes à fusionner. Relancez le bilan.',
      dedupe_remove:
        'Les autres copies n’ont pas pu être supprimées, toutes sont donc gardées. Leurs playlists, favoris et surveillances utilisent déjà la copie gardée.',
      doctor_not_ready: 'Downtify démarre encore. Réessayez dans un instant.',
      navidrome_off: 'Navidrome n’est pas configuré.',
    },
  },
  quota: {
    title: 'Stockage',
    used: '{used} sur {limit} utilisés',
    usedUnlimited: '{used} téléchargés',
    left: '{left} restants',
    unlimited: 'Sans limite',
    full: 'Vous n’avez plus d’espace : les nouveaux téléchargements sont refusés tant que vous n’avez pas supprimé certains de vos téléchargements ou qu’un admin ne vous en donne pas plus.',
    fullBadge: 'Plus d’espace',
    groupTitle: 'Quotas de stockage',
    groupHint:
      'Ce que chaque utilisateur peut télécharger. Les admins n’ont jamais de limite. Un titre téléchargé par deux utilisateurs compte pour les deux.',
    defaultLabel: 'Quota par défaut',
    defaultHint:
      'Pour chaque utilisateur sans quota propre. Laissez vide pour aucune limite.',
    quotaLabel: 'Quota de stockage',
    modeDefault: 'Par défaut',
    modeUnlimited: 'Illimité',
    modeCustom: 'Personnalisé',
    modeDefaultHint: 'Suit le quota par défaut ({limit}).',
    modeDefaultNone: 'Suit le défaut : sans limite.',
    modeUnlimitedHint: 'Aucune limite pour cet utilisateur.',
    modeCustomHint: 'Un quota propre, en Go.',
    adminHint: 'Les admins n’ont jamais de limite.',
    usageOf: 'quota {used} sur {limit}',
    resetUsage: 'Réinitialiser l’usage',
    resetTitle: 'Réinitialiser l’usage de {name} ?',
    resetBody:
      'Oublie les titres qu’il a téléchargés : son usage repart de zéro. Aucun fichier n’est supprimé, mais il ne peut plus supprimer ces titres en tant que celui qui les a téléchargés.',
    resetDone: 'Usage réinitialisé',
    invalid: 'Saisissez une taille en Go supérieure à 0',
  },
  lowBitrate: {
    title: 'Rapport de faible débit',
    subtitle:
      'Les fichiers sous un débit donné, et de meilleures copies sur Soulseek pour les remplacer.',
    backToUpgrade: 'Améliorer la bibliothèque',
    adminOnly: 'Seuls les administrateurs peuvent voir ceci',
    howItWorks:
      'Rien ne change tant que vous n’approuvez pas une copie. Rechercher interroge Soulseek (slskd) sans rien écrire. Remplacer télécharge la copie choisie, lui donne les tags, la pochette et les paroles de l’ancien fichier, y reporte chaque playlist, j’aime et note, et place l’ancien fichier dans la corbeille musicale, d’où vous pouvez le restaurer.',
    slskdOff:
      'Soulseek (slskd) n’est pas configuré, aucune meilleure copie ne peut donc être trouvée. Activez-le dans Paramètres → Sources.',
    trashOff:
      'La corbeille musicale est désactivée sur ce serveur. Le remplacement en a besoin, pour que chaque remplacement puisse être annulé.',
    threshold: 'Lister les fichiers',
    under: 'Sous {kbps} kbps',
    includeLossless: 'Proposer aussi du sans perte (FLAC)',
    includeLosslessHint:
      'Désactivé : seulement des copies avec perte (MP3 320 d’abord, 256 kbps et plus). S’applique à la prochaine recherche.',
    selectShown: 'Tout sélectionner (affichés)',
    findSelected: {
      one: 'Chercher de meilleures copies ({count})',
      other: 'Chercher de meilleures copies ({count})',
    },
    replaceSelected: {
      one: 'Remplacer {count} fichier',
      other: 'Remplacer {count} fichiers',
    },
    summary: {
      one: '{count} fichier sous {kbps} kbps · {size}',
      other: '{count} fichiers sous {kbps} kbps · {size}',
    },
    empty: 'Aucun fichier sous {kbps} kbps',
    emptyHint:
      'Chaque fichier avec perte de la bibliothèque est à ce débit ou au-dessus.',
    select: 'Sélectionner « {title} »',
    kbps: '{kbps} kbps',
    sources: {
      youtube: 'Depuis YouTube',
      'youtube-music': 'Depuis YouTube Music',
      soundcloud: 'Depuis SoundCloud',
      slskd: 'Depuis Soulseek',
      deemix: 'Depuis Deemix',
      folder: 'Depuis un dossier de musique',
    },
    states: {
      queued: 'En attente',
      downloading: 'Téléchargement',
      replacing: 'Remplacement',
      done: 'Remplacé',
      error: 'Échec',
    },
    searching: 'Recherche…',
    searchAgain: 'Rechercher à nouveau',
    find: 'Rechercher',
    replace: 'Remplacer',
    noneFound: 'Aucune meilleure copie sur Soulseek pour le moment.',
    candidatesFor: 'Copies de « {title} »',
    quality: '{kbps} kbps {format}',
    qualityVbr: 'VBR ~{kbps} kbps {format}',
    noBitrate: '{format}, débit non indiqué',
    best: 'Meilleure',
    peer: 'de {name}',
    queued: {
      one: '{count} dans sa file',
      other: '{count} dans sa file',
    },
    showMore: {
      one: 'Afficher {count} de plus',
      other: 'Afficher {count} de plus',
    },
    finishedTitle: 'Terminés',
    finishedHint:
      'Les anciens fichiers sont dans la corbeille musicale. Restaurez-en un pour annuler son remplacement.',
    replacedWith: '{before} → {after} kbps · désormais {file}',
    openTrash: 'Ouvrir la corbeille',
    clearFinished: 'Vider cette liste',
    confirmTitle: {
      one: 'Remplacer {count} fichier ?',
      other: 'Remplacer {count} fichiers ?',
    },
    confirmBody:
      'Chaque fichier est remplacé par la copie choisie. L’ancien fichier va dans la corbeille musicale, vous pouvez donc le restaurer.',
    refused: {
      one: '{count} fichier n’a pas été lancé : {reason}',
      other: '{count} fichiers n’ont pas été lancés : {reason}',
    },
    panelTitle: 'Rapport de faible débit',
    panelHint:
      'Listez les fichiers sous 256 kbps et remplacez-les par de meilleures copies sur Soulseek, une approbation à la fois.',
    open: 'Ouvrir le rapport',
    errors: {
      slskd_off: 'Soulseek (slskd) est désactivé ou non configuré.',
      slskd_unreachable: 'Soulseek (slskd) n’a pas répondu.',
      no_tags: 'Le fichier n’a ni titre ni artiste à rechercher.',
      search_failed: 'La recherche a échoué.',
      search_again: 'Recherchez à nouveau : ce résultat n’est plus connu.',
      missing: 'Le fichier n’est plus dans la bibliothèque.',
      already_running: 'Ce fichier est déjà en cours de remplacement.',
      trash_off: 'La corbeille musicale est désactivée.',
      trash_refused:
        'La corbeille musicale ne peut pas prendre ce fichier (il lui faut un titre, un artiste et un album, ou un ID).',
      enqueue_failed: 'Le pair a refusé le téléchargement.',
      transfer_failed: 'Le téléchargement n’est pas arrivé complet.',
      tag_mismatch: 'Le fichier téléchargé est une autre chanson.',
      unreadable: 'Le fichier téléchargé n’est pas un audio lisible.',
      length_mismatch: 'Le fichier téléchargé n’a pas la même durée.',
      not_better: 'Le fichier téléchargé n’est pas meilleur que le vôtre.',
      target_exists: 'Un fichier portant le nouveau nom existe déjà.',
      write_failed: 'La nouvelle copie n’a pas pu être écrite.',
      cancelled: 'Retiré de la file.',
      dedupe_replacement_pending:
        'Un autre remplacement de ce fichier n’est pas terminé.',
      dedupe_missing: 'Un fichier du remplacement est manquant.',
      dedupe_invalid: 'Le remplacement n’est pas valide.',
      failed: 'Une erreur s’est produite.',
    },
  },
  youtubeUpgrade: {
    title: 'Améliorer les téléchargements YouTube',
    subtitle:
      'Remplacez les morceaux venus de YouTube par des copies de vraie qualité depuis Soulseek.',
    backToUpgrade: 'Améliorer la bibliothèque',
    adminOnly: 'Seuls les administrateurs peuvent voir ceci',
    trueQualityTitle: 'Ce que YouTube donne vraiment',
    trueQuality:
      'YouTube et YouTube Music donnent un son d’environ 128–160 kbps. Downtify l’enregistre dans le format choisi, par exemple MP3 320, mais l’étiquette ne peut pas rendre ce que la source n’avait pas. Les vraies copies à 320 kbps viennent de Soulseek.',
    howItWorks:
      'Downtify trouve les morceaux venus de YouTube et vérifie le son des morceaux plus anciens sans source connue. Pour chacun, il cherche sur Soulseek (slskd). Quand une copie passe toutes les vérifications, il remplace le morceau tout seul et l’ancien fichier va dans la corbeille musicale, d’où vous pouvez le restaurer. Quand Soulseek n’a pas de copie sûre, le morceau reste la copie YouTube. Il traite un morceau à la fois, attend la fin de vos propres téléchargements et fait une pause entre les morceaux pour ne pas surcharger slskd.',
    slskdOff:
      'Soulseek (slskd) n’est pas configuré, rien ne peut donc être amélioré. Activez-le dans Paramètres → Sources audio.',
    trashOff:
      'La corbeille musicale est désactivée sur ce serveur. L’amélioration en a besoin, pour que chaque remplacement puisse être annulé.',
    analysisOff:
      'Ce serveur ne peut pas vérifier le son des fichiers (ffmpeg manque) : seuls les morceaux dont Downtify sait qu’ils viennent de YouTube sont améliorés.',
    start: 'Démarrer',
    stop: 'Arrêter',
    stopping:
      'Arrêt en cours. Un morceau encore en téléchargement attend la prochaine exécution.',
    nightly: 'Continuer chaque nuit',
    nightlyHint:
      'Chaque nuit à 3:00, traite jusqu’à 200 des morceaux restants.',
    running: 'En cours…',
    idle: 'À l’arrêt',
    current: 'En ce moment : {file}',
    waitingForDownloads: 'En attente de la fin de vos téléchargements',
    queuePaused: 'En attente : votre file de téléchargement est en pause',
    openQueue: 'Ouvrir la file',
    analysing:
      'Vérification des morceaux sans source connue : {done} sur {total}',
    confirmTitle: 'Démarrer l’amélioration ?',
    confirmBody:
      'Les morceaux sont remplacés sans demander quand une copie passe toutes les vérifications. Chaque ancien fichier va dans la corbeille musicale, vous pouvez donc le restaurer.',
    counts: {
      found: 'Trouvés',
      waiting: 'En attente',
      upgraded: 'Améliorés',
      failed: 'Laissés en copie YouTube',
      fine: 'Déjà bons',
      missing: 'Plus dans la bibliothèque',
    },
    empty: 'Rien de trouvé pour l’instant',
    emptyHint:
      'Appuyez sur Démarrer : Downtify parcourt d’abord la bibliothèque, puis commence à améliorer.',
    stopped: {
      unreachable:
        'Arrêté : Downtify n’a pas pu joindre slskd. Vérifiez qu’il tourne, puis appuyez sur Démarrer.',
      offline:
        'Arrêté : slskd n’est pas connecté au réseau Soulseek. Il se reconnecte tout seul ; appuyez de nouveau sur Démarrer plus tard.',
      not_configured:
        'Arrêté : slskd n’est pas configuré. Remplissez-le dans Paramètres → Sources audio, puis appuyez sur Démarrer.',
    },
    failedTitle: 'Laissés en copie YouTube',
    failedHint:
      'Soulseek n’avait aucune copie assez bonne ou assez sûre pour ces morceaux : ils restent donc des copies YouTube. Ils ne sont pas retentés d’eux-mêmes : appuyez sur Réessayer quand vous voulez chercher à nouveau. Regroupés par raison, avec ce qui peut aider.',
    tryAgain: 'Réessayer',
    tryAgainAll: 'Tout réessayer',
    noRetry:
      'Tout réessayer ignore cette raison : un nouvel essai seul n’aidera pas.',
    retried: {
      one: '{count} morceau sera retenté au prochain passage.',
      other: '{count} morceaux seront retentés au prochain passage.',
    },
    songs: {
      one: '{count} morceau',
      other: '{count} morceaux',
    },
    showSongs: 'Afficher les morceaux',
    hideSongs: 'Masquer les morceaux',
    upgradedTitle: 'Améliorés récemment',
    upgradedHint:
      'Les anciens fichiers sont dans la corbeille musicale. Restaurez-en un pour annuler son amélioration.',
    nowFile: 'maintenant {file}',
    openTrash: 'Ouvrir la corbeille',
    panelTitle: 'Améliorer les téléchargements YouTube',
    panelHint:
      'Les morceaux de YouTube font en réalité environ 128–160 kbps, même enregistrés en MP3 320. Remplacez-les automatiquement par de vraies copies depuis Soulseek.',
    open: 'Ouvrir',
    queueTitle: 'Amélioration des téléchargements YouTube',
    queueLeft: '{left} sur {total} restants',
    queueNightly: 'L’amélioration YouTube tourne chaque nuit à 3:00',
    reasons: {
      no_results: 'Personne ne le partageait',
      no_match: 'Aucune copie ne correspondait',
      weak_match: 'Correspondances faibles seulement',
      low_confidence: 'Correspondance pas assez proche',
      quality_filtered: 'Aucune copie assez bonne',
      not_better: 'Aucune copie meilleure que la vôtre',
      search_failed: 'La recherche n’a pas marché',
      no_tags: 'Pas de titre ni d’artiste',
      transfer_failed: 'Le téléchargement n’a pas abouti',
      tag_mismatch: 'Mauvais morceau dans la copie',
      length_mismatch: 'Durée différente',
      unreadable: 'Audio illisible',
      copy_is_transcode: 'La copie était aussi de faible qualité',
      trash_off: 'Corbeille musicale désactivée',
      trash_refused: 'La corbeille musicale l’a refusé',
      merge_refused: 'Playlists et j’aime non déplacés',
      target_exists: 'Le nouveau nom était déjà pris',
      write_failed: 'La copie n’a pas pu être écrite',
      dedupe_missing: 'Un fichier a disparu',
      dedupe_invalid: 'Le remplacement n’était pas valide',
      dedupe_replacement_pending: 'Un autre remplacement était en cours',
      failed: 'Un problème est survenu',
    },
    hints: {
      no_results:
        'Personne sur Soulseek ne partageait ce morceau lors de la recherche. Les morceaux rares n’y sont souvent pas, et un nouvel essai plus tard peut les trouver. Un Délai total plus long (Paramètres → Sources audio → Réglage fin de la qualité et de la correspondance) laisse plus de temps aux recherches.',
      no_match:
        'Des copies sont revenues, mais aucune ne correspondait d’assez près au titre, à l’artiste et à la durée. Vérifiez les tags du morceau dans la bibliothèque ; aucun paramètre ne change cela. Les copies qui sont une autre version (mix, edit, live, remix…) sont écartées exprès, pour qu’une mauvaise version ne remplace jamais votre morceau.',
      weak_match:
        'Seules des copies mal nommées ont été trouvées (par exemple sans artiste dans le nom du fichier) : le morceau a donc été laissé tel quel plutôt que de risquer une mauvaise version. Un nouvel essai plus tard trouvera peut-être une copie mieux nommée.',
      low_confidence:
        'Une copie proche est apparue, mais elle ne correspondait pas assez pour être sûre (ce pourrait être un remix ou une version live). Aucun paramètre ne change cela ; un nouvel essai plus tard trouvera peut-être une copie mieux nommée.',
      quality_filtered:
        'Des copies correspondantes ont été trouvées, mais aucune n’était un fichier avec perte de 256 kbps ou plus hors des Formats à éviter (Paramètres → Téléchargements et fichiers). Les copies sans perte (FLAC) ne sont pas utilisées ici.',
      not_better:
        'Aucune copie trouvée n’était meilleure que la vraie qualité de votre morceau. Changer les paramètres n’aidera pas.',
      search_failed:
        'slskd n’a pas lancé la recherche, ou elle a manqué de temps, souvent pendant que slskd se connecte encore à Soulseek. Réessayez ; un Délai total plus long (Paramètres → Sources audio → Réglage fin de la qualité et de la correspondance) peut aider.',
      no_tags:
        'Le morceau n’a ni titre ni artiste à chercher. Ajoutez-les au fichier, puis appuyez sur Réessayer pour ce groupe. Changer les paramètres n’aidera pas.',
      transfer_failed:
        'L’autre utilisateur a refusé le téléchargement, ou il n’est pas arrivé complet (les gens se déconnectent, les files sont longues). Réessayez plus tard ; un Délai total ou un Délai en file plus long (Paramètres → Sources audio → Réglage fin de la qualité et de la correspondance) peut aider.',
      tag_mismatch:
        'Les tags de la copie téléchargée nommaient un autre morceau, elle n’a donc pas été utilisée. Réessayer choisira peut-être une autre copie.',
      length_mismatch:
        'La copie téléchargée n’avait pas la même durée que votre morceau (souvent une autre version), elle n’a donc pas été utilisée. Réessayer choisira peut-être une autre copie.',
      unreadable:
        'La copie téléchargée n’était pas un audio lisible. Réessayer choisira peut-être une autre copie.',
      copy_is_transcode:
        'La copie annonçait 320 kbps, mais son son montrait qu’elle venait aussi d’un audio de faible qualité, elle n’a donc pas été utilisée. Réessayer en trouvera peut-être une vraie.',
      trash_off:
        'La corbeille musicale était désactivée. Activez-la sur le serveur, puis appuyez sur Réessayer.',
      trash_refused:
        'La corbeille musicale ne peut pas prendre ce morceau : il lui faut un titre, un artiste et un album, ou un ID. Corrigez les tags, puis appuyez sur Réessayer.',
      merge_refused:
        'Le déplacement des playlists, j’aime et notes vers la nouvelle copie a échoué, votre fichier a donc été gardé. Appuyez sur Réessayer ; si cela se répète, lancez le Docteur.',
      target_exists:
        'Un fichier portant le nom de la nouvelle copie existait déjà, votre fichier a donc été gardé. Déplacez ce fichier, puis appuyez sur Réessayer.',
      write_failed:
        'La nouvelle copie n’a pas pu être écrite (le disque est peut-être plein, ou le dossier en lecture seule). Vérifiez le dossier de musique, puis appuyez sur Réessayer.',
      dedupe_missing:
        'L’un des fichiers avait disparu au moment du remplacement. Appuyez sur Réessayer.',
      dedupe_invalid:
        'Le remplacement n’était pas valide. Appuyez sur Réessayer.',
      dedupe_replacement_pending:
        'Un autre remplacement de ce morceau n’était pas terminé. Appuyez sur Réessayer une fois qu’il l’est.',
      failed:
        'Un problème inattendu est survenu. Appuyez sur Réessayer ; le journal du serveur donne les détails.',
    },
    errors: {
      slskd_off:
        'Soulseek (slskd) est désactivé ou non configuré. Activez-le dans Paramètres → Sources audio.',
      trash_off: 'La corbeille musicale est désactivée sur ce serveur.',
      library_only:
        'Le mode bibliothèque seule est actif, rien ne peut donc être téléchargé.',
      not_ready: 'Downtify démarre encore. Réessayez dans un instant.',
      failed: 'Un problème est survenu.',
    },
  },
}
