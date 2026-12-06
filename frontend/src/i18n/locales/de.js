export default {
  artistSuggestions: {
    title: 'Künstler zum Folgen',
    listening: 'Nach deinem Hörverlauf',
    library: 'Nach deiner Bibliothek',
    listeningHelp:
      'Die Künstler, die du am meisten hörst. Neue Wiedergaben zählen mehr: Das Gewicht einer Wiedergabe halbiert sich alle {days} Tage.',
    libraryHelp:
      'Die Künstler mit den meisten Titeln, dann Alben, in deiner Bibliothek.',
    listens: { one: '{count} Wiedergabe', other: '{count} Wiedergaben' },
    tracks: { one: '{count} Titel', other: '{count} Titel' },
    albums: { one: '{count} Album', other: '{count} Alben' },
    follow: 'Folgen',
    more: 'Mehr anzeigen',
    loading: 'Vorschläge werden geladen…',
    empty: 'Gerade gibt es keine weiteren Künstler vorzuschlagen.',
    failed: 'Die Vorschläge konnten nicht geladen werden.',
    retry: 'Erneut versuchen',
    choose: 'Welcher Künstler ist {name}?',
    chooseHelp:
      'Mehrere Künstler auf YouTube Music könnten {name} sein. Vergleiche die Fotos oder öffne ihre Profile und folge dem richtigen.',
    notFound:
      'Auf YouTube Music wurde kein Künstler namens {name} gefunden. Füge stattdessen den Link des Künstlers ein.',
    lookupFailed:
      'Die Künstlersuche ist nicht verfügbar. Du kannst trotzdem einen Link einfügen.',
    followProfile: 'Diesem Künstler folgen',
    inspect: 'Auf YouTube Music öffnen',
    manual: 'Link einfügen',
    cancel: 'Abbrechen',
  },
  trash: {
    title: 'Papierkorb',
    subtitle:
      'Aus der Bibliothek genommene Titel, nach dem Verschieben {days} Tage aufbewahrt. Bis dahin kannst du sie wiederherstellen.',
    adminOnly: 'Nur für Admins sichtbar',
    adminOnlyHint:
      'Bitte einen Admin dieses Servers, einen Titel wiederherzustellen.',
    off: 'Der Papierkorb ist aus',
    offHint:
      'Auf diesem Server werden Titel endgültig gelöscht. Der Papierkorb wird in der Serverkonfiguration eingeschaltet (DOWNTIFY_TRASH).',
    inTrash: 'Im Papierkorb',
    exclusions: 'Von Downloads ausgeschlossen',
    search: 'Papierkorb durchsuchen',
    restoreSelected: {
      one: '{count} Titel wiederherstellen',
      other: '{count} Titel wiederherstellen',
    },
    summary: {
      one: '{count} Titel · {size}',
      other: '{count} Titel · {size}',
    },
    empty: 'Der Papierkorb ist leer',
    emptyHint:
      'Titel, die du aus der Bibliothek in den Papierkorb verschiebst, erscheinen hier, bis sie ablaufen.',
    noMatch: 'Nichts im Papierkorb passt',
    select: '„{title}“ auswählen',
    keptUntil: 'Aufbewahrt bis {date}',
    restore: 'Wiederherstellen',
    retry: 'Erneut versuchen',
    previous: 'Zurück',
    next: 'Weiter',
    exclusionsHint:
      'Titel, deren Zeit im Papierkorb abgelaufen ist. Automatische Downloads (Playlist-Überwachung, Beobachtungen) überspringen sie weiter, bis du sie wieder erlaubst.',
    exclusionsEmpty: 'Nichts ist von Downloads ausgeschlossen',
    allowDownload: 'Downloads erlauben',
    allowTitle: '„{title}“ wieder herunterladen lassen?',
    allowBody:
      'Automatische Downloads können ihn wieder holen. Jetzt wird nichts heruntergeladen.',
    move: 'In den Papierkorb',
    preparing: 'Dateien werden geprüft…',
    confirmTitle: {
      one: '{count} Titel in den Papierkorb verschieben?',
      other: '{count} Titel in den Papierkorb verschieben?',
    },
    confirmBody:
      'Nur diese Dateien werden verschoben, mit ihren Songtext-Dateien. Sie verschwinden für alle aus der Bibliothek und lassen sich {days} Tage lang wiederherstellen. Ihre Playlists und Likes kommen mit ihnen zurück, und automatische Downloads überspringen sie so lange.',
    confirmMore: {
      one: 'und {count} weiterer',
      other: 'und {count} weitere',
    },
    pending: {
      one: '{count} Titel wird in den Papierkorb verschoben',
      other: '{count} Titel werden in den Papierkorb verschoben',
    },
    downloadBlocked: 'Im Musik-Papierkorb: Ein Admin muss ihn wieder erlauben.',
    states: {
      preview: 'Wartet auf Bestätigung',
      pending: 'Wartet aufs Verschieben',
      moving: 'Wird verschoben',
      trashed: 'Im Papierkorb',
      restore_pending: 'Wartet aufs Wiederherstellen',
      restoring: 'Wird wiederhergestellt',
      restored: 'Wiederhergestellt',
      purging: 'Läuft ab',
      purged: 'Abgelaufen',
      error: 'Angehalten — Dateien behalten',
    },
    errors: {
      unavailable:
        'Der Papierkorb ist gerade nicht verfügbar. Nichts wurde verschoben.',
      admin_required: 'Nur ein Admin kann den Papierkorb benutzen.',
      admin_access_revoked: 'Das anfragende Konto ist kein Admin mehr.',
      atomic_move_unsupported:
        'Dieser Speicher kann Dateien nicht sicher verschieben. Nichts wurde verschoben.',
      confirmation_expired:
        'Die Prüfung ist abgelaufen. Wähle die Titel erneut.',
      confirmation_invalid:
        'Diese Bestätigung gehört nicht zu deinem Konto oder deiner Auswahl.',
      file_changed:
        'Die Datei hat sich nach der Prüfung geändert. Sie blieb, wo sie war; wähle sie erneut.',
      file_changed_during_move:
        'Die Datei hat sich beim Verschieben geändert. Sie bleibt zur Prüfung im Papierkorb.',
      file_missing:
        'Eine Datei fehlt. Prüfe den Speicher und versuch es erneut.',
      filesystem_unavailable:
        'Der Speicher ist nicht verfügbar. Prüfe ihn und versuch es erneut.',
      identity_uncertain:
        'Die Tags dieses Titels reichen nicht, um ihn von automatischen Downloads auszuschließen. Nichts wurde verschoben.',
      invalid_path:
        'Diese Datei liegt außerhalb der Ordner, die der Papierkorb abdeckt.',
      invalid_selection: 'Wähle zwischen 1 und 200 Titeln.',
      item_not_found: 'Dieser Titel ist nicht mehr in der Bibliothek.',
      library_task_active:
        'Die Bibliotheksverbesserung läuft. Warte oder pausiere sie zuerst.',
      nas_marker_changed:
        'Der Speicher ist nicht der, den der Papierkorb erwartet. Nichts wurde verschoben.',
      nas_marker_missing:
        'Der erwartete Speicher ist nicht eingehängt. Nichts wurde verschoben.',
      operation_already_pending: 'Dieser Titel ist schon unterwegs.',
      operation_in_progress:
        'Das Verschieben läuft noch. Warte, bevor du wiederherstellst.',
      operation_not_complete: 'Warte, bis der aktuelle Schritt fertig ist.',
      preview_busy: 'Eine andere Prüfung läuft. Warte, bis sie fertig ist.',
      preview_unavailable:
        'Die Prüfung wurde unterbrochen. Wähle die Titel erneut.',
      restore_collision:
        'Dort liegt schon eine andere Datei. Nichts wurde überschrieben; der Titel bleibt im Papierkorb.',
      retention_expired: 'Seine Zeit im Papierkorb ist abgelaufen.',
      root_unavailable: 'Der Musikordner ist nicht verfügbar.',
      track_is_playing:
        'Jemand spielt diesen Titel gerade. Pausiere ihn zuerst.',
      trash_file_changed:
        'Die Kopie im Papierkorb hat sich geändert. Sie wird nicht gelöscht.',
      trash_file_missing: 'Eine Datei im Papierkorb fehlt.',
      trash_ignore_invalid:
        'Die .ignore-Datei des Papierkorbordners ist nicht leer. Nichts wurde verschoben.',
      trash_not_configured: 'Der Papierkorb ist auf diesem Server aus.',
      trash_permissions_unsafe:
        'Andere können den Papierkorbordner lesen. Prüfe seine Berechtigungen.',
      unsafe_symlink:
        'Der Pfad enthält einen symbolischen Link und wird daher nicht angefasst.',
      unsupported_collection:
        'Der Ordner dieses Titels wird vom Papierkorb nicht abgedeckt.',
      unsupported_lyrics_location:
        'Der Songtext-Ordner wird vom Papierkorb nicht abgedeckt. Nichts wurde verschoben.',
    },
  },
  downloadPolicy: {
    block: 'Stop downloading',
    blocked: 'Downloads suspended for this track.',
    confirm: 'Suspend downloads for this track?',
    confirmHelp:
      'New attempts will be blocked. A shared transfer already started may finish. Existing files will not be deleted.',
    exclusions: 'Suspended tracks',
    empty: 'No suspended tracks.',
    resume: 'Allow again',
    timeout: 'Attempt time limit reached',
    manual: 'Suspended manually',
    error: 'Could not change the suspension.',
    alreadyActive: 'An attempt for this track is already in progress.',
    budget: 'Cumulative attempt limit',
    budgetHelp:
      'Automatically suspend a track after this cumulative attempt time. Time between attempts is excluded. 0 disables the limit.',
  },
  playlistNames: { restore: 'Restore source name' },
  libraryOnly: {
    title: 'Library-only mode',
    active: 'Only music in your server library is available.',
    enable: 'Use only the library',
    hint: 'Search and similar tracks use your library. External music, previews, downloads and automatic watches are disabled.',
    serverHint:
      'Applies to all accounts, browsers and Android clients. Wait for external work to finish before enabling it. The phone still needs access to the server unless tracks are downloaded.',
    empty: 'No matching tracks in the accessible library.',
    similar:
      'Similar tracks from saved library tags. No external provider is contacted.',
  },
  playlistFavorites: {
    title: 'Lieblingsplaylists',
    add: 'Playlist zu Favoriten hinzufügen',
    remove: 'Playlist aus Favoriten entfernen',
  },
  savedLinks: {
    title: 'Gespeicherte Links',
    hint: 'Playlists und Alben, die du über ihren Link gespeichert hast. Sie öffnen sich live: Songs aus deiner Bibliothek spielen von dort, der Rest wird gestreamt. Nichts wird heruntergeladen.',
    save: 'Speichern',
    saved: 'Gespeichert',
    saveHint:
      'Diese Seite unter Bibliothek → Playlists behalten, um sie später zu streamen. Nichts wird heruntergeladen.',
    unsaveHint: 'Aus deinen gespeicherten Links entfernen',
    added: '„{name}“ in deiner Bibliothek gespeichert',
    removed: '„{name}“ aus deinen gespeicherten Links entfernt',
    open: 'Bibliothek öffnen',
    remove: 'Entfernen',
  },
  normalization: {
    level: 'Lautstärke',
    levelNormal: 'Normal',
    levelLouder: 'Lauter',
    levelMaximum: 'Maximum',
    levelHint:
      'Die Lautstärke steigt innerhalb der gemessenen Grenzen jedes Titels. Die Dateien bleiben unverändert.',
    title: 'Lautstärkenormalisierung',
    hint: 'Alle Songs in ähnlicher Lautstärke abspielen, ohne deine Audiodateien zu verändern.',
    enable: 'Wiedergabelautstärke normalisieren',
    enableHint:
      'Nutzt die gemessene Lautheit jedes Songs, verstärkt um höchstens 12 dB und verhindert übersteuerte Spitzen. Noch nicht gemessene Songs spielen in ihrer ursprünglichen Lautstärke.',
    analysisHint:
      'Die Analyse liest jeden Song einmal im Hintergrund; spätere Durchläufe messen nur neue oder geänderte Dateien. Sie startet nie von selbst, auch nicht nach einem Neustart.',
    progress: '{done} / {total} analysiert · {failed} fehlgeschlagen',
    analyze: 'Bibliothek analysieren',
    pause: 'Analyse pausieren',
    resume: 'Analyse fortsetzen',
    pausing: 'Die aktuellen Dateien werden vor der Pause fertig analysiert…',
    states: {
      ready: 'Gemessene Lautstärke auf den aktuellen Song angewendet.',
      silent: 'Stiller Song: ursprüngliche Lautstärke beibehalten.',
      unanalysed:
        'Dieser Song ist noch nicht gemessen: ursprüngliche Lautstärke beibehalten.',
      unavailable:
        'Normalisierung nicht verfügbar: ursprüngliche Lautstärke beibehalten.',
    },
  },
  externalPlaylistImport: {
    open: 'Import folder playlists',
    title: 'Playlists in your music folders',
    hint: 'Select the playlists to add, up to 50 at a time. Only available tracks are referenced. Source files and audio are never changed.',
    loading: 'Looking for playlist files…',
    empty: 'No M3U or M3U8 playlist files found in the added folders.',
    counts:
      '{count} available · {missing} unavailable · {duplicates} repeated entries',
    existing: 'Already added as {name}',
    preview: 'Preview the first 30 tracks',
    truncated: 'The scan reached its limit; this list is incomplete.',
    add: 'Add selected playlists ({count})',
    result:
      '{added} added · {existing} already present · {failed} need a new preview or could not be imported',
  },
  collaboration: {
    canEdit: 'Darf Titel hinzufügen und entfernen',
    copyHint:
      'Diese Playlist folgt ihrer Quelle, daher können andere ihre Titel nicht bearbeiten. Teile stattdessen eine bearbeitbare Kopie: Sie bleibt deine, und das Original folgt weiter seiner Quelle.',
    copy: 'Bearbeitbare Kopie teilen',
    byEditor: 'von {owner} · du kannst Titel hinzufügen und entfernen',
  },
  language: {
    name: 'Deutsch',
  },
  buy: {
    menu: 'Künstler unterstützen',
    title: 'Künstler unterstützen',
    body: 'Kaufe die Musik oder besuche die eigene Website des Künstlers.',
    inStore: 'Im Shop öffnen',
    search: 'Nach „{query}“ suchen',
    website: 'Offizielle Website',
    failed: 'Die Shops konnten nicht abgefragt werden.',
    note: 'Bandcamp gibt den Großteil jedes Verkaufs an den Künstler weiter. Das sind einfache Links: Downtify verkauft nichts und verdient nichts daran.',
  },
  playlistSearch: {
    placeholder: 'In dieser Playlist suchen',
    all: 'Alle',
    missing: 'Fehlend',
    failed: 'Fehlgeschlagen',
    notInNavidrome: 'Nicht in Navidrome',
    fromFolders: 'Deine Ordner',
    unknownSource: 'Unbekannte Quelle',
    showing: '{count} von {total}',
    noMatch: 'Keine Treffer',
    noMatchHint: 'Versuche andere Wörter oder einen anderen Filter.',
  },
  whatsNew: {
    title: 'Neu in Downtify {version}',
    intro: 'Downtify wurde auf {version} aktualisiert. Das hat sich geändert:',
    noHighlights:
      'Downtify wurde auf {version} aktualisiert. Die vollständige Liste der Änderungen steht auf GitHub.',
    changelog: 'Vollständiges Änderungsprotokoll',
    gotIt: 'Verstanden',
    star: 'Gefällt dir Downtify? Gib ihm einen Stern auf GitHub',
    reopen: 'Neuigkeiten',
    reopenHint:
      'Die Highlights dieser Version und ein Link zum vollständigen Änderungsprotokoll.',
  },
  common: {
    cancel: 'Abbrechen',
    confirm: 'Bestätigen',
    close: 'Schließen',
    delete: 'Löschen',
    refresh: 'Aktualisieren',
    retry: 'Erneut versuchen',
    clear: 'Leeren',
    more: 'Mehr',
    seeAll: 'Alle sehen',
    show: 'Zeigen',
    hide: 'Verstecken',
    undo: 'Rückgängig',
    unknownArtist: 'Unbekannter Künstler',
    tracks: { one: '{count} Titel', other: '{count} Titel' },
    albums: { one: '{count} Album', other: '{count} Alben' },
    artists: { one: '{count} Künstler', other: '{count} Künstler' },
    lengthMinutes: '{minutes} Min.',
    lengthHours: '{hours} Std. {minutes} Min.',
  },
  nav: {
    main: 'Hauptmenü',
    home: 'Startseite',
    search: 'Suche',
    library: 'Bibliothek',
    queue: 'Warteschlange',
    monitor: 'Überwachung',
    discover: 'Entdecken',
    stats: 'Statistik',
    podcasts: 'Podcasts',
    charts: 'Charts',
    similar: 'Ähnliche Titel',
    settings: 'Einstellungen',
    more: 'Mehr',
    playlists: 'Playlists',
    back: 'Zurück',
    forward: 'Vorwärts',
    collapse: 'Seitenleiste einklappen',
    expand: 'Seitenleiste ausklappen',
    updateAvailable: 'Update {version} verfügbar',
    signOut: 'Abmelden',
    signOutAs: 'Als {name} abmelden',
  },
  actions: {
    play: 'Abspielen',
    playAll: 'Alle abspielen',
    playItem: '{name} abspielen',
    playPreview: 'Vorschau von {name} abspielen',
    pausePreview: 'Vorschau von {name} pausieren',
    previewLabel: 'Vorschau',
    noPreview: 'Keine Vorschau gefunden für {name}',
    shuffle: 'Zufallswiedergabe',
    playNext: 'Als nächstes abspielen',
    addToQueue: 'Zur Warteschlange hinzufügen',
    addToPlaylist: 'Zu Playlist hinzufügen',
    goToAlbum: 'Zum Album',
    goToArtist: 'Zum Künstler',
    download: 'Herunterladen',
    downloadItem: '{name} herunterladen',
    delete: 'Aus Bibliothek löschen',
  },
  home: {
    greetingMorning: 'Guten Morgen',
    greetingAfternoon: 'Guten Tag',
    greetingEvening: 'Guten Abend',
    greetingNight: 'Noch wach?',
    lead: 'Füge einen Link ein, um etwas herunterzuladen, oder suche nach etwas Neuem.',
    inputLabel: 'Link oder Suche',
    inputPlaceholder:
      'Spotify- oder YouTube-Music-Link oder Künstler, Album, Titel …',
    getIt: 'Los geht’s',
    hintSpotify: 'Titel, Alben, Playlists und Künstler',
    hintYoutube: 'YouTube-Music-Titel, Alben, Playlists und Künstler',
    hintDeezer: 'Deezer-Titel, Alben, Playlists und Künstler',
    hintSoundcloud: 'SoundCloud-Titel',
    hintCsv: 'CSV importieren (Soundiiz, Exportify …)',
    downloading: 'Wird heruntergeladen',
    waiting: {
      one: 'Noch {count} Element',
      other: 'Noch {count} Elemente',
    },
    openQueue: 'Warteschlange öffnen',
    yourLibrary: 'Deine Bibliothek',
    openLibrary: 'Bibliothek öffnen',
    size: 'Speicherplatz',
    jumpBackIn: 'Weiterhören',
    recentlyAdded: 'Kürzlich hinzugefügt',
    playlists: 'Deine Playlists',
    kind: {
      album: 'Album',
      playlist: 'Playlist',
      artist: 'Künstler',
      library: 'Bibliothek',
    },
    step1Title: 'Musik finden',
    step1Body:
      'Suche auf YouTube Music oder füge einen Spotify- oder YouTube-Music-Link zu einem Titel, Album oder einer Playlist ein.',
    step2Title: 'Herunterladen',
    step2Body:
      'Downtify lädt die Audiodatei herunter und versieht sie mit Titel, Künstler, Album, Cover und Songtext.',
    step3Title: 'Überall hören',
    step3Body:
      'Höre hier Musik, halte Playlists mit der Playlist-Überwachung synchron oder verbinde Jellyfin, Plex oder Navidrome mit deiner Bibliothek.',
  },
  search: {
    title: 'Suche',
    subtitle: 'Finde Titel, Alben und Künstler auf YouTube Music.',
    placeholder: 'Suche oder füge einen Spotify- oder YouTube-Music-Link ein',
    searchButton: 'Suchen',
    open: 'Öffnen',
    resultsFor: 'Ergebnisse für „{query}“',
    searching: 'Suche läuft …',
    failed: 'Suche fehlgeschlagen',
    noResults: 'Nichts gefunden',
    noResultsHint:
      'Versuche es mit anderen Begriffen - Künstlername und Titel funktionieren meist am besten.',
    all: 'Alle',
    songs: 'Titel',
    albums: 'Alben',
    artists: 'Künstler',
    artist: 'Künstler',
    showAllSongs: 'Alle {count} Titel anzeigen',
    recent: 'Letzte Suchen',
    inLibrary: 'In der Bibliothek',
    explicit: 'Explizite Inhalte',
    openSource: 'Auf YouTube Music öffnen',
    typeAlbum: 'Album',
    typeSingle: 'Single',
    typeEp: 'EP',
    unsupportedLink:
      'Downtify kann diesen Link nicht herunterladen. Füge einen Spotify-Titel, ein Album oder eine Playlist, einen YouTube-Music-Link oder einen SoundCloud-Titel ein.',
    tipSearchTitle: 'Nach Namen suchen',
    tipSearchBody:
      'Gib einen Künstler, ein Album oder einen Titel ein - die Ergebnisse stammen von YouTube Music.',
    tipSpotifyTitle: 'Spotify-Link einfügen',
    tipSpotifyBody:
      'Titel, Alben und ganze Playlists - mit Metadaten und Cover von Spotify.',
    tipYoutubeTitle: 'YouTube-Music-Link einfügen',
    tipYoutubeBody:
      'Titel, Alben, Playlists oder die Künstlerseite mit allen Veröffentlichungen.',
  },
  charts: {
    title: 'Charts',
    subtitle: 'Die weltweiten Deezer-Charts: Was gerade angesagt ist.',
    failed: 'Charts konnten nicht geladen werden',
    empty: 'Gerade sind keine Titel in den Charts',
    playlist: 'Playlist',
  },
  similar: {
    title: 'Ähnliche Musik',
    subtitle: 'Ähnliche Titel auf YouTube Music finden.',
    artist: 'Künstler',
    artistPlaceholder: 'Cher',
    track: 'Titel',
    trackPlaceholder: 'Believe',
    searchButton: 'Ähnliche finden',
    resultsFor: 'Ähnlich wie „{track}“ von {artist}',
    resultsForArtist: 'Ähnlich wie {artist}',
    resultsForTrack: 'Ähnlich wie „{track}“',
    failed: 'Ähnliche Titel konnten nicht gefunden werden',
    noResults: 'Keine ähnlichen Titel gefunden',
    noResultsHint:
      'Prüfe die Schreibweise - YouTube ist bei Titeln wählerisch.',
    findSimilar: 'Ähnliche Titel finden',
    noDownloadMatch: 'Kein passender Download für „{name}“ gefunden',
    resolveFailed: 'Der Titel konnte nicht zum Herunterladen gefunden werden',
    tipSimilarTitle: 'Mit einem Titel beginnen',
    tipSimilarBody:
      'Gib den Künstler oder Titel ein - YouTube schlägt passende Musik vor.',
    tipDownloadTitle: 'Ganz anhören',
    tipDownloadBody:
      'Jeder Titel wird vollständig im Player abgespielt. Lade deine Favoriten herunter.',
  },
  stream: {
    failed: '„{name}“ konnte nicht wiedergegeben werden.',
  },
  finder: {
    placeholder: 'Nach Künstler, Album oder Titel suchen',
    resultsFor: 'Ergebnisse für „{query}“',
    songsBy: 'Titel von {name}',
    path: 'Pfad',
    artistColumn: 'Künstler',
    tracksColumn: 'Titel',
    resizeColumn: 'Spaltenbreite ändern',
    collapseColumn: 'Spalte einklappen',
    expandColumn: 'Spalte ausklappen',
    resizeHint: 'Ziehen zum Ändern · Doppelklick zum Zurücksetzen',
    discography: 'Diskografie',
    failed: 'Inhalte konnten nicht von Deezer geladen werden',
    noArtist: 'Kein Künstler geöffnet',
    noAlbums: 'Keine Veröffentlichungen vorhanden',
    pickAlbum: 'Album auswählen',
    pickAlbumHint: 'Hier erscheinen die Titel zum Anhören und Herunterladen.',
    about: 'Über',
    showMore: 'Mehr anzeigen',
    showLess: 'Weniger anzeigen',
    popular: 'Beliebt',
    related: 'Fans hören auch',
    downloadAlbum: 'Album herunterladen',
    typeCompilation: 'Compilation',
    released: 'Veröffentlicht',
    label: 'Label',
    genres: 'Genres',
    credits: 'Mitwirkende',
  },
  link: {
    resolving: 'Link wird gelesen …',
    failed: 'Dieser Link konnte nicht geöffnet werden',
    untitled: 'Ohne Titel',
    empty: 'Hier gibt es nichts herunterzuladen',
    kind: {
      track: 'Titel',
      album: 'Album',
      playlist: 'Playlist',
      artist: 'Künstler',
    },
    releases: {
      one: '{count} Veröffentlichung',
      other: '{count} Veröffentlichungen',
    },
    downloadAll: { one: 'Herunterladen', other: 'Alle {count} herunterladen' },
    downloadNew: {
      one: '{count} neu herunterladen',
      other: '{count} neu herunterladen',
    },
    redownloadAll: 'Alle erneut herunterladen',
    downloadAsAlbum: 'Als Album herunterladen',
    downloadAsAlbumHint:
      'Alle Songs als ein Album mit dem Namen der Playlist speichern, Various Artists zugeordnet, in einem einzigen Ordner.',
    downloadSelected: 'Ausgewählte herunterladen',
    allHandled: 'Bereits in deiner Bibliothek oder Warteschlange',
    addPlaylist: 'Zu meinen Playlists hinzufügen',
    noAvailableTracks:
      'Noch keine heruntergeladenen Titel zum Hinzufügen verfügbar.',
    saveAvailableHint:
      '{count} von {total} Titeln sind verfügbar. Vorhandene Audiodateien werden verwendet; fehlende Titel werden nicht heruntergeladen.',
    allInLibrary: 'Alles in deiner Bibliothek',
    watchPlaylist: 'Auf neue Titel achten',
    watchArtist: 'Auf neue Veröffentlichungen achten',
    openSpotify: 'Auf Spotify öffnen',
    openYoutube: 'Auf YouTube Music öffnen',
    openDeezer: 'Auf Deezer öffnen',
    openSoundcloud: 'Auf SoundCloud öffnen',
    filterAll: 'Alle',
    filterNew: 'Neu',
    filterLibrary: 'In der Bibliothek',
    filterQueue: 'In der Warteschlange',
    topSongs: 'Top Titel',
    topSongsOf: 'Top Titel von {artist}',
    topSongsEmpty: 'Für diesen Künstler wurden keine beliebten Titel gefunden',
    createPlaylist: 'Playlist erstellen',
    createPlaylistHint:
      'Speichere die Titel in dieser Reihenfolge als Playlist. Wenn Playlist-Cover aktiviert sind, wird das Künstlerfoto als Cover verwendet.',
    selectAll: 'Alle auswählen',
    playCountSpotify: 'Wiedergaben auf Spotify',
    playCountYoutubeMusic: 'Wiedergaben auf YouTube Music (ungefähr)',
  },
  stillMissing: {
    hint: 'Jeder Song, der fehlgeschlagen ist und seitdem nicht heruntergeladen wurde, aus deinen Beobachtungen und der Warteschlange. Die Liste wird gespeichert und bleibt nach einem Neuladen oder Neustart erhalten. Ein Song verschwindet, sobald irgendeine Quelle ihn herunterlädt. Versuche es nach einem Update (yt-dlp-Fix, neue Quelle) erneut.',
    tryAll: 'Alle erneut versuchen ({count})',
    tryOne: 'Erneut versuchen',
    retrying: 'Wird erneut versucht',
    fromQueue: 'Aus der Warteschlange',
    attempts: {
      one: '{count} Mal fehlgeschlagen',
      other: '{count} Mal fehlgeschlagen',
    },
    since: 'zuerst {when}',
    last: 'zuletzt {when}',
    emptyTitle: 'Nichts fehlt',
    emptyBody: 'Jeder fehlgeschlagene Song wurde inzwischen heruntergeladen.',
    started: {
      one: '{count} neuer Versuch gestartet',
      other: '{count} neue Versuche gestartet',
    },
    checkFailed: {
      one: '{count} Beobachtung konnte nicht geprüft werden',
      other: '{count} Beobachtungen konnten nicht geprüft werden',
    },
  },
  slskdMisses: {
    title: 'Warum slskd nicht genutzt wurde',
    hint: 'Songs, die eine andere Quelle geladen hat oder die nirgends gefunden wurden, nachdem slskd nichts hatte. Klicke auf einen Grund für Beispiele und was zu ändern ist.',
    reset: 'Zurücksetzen',
    resetTitle: 'Zählung neu beginnen?',
    resetBody:
      'Vergisst alle bisher erfassten Gründe, damit die nächsten Downloads zeigen, ob eine geänderte Einstellung geholfen hat. Songs und Dateien bleiben unberührt.',
    empty:
      'Noch nichts: Seit dem letzten Zurücksetzen hat slskd jeden Download geliefert.',
    since: '{count} Songs seit {when}',
    usedInstead: 'Stattdessen genutzt:',
    nothingFound: 'nichts gefunden',
    reason: {
      not_configured: 'slskd nicht eingerichtet',
      unreachable: 'slskd nicht erreichbar',
      search_failed: 'Suche nicht gestartet',
      search_timeout: 'Suche hat zu lange gedauert',
      no_results: 'Niemand teilt ihn',
      no_match: 'Keine Datei passte zum Song',
      low_confidence: 'Treffer unter der Mindestpunktzahl',
      quality_filtered: 'Von Qualitätsregeln blockiert',
      timeout: 'Download hat zu lange gedauert',
      transfer_failed: 'Übertragungen fehlgeschlagen',
      tag_mismatch: 'Falscher Song in der Datei',
      unknown: 'Unbekannt',
      offline: 'slskd war nicht mit dem Soulseek-Netzwerk verbunden',
    },
    fix: {
      not_configured:
        'Trage Server-URL und API-Schlüssel unter Einstellungen → Audioquellen ein.',
      unreachable:
        'slskd war zu dem Zeitpunkt nicht erreichbar. Prüfe, ob es läuft und die Server-URL stimmt.',
      search_failed:
        'slskd hat die Suche abgelehnt, oft während es sich noch mit dem Soulseek-Netz verbindet.',
      search_timeout:
        'Suchen dauerten länger als das Zeitlimit. Erhöhe das Gesamt-Zeitlimit unter Einstellungen → Audioquellen.',
      no_results:
        'Niemand hatte den Song mit einem freien Upload-Platz. Seltene Songs fehlen oft auf Soulseek; ein späterer Versuch kann sie finden.',
      no_match:
        'Es kamen Dateien zurück, aber keine passte gut genug zu Titel, Künstler und Länge.',
      low_confidence:
        'Eine ähnliche Datei wurde gefunden, lag aber unter der Schwelle, die vor falschen Songs (Remixe, Live-Versionen) schützt.',
      quality_filtered:
        'Passende Dateien wurden gefunden, aber keine bestand die Format- und Bitraten-Regeln. Mehr Formate, eine niedrigere Mindestbitrate oder Dateien ohne angegebene Bitrate lassen sie durch.',
      timeout:
        'Eine Datei wurde gewählt, kam aber nicht rechtzeitig an. Erhöhe das Gesamt- oder Warteschlangen-Zeitlimit.',
      transfer_failed:
        'Jede gewählte Datei wurde abgelehnt oder kam nie vollständig an (Nutzer offline, lange Warteschlangen). Mehr Kandidaten-Versuche probieren mehr Dateien.',
      tag_mismatch:
        'Die Tags der geladenen Datei nannten einen anderen Song, daher wurde sie beiseitegelegt und im slskd-Ordner behalten.',
      unknown: 'Ohne Grund erfasst.',
      offline:
        'slskd lief, war aber nicht beim Soulseek-Netzwerk angemeldet (der Soulseek-Server war ausgefallen oder slskd wurde getrennt). slskd verbindet sich von selbst neu; nach einer Reihe solcher Fälle pausieren die Downloads (Einstellungen → Audioquellen).',
    },
  },
  queue: {
    globalPause: 'Downloads und Überwachung pausieren',
    globalResume: 'Downloads und Überwachung fortsetzen',
    globalTitle: 'Serveraktivität',
    globalHint:
      'Neue Downloads und Prüfungen warten. Laufende Arbeit endet, die Warteschlange bleibt erhalten.',
    globalPaused: 'Downloads und Überwachung pausiert.',
    globalDraining: 'Laufende Arbeit wird beendet…',
    globalRetry: 'Status prüfen',
    globalFailed: 'Änderung konnte nicht bestätigt werden.',
    globalAdmin: 'Eine Web-Administratorsitzung ist erforderlich.',
    globalExpired: 'Sitzung abgelaufen. Bitte erneut anmelden.',
    title: 'Warteschlange',
    tabActive: 'In Bearbeitung',
    tabQueued: 'Wartend',
    tabDone: 'Abgeschlossen',
    tabFailed: 'Fehlgeschlagen',
    tabMissing: 'Fehlt noch',
    tabAll: 'Alle',
    countActive: {
      one: '{count} wird heruntergeladen',
      other: '{count} werden heruntergeladen',
    },
    countQueued: { one: '{count} wartet', other: '{count} warten' },
    countFailed: {
      one: '{count} fehlgeschlagen',
      other: '{count} fehlgeschlagen',
    },
    retryFailed: 'Fehlgeschlagene erneut versuchen ({count})',
    clearDone: 'Abgeschlossene entfernen ({count})',
    clearAll: 'Warteschlange leeren',
    pause: 'Downloads pausieren',
    resume: 'Downloads fortsetzen',
    pauseFailed:
      'Die Warteschlange konnte nicht geändert werden. Versuche es erneut.',
    pausingTitle: 'Downloads werden pausiert…',
    pausingBody: {
      one: 'Warte, bis {count} Download fertig ist. Es starten keine neuen Downloads.',
      other:
        'Warte, bis {count} Downloads fertig sind. Es starten keine neuen Downloads.',
    },
    pausedTitle: 'Downloads pausiert',
    pausedBody: 'Bis zum Fortsetzen startet kein neuer Download.',
    pausedKept:
      'Wartende Titel bleiben in der Warteschlange, auch wenn Downtify neu startet oder aktualisiert wird.',
    emptyTitle: 'Die Warteschlange ist leer',
    emptyBody:
      'Suche nach Musik oder füge einen Link ein - Downloads erscheinen hier.',
    emptyAction: 'Musik finden',
    emptyTab: {
      active: 'Gerade wird nichts heruntergeladen',
      queued: 'Nichts in der Warteschlange',
      done: 'Noch nichts abgeschlossen',
      failed: 'Keine fehlgeschlagenen Downloads',
      all: 'Die Warteschlange ist leer',
    },
    waitingHint: {
      one: '{count} Titel wartet auf einen freien Platz.',
      other: '{count} Titel warten auf einen freien Platz.',
    },
    showMore: 'Weitere {count} anzeigen',
    statusQueued: 'Wartend',
    statusPaused: 'Pausiert',
    statusDone: 'Heruntergeladen',
    retry: 'Erneut versuchen',
    remove: 'Aus Warteschlange entfernen',
    failedGeneric: 'Der Download ist fehlgeschlagen.',
    overridePlaceholder:
      'YouTube- oder SoundCloud-Link als Audioquelle einfügen',
    useLink: 'Diesen Link verwenden',
    invalidAudioLink:
      'Das sieht nicht wie ein YouTube-Video- oder SoundCloud-Titellink aus.',
    playlistDownloads: 'Playlist-Downloads',
    sources: 'Heruntergeladen von',
    fromWatch: 'Von {name}',
    fromWatchTitle:
      'Der Monitor lädt das für {name} herunter. Öffnet die Beobachtung.',
    watches: 'Downloads für Beobachtungen',
    watchesHint:
      'Die Monitor-Beobachtungen, aus denen die Songs in dieser Warteschlange stammen. Öffne eine, um sie zu pausieren oder zu beenden.',
    watchWaiting: 'noch {count}',
    openWatchOriginal: 'Original öffnen',
    noSourcesYet:
      'Bei abgeschlossenen Downloads wird hier die Quelle angezeigt.',
    importTitle: 'Bibliothek importieren',
    importHint:
      'Ein CSV-Export aus Soundiiz, TuneMyMusic, Exportify und ähnlichen Diensten.',
    importButton: 'CSV-Datei auswählen',
    importFailed: 'Diese CSV-Datei konnte nicht importiert werden.',
    bySourceSwitch: 'Jede Quelle anzeigen',
    bySourceSwitchHint:
      'Was jede Audioquelle zu diesen Titeln gemeldet hat, in der Reihenfolge der Versuche.',
    bySourceTitle: 'Fehlgeschlagen, nach Quelle',
    bySourceHint:
      'Jeder Titel zählt einmal für jede Quelle, die versucht wurde. Scheitert eine Quelle bei fast jedem Titel, liegt es an der Quelle, nicht an den Titeln.',
    bySourceSongs: { one: '{count} Titel', other: '{count} Titel' },
    sourcesTried: 'Versuchte Quellen',
    sourceNothing: 'Nichts gefunden',
    sourceNothingBecause: 'Nichts Brauchbares gefunden',
    sourceSkipped: 'Datei in einem zu meidenden Format gefunden',
    sourceFailed: 'Download fehlgeschlagen',
    sourceRejected: 'Heruntergeladen, passte aber nicht zur Veröffentlichung',
    sourceNotRecorded: 'Nicht erfasst',
    sourceNotRecordedHint:
      'Fehlgeschlagen, bevor diese Version Details je Quelle speicherte, oder bevor eine Quelle versucht wurde.',
  },
  library: {
    title: 'Bibliothek',
    tracks: 'Titel',
    albums: 'Alben',
    artists: 'Künstler',
    playlists: 'Playlists',
    allTracks: 'Alle Titel',
    filterPlaceholder: 'Filter',
    allFormats: 'Alle Formate',
    sortBy: 'Sortieren nach',
    sortRecent: 'Kürzlich hinzugefügt',
    sortName: 'Name',
    sortArtist: 'Künstler',
    sortYear: 'Jahr',
    sortTrackCount: 'Anzahl der Titel',
    trackSort: {
      order: 'Reihenfolge der Playlist',
      addedNew: 'Zuletzt hinzugefügt',
      addedOld: 'Am längsten dabei',
      titleAsc: 'Titel (A–Z)',
      titleDesc: 'Titel (Z–A)',
      artistAsc: 'Interpret (A–Z)',
      artistDesc: 'Interpret (Z–A)',
      albumAsc: 'Album (A–Z)',
      albumDesc: 'Album (Z–A)',
      releaseNewest: 'Neueste Veröffentlichungen zuerst',
      releaseOldest: 'Älteste Veröffentlichungen zuerst',
      longest: 'Längste zuerst',
      shortest: 'Kürzeste zuerst',
    },
    viewGrid: 'Raster',
    viewList: 'Liste',
    emptyTitle: 'Deine Bibliothek ist leer',
    emptyBody:
      'Heruntergeladene Musik erscheint hier, sortiert nach Alben, Künstlern und Playlists.',
    emptyAction: 'Musik finden',
    noMatches: 'Keine passenden Einträge',
    noMatchesHint: 'Versuche es mit einem anderen Filter.',
    clearFilters: 'Filter zurücksetzen',
    loadFailed: 'Die Bibliothek konnte nicht geladen werden',
    loadFailedHint: 'Prüfe, ob Downtify läuft, und versuche es erneut.',
    maybeDeleted: 'Möglicherweise wurde der Eintrag gelöscht oder umbenannt.',
    backToLibrary: 'Zurück zur Bibliothek',
    selectAll: 'Alle auswählen',
    selectAllCount: 'Alle {count} auswählen',
    selectTrack: '{title} auswählen',
    select: 'Auswählen',
    deselect: 'Auswahl aufheben',
    selectedCount: { one: '{count} ausgewählt', other: '{count} ausgewählt' },
    clearSelection: 'Auswahl aufheben',
    downloadZip: 'Als ZIP herunterladen',
    saveToDevice: 'Auf diesem Gerät speichern',
    upgrade: 'Bibliothek verbessern',
    storage: 'Speicher und Nutzung',
  },
  likes: {
    like: 'Zu „Lieblingssongs“ hinzufügen',
    unlike: 'Aus „Lieblingssongs“ entfernen',
    playlist: 'Lieblingssongs',
    created: 'Zu „Lieblingssongs“ hinzugefügt - deine Playlist ist bereit.',
    open: 'Öffnen',
    removeAllTitle: 'Alle Likes entfernen?',
    removeAllBody:
      'Deine Titel bleiben in der Bibliothek. Nur die Likes und diese Playlist werden entfernt.',
    removeAll: 'Alle Likes entfernen',
    cleared: 'Alle Likes entfernt',
    failed: 'Like konnte nicht aktualisiert werden',
  },
  upgrade: {
    chooseRecording: 'Choose a Deezer recording',
    chooseRecordingHint:
      'Review an exact recording when old album tags do not match. The artist and full title must still match.',
    recordingLink: 'Deezer track link',
    previewRecording: 'Preview',
    recordingReviewHint:
      'Review the album and duration. This prepares a single-track scan; replacement starts only after you confirm the scan.',
    analyzeRecording: 'Analyze this choice',
    recordingPreviewFailed: 'Unable to preview this Deezer track.',
    replacementRescan: 'Options changed: scan again before starting.',
    deemixTitle: 'Replace recordings with Deemix',
    replaceAudio: 'Use verified Deemix recordings',
    replaceAudioHint:
      'Match the exact artist, title and album. Keep music in the Deemix folder. Ambiguous matches leave originals untouched. This scan replaces audio instead of retagging it.',
    deleteOriginals: 'Remove old Downtify audio after import',
    deleteOriginalsHint:
      'Only remove each verified original after playlists, likes and playback references are updated. External files and sidecars are never removed.',
    replacementProgress:
      'Awaiting publication or cleanup: {pending}. Old copies removed: {removed}. Originals kept: {kept}.',
    audio: 'Deemix recordings',
    audioHint:
      'Verify catalog duration and decoded audio before updating playlists and removing an old copy.',
    title: 'Bibliothek verbessern',
    subtitle:
      'Verbessere bereits heruntergeladene Musik, statt sie erneut herunterzuladen.',
    intro:
      'Downtify prüft alle Titel deiner Bibliothek und repariert, was eine ältere Version hinterlassen hat - kleine Cover, fehlende Songtexte oder unvollständige Tags.',
    audioNote:
      'Audiodateien werden nie ersetzt: Aktualisiert werden nur Cover, Songtexte und Tags. Ein Titel aus der falschen Quelle bleibt unverändert - lösche ihn und lade ihn erneut herunter.',
    safeNote:
      'Jeder Titel wird zunächst in eine Kopie geschrieben und geprüft, bevor sie das Original ersetzt. So geht bei einem Fehler nichts verloren.',
    scan: 'Bibliothek durchsuchen',
    rescan: 'Erneut durchsuchen',
    scanning: 'Bibliothek wird durchsucht',
    scanProgress: '{done} von {total} Titeln geprüft',
    scanResult: 'Ergebnis der Suche',
    libraryCount: { one: '{count} Titel', other: '{count} Titel' },
    librarySize: 'Bibliotheksgröße',
    nothingTitle: 'Nichts zu verbessern',
    nothingBody:
      'Alle Titel haben Cover in der gewünschten Größe, Songtexte und vollständige Tags.',
    nothingCheckedBody: {
      one: '{count} Titel wurde kürzlich geprüft und übersprungen. Durchsuche die Bibliothek erneut ohne diesen Merkeintrag, um alles zu prüfen.',
      other:
        '{count} Titel wurden kürzlich geprüft und übersprungen. Durchsuche die Bibliothek erneut ohne diese Merkeinträge, um alles zu prüfen.',
    },
    notScannedTitle: 'Durchsuche zuerst deine Bibliothek',
    notScannedBody:
      'Bei der Suche wird nichts verändert - anschließend entscheidest du, was repariert werden soll.',
    pick: 'Was soll repariert werden?',
    artwork: 'Cover verbessern',
    artworkHint:
      'Ersetze zu kleine Cover durch die größte verfügbare Version von Spotify, Apple Music oder YouTube Music.',
    lyrics: 'Fehlende Songtexte ergänzen',
    lyricsHint:
      'Suche mit deinen ausgewählten Anbietern nach Songtexten für Titel ohne Lyrics und füge gefundene Texte ein.',
    metadata: 'Tags aktualisieren',
    metadataHint:
      'Ergänze Album, Albumkünstler, Veröffentlichungsdatum und Titelnummer von Spotify. Nur für Titel, deren Spotify-Zuordnung Downtify noch kennt.',
    tracksAffected: { one: '{count} Titel', other: '{count} Titel' },
    options: 'Optionen',
    artworkMin: 'Cover verbessern, wenn kleiner als',
    artworkMinHint:
      'Cover in dieser oder größerer Auflösung bleiben unverändert. Spotify bietet bis zu 640 px; Apple Music oft 1200 px oder mehr.',
    artworkSource: 'Coverquelle',
    highest: 'Höchste verfügbare Auflösung',
    preferSpotify: 'Spotify bevorzugen',
    preferItunes: 'Apple Music bevorzugen',
    preferYoutube: 'YouTube Music bevorzugen',
    recheck: 'Titel nicht erneut prüfen für',
    recheckHint:
      'Kürzlich geprüfte Titel werden beim nächsten Durchlauf übersprungen. Eine neuere Downtify-Version prüft immer alle Titel erneut.',
    recheckDays: { one: '{count} Tag', other: '{count} Tage' },
    recheckNever: 'Jeden Titel immer prüfen',
    start: 'Verbesserung starten',
    startCount: {
      one: '{count} Titel verbessern',
      other: '{count} Titel verbessern',
    },
    pickSomething: 'Wähle mindestens eine Reparatur aus.',
    pause: 'Pausieren',
    resume: 'Fortsetzen',
    cancel: 'Anhalten',
    working: 'Bibliothek wird verbessert',
    ofTracks: '{done} von {total} Titeln',
    ofBytes: '{done} von {total}',
    longJob:
      'Bei einer großen Bibliothek dauert es eine Weile. Du kannst diese Seite verlassen; nach einem Neustart wird die Warteschlange fortgesetzt.',
    lyricsQuickTitle: 'Fehlende Songtexte',
    lyricsQuickHint:
      'Durchsucht die Bibliothek nach Titeln ohne Songtext und sucht sie sofort, ohne Zwischenschritt. Andere Verbesserungen bleiben für einen späteren Lauf.',
    lyricsQuickButton: 'Scannen und Songtexte suchen',
    isrc: 'ISRCs ergänzen',
    isrcHint:
      'Ergänzt den ISRC der Aufnahme in Dateien ohne einen, nur wenn Deezer ihn zweifelsfrei bestätigt.',
    isrcQuickTitle: 'ISRCs für ältere Songs',
    isrcQuickHint:
      'Songs, die geladen wurden, bevor Downtify ISRCs schrieb, haben keinen. Ein ISRC ist der eigene Code der Aufnahme: Damit erkennt Downtify Duplikate und der Musik-Papierkorb eine Datei. Nur Codes, die Deezer zweifelsfrei bestätigt, werden ergänzt (gleicher Künstler und Titel, Länge auf 3 Sekunden genau); alle anderen Dateien bleiben genau, wie sie sind. Schlag sie zuerst nach, um die Liste zu sehen.',
    isrcLookupButton: 'ISRCs nachschlagen (schreibt nichts)',
    isrcAddButton: 'ISRCs ergänzen',
    acoustid: 'ISRCs per Klang ergänzen',
    acoustidHint:
      'Erkennt Dateien ohne ISRC an ihrem Klang (AcoustID) und ergänzt die ISRC nur bei einem sicheren Treffer.',
    acoustidQuickTitle: 'Songs am Klang erkennen',
    acoustidQuickHint:
      'Für Dateien, die Deezer nicht zuordnen kann: Jede wird per Fingerabdruck bei AcoustID nachgeschlagen. Eine ISRC wird nur ergänzt, wenn AcoustID sicher ist, dass die Datei der Song aus ihren Tags ist, und MusicBrainz genau eine ISRC dafür kennt. Dateien, die als anderer Song oder gar nicht erkannt werden, bleiben unverändert; MusicBrainz-IDs werden nie geschrieben. Schlage sie zuerst nach, um die Liste zu sehen.',
    acoustidLookupButton: 'Per Klang nachschlagen (schreibt nichts)',
    acoustidAddButton: 'ISRCs per Klang ergänzen',
    acoustidOff: 'AcoustID ist ausgeschaltet.',
    acoustidNoKey: 'Speichere zuerst deinen AcoustID-API-Schlüssel.',
    acoustidNoTool:
      'Der Server kann keine Fingerabdrücke erstellen: Installiere fpcalc (Chromaprint).',
    acoustidOpenSettings: 'Einstellungen öffnen',
    replaygain: 'ReplayGain-Tags ergänzen',
    replaygainHint:
      'Misst die Lautheit von Dateien ohne Track-Gain und schreibt sie als ReplayGain-Tags, für Navidrome und andere Player.',
    replaygainQuickTitle: 'ReplayGain für ältere Songs',
    replaygainQuickHint:
      'Navidrome und viele andere Player gleichen die Lautstärke anhand von ReplayGain-Tags in der Datei an. Hier wird jeder Song ohne solche Tags mit FFmpeg gemessen und sein Track-Gain samt Spitzenpegel geschrieben (R128_TRACK_GAIN bei Opus-Dateien). Nur diese Tags ändern sich, über dieselbe geprüfte Kopie wie bei jeder Aufwertung. Zum Messen wird jede Datei ganz gelesen, eine große Bibliothek dauert also eine Weile; Songs, die der eingebaute Player schon gemessen hat, werden nicht noch einmal gemessen.',
    replaygainAddButton: 'ReplayGain-Tags ergänzen',
    lyricsPlainOnly:
      'Nur nicht synchronisierte Texte: {count} — werden durch synchronisierte ersetzt, sobald gefunden',
    lyricsOutcome:
      'Songtexte hinzugefügt: {added} · Nicht gefunden: {notFound} · Fehlgeschlagen: {failed}',
    completed: 'Verbessert',
    skipped: 'Keine Änderung nötig',
    failed: 'Fehlgeschlagen',
    queued: 'Wartend',
    running: 'In Bearbeitung',
    done: 'Verbesserung abgeschlossen',
    doneBody:
      '{completed} verbessert, {skipped} bereits in Ordnung, {failed} fehlgeschlagen.',
    cancelled: 'Verbesserung angehalten',
    paused: 'Verbesserung pausiert',
    tracksTitle: 'Titel',
    stageMatching: 'Zuordnung',
    stageArtwork: 'Cover werden gesucht',
    stageLyrics: 'Songtexte werden gesucht',
    stageWriting: 'Datei wird geschrieben',
    stageFingerprint: 'Fingerabdruck',
    stageMeasuring: 'Lautheit wird gemessen',
    loadFailed: 'Bibliotheksverbesserung konnte nicht geladen werden',
  },
  stats: {
    title: 'Statistik',
    subtitle: 'Was du hörst und was du herunterlädst.',
    allTime: 'Gesamte Zeit',
    loading: 'Deine Statistik wird geladen',
    loadFailed: 'Deine Statistik konnte nicht geladen werden.',
    startsNowTitle: 'Deine Hörstatistik beginnt jetzt',
    startsNowBody:
      'Downtify hat sich bisher nicht gemerkt, welche Titel du gespielt hast, deshalb zählen Wiedergaben ab jetzt: Ein Titel zählt, sobald die Hälfte (oder vier Minuten) gespielt wurde. Deine Downloads werden von Anfang an gezählt.',
    tilePlays: 'Wiedergaben',
    tileTime: 'Hörzeit',
    tileSongs: 'Titel',
    tileArtists: 'Künstler',
    tileDownloads: 'Heruntergeladen',
    downloadsTileHint: 'Titel noch in der Bibliothek',
    tileDisk: 'Speicherplatz',
    diskTileHint: 'Von deinen Downloads belegt',
    activityTitle: 'Im Zeitverlauf',
    playsRow: 'Wiedergaben',
    downloadsRow: 'Heruntergeladene Titel',
    perDay: 'Pro Tag',
    perWeek: 'Pro Woche',
    perMonth: 'Pro Monat',
    topArtists: 'Top-Künstler',
    topTracks: 'Top-Titel',
    topAlbums: 'Top-Alben',
    noPlays: 'In diesem Zeitraum nichts gespielt.',
    genresTitle: 'Genres',
    genresHint: 'Deine Wiedergaben nach dem Genre-Tag jedes Titels.',
    noGenres: 'Keiner der gespielten Titel hat ein Genre-Tag.',
    otherGenres: {
      one: '{count} weiteres Genre',
      other: '{count} weitere Genres',
    },
    noGenre: {
      one: '{count} Wiedergabe ohne Genre',
      other: '{count} Wiedergaben ohne Genre',
    },
    downloadsTitle: 'Deine Downloads',
    downloadsHint:
      'Titel, die du in diesem Zeitraum heruntergeladen hast und die noch in der Bibliothek sind, nach Künstler.',
    noDownloads: 'In diesem Zeitraum nichts heruntergeladen.',
    plays: { one: '{count} Wiedergabe', other: '{count} Wiedergaben' },
    songs: { one: '{count} Titel', other: '{count} Titel' },
    trackedSince:
      'Wiedergaben gezählt seit {date}. Nur du siehst deine Statistik.',
    clear: 'Statistik löschen',
    clearTitle: 'Deine Statistik löschen?',
    clearBody:
      'Die gespielten Titel werden vergessen und deine Hörstatistik beginnt wieder bei null. Deine Downloads und der Hörverlauf von „Entdecken“ bleiben, wie sie sind.',
    cleared: 'Statistik gelöscht',
    clearFailed: 'Deine Statistik konnte nicht gelöscht werden.',
  },
  yearRecap: {
    title: 'Dein Jahr in Musik',
    cardTitle: 'Dein {year} in Musik',
    cardBody:
      'Deine Top-Künstler, -Titel und -Genres und wie viel du gehört hast.',
    subtitle: 'Deine Wiedergaben vom {from} bis {to}.',
    year: 'Jahr',
    share: 'Teilen',
    loading: 'Dein Jahr in Musik wird geladen',
    loadFailed: 'Dein Jahr in Musik konnte nicht geladen werden.',
    since: 'Seit {date}',
    sinceBody:
      'Downtify zählt die Titel, die du hörst, seit dem {date} – dort beginnt dein Jahr.',
    emptyTitle: 'Keine Wiedergaben in {year}',
    emptyBody:
      'Ein Titel zählt, sobald die Hälfte (oder vier Minuten) gespielt wurde.',
    minutesListened: 'Gehörte Minuten',
    listeningTime: '{time} Musik',
    tileAlbums: 'Alben',
    topArtist: 'Top-Künstler',
    topGenre: 'Top-Genre',
    topGenres: 'Top-Genres',
    monthsTitle: 'Monat für Monat',
    biggestMonth: 'Stärkster Monat',
    busiestDay: 'Aktivster Tag',
    firstSong: 'Erster Titel des Jahres',
    streak: 'Längste Serie',
    streakDays: {
      one: '{count} Tag am Stück',
      other: '{count} Tage am Stück',
    },
    newArtists: 'Neu für dich',
    newArtistsBody: {
      one: 'Künstler zum ersten Mal gehört',
      other: 'Künstler zum ersten Mal gehört',
    },
    noNewArtists: 'Dieses Jahr war kein Künstler neu für dich.',
    privateNote:
      'Nur du siehst diese Seite. Das Bild zum Teilen entsteht in deinem Browser.',
    shareTitle: 'Dein Jahr teilen',
    shareBody:
      'Das Bild entsteht hier in deinem Browser: Nichts wird irgendwohin gesendet, außer du teilst es.',
    formatStory: 'Story',
    formatSquare: 'Quadrat',
    saveImage: 'Bild speichern',
    making: 'Dein Bild wird erstellt',
    makeFailed: 'Das Bild konnte nicht erstellt werden.',
    shareFailed: 'Das Bild konnte nicht geteilt werden.',
    cardHeading: 'Mein {year} in Musik',
    cardMinutes: 'gehörte Minuten',
    imageAlt: 'Dein {year} in Musik als Bild',
  },
  usage: {
    title: 'Speicher und Nutzung',
    subtitle:
      'Wie groß die Bibliothek ist, wie schnell sie wächst und woher sie stammt.',
    adminOnly: 'Nur für Admins sichtbar',
    adminOnlyHint: 'Frag einen Admin dieses Servers nach den Speicherzahlen.',
    loadFailed: 'Die Speicherzahlen konnten nicht geladen werden.',
    tileLibrary: 'Bibliothek',
    tileAdded: {
      one: 'Am letzten Tag hinzugefügt',
      other: 'In {count} Tagen hinzugefügt',
    },
    tileGrowth: 'Veränderung',
    tileFree: 'Freier Speicher',
    tileDownloads: 'Heruntergeladen',
    tileCleanup: 'Ließe sich freigeben',
    songs: {
      one: '{count} Song',
      other: '{count} Songs',
    },
    files: {
      one: '{count} Datei',
      other: '{count} Dateien',
    },
    perWeekRate: '{size} pro Woche',
    ofTotal: 'von {total}',
    daysLeft: {
      one: 'von {total} · bei diesem Tempo in etwa {count} Tag voll',
      other: 'von {total} · bei diesem Tempo in etwa {count} Tagen voll',
    },
    downloadsShort: '{skipped} übersprungen · {failed} fehlgeschlagen',
    growthTitle: 'Größe der Bibliothek',
    growthHint:
      'Die Bibliothek am Ende jedes Tages, ohne die Arbeitskopien von slskd.',
    estimated: 'Aus den Dateidaten geschätzt',
    estimatedNote:
      'Vor dem {date} wird die Größe aus den Daten der Songs geschätzt, die noch in der Bibliothek sind – seitdem gelöschte Songs fehlen darin.',
    allEstimatedNote:
      'Downtify notiert die Größe der Bibliothek ab jetzt stündlich. Frühere Tage werden aus den Daten der Songs geschätzt, die noch in der Bibliothek sind.',
    addedPerDay: 'Pro Tag hinzugefügt',
    addedPerWeek: 'Pro Woche hinzugefügt',
    sourcesTitle: 'Nach Quelle',
    sourcesHint: {
      one: 'Woher das Audio stammt und was jede Quelle am letzten Tag hinzugefügt hat.',
      other:
        'Woher das Audio stammt und was jede Quelle in den letzten {count} Tagen hinzugefügt hat.',
    },
    addedInPeriod: {
      one: '+{size} · {count} Song im Zeitraum',
      other: '+{size} · {count} Songs im Zeitraum',
    },
    emptyLibrary: 'Die Bibliothek ist leer.',
    whereTitle: 'Wo sie gespeichert ist',
    byLocation: 'Ordner',
    byFormat: 'Format',
    location: {
      downloads: 'Download-Ordner',
      slskd: 'slskd-Ordner',
      folders: 'Zusätzliche Musikordner',
    },
    unknown: 'Unbekannt',
    downloadsTitle: 'Downloads',
    downloadsHint: {
      one: 'Wie Downloads aus der Warteschlange und dem Playlist-Monitor am letzten Tag endeten. Jeder Versuch zählt.',
      other:
        'Wie Downloads aus der Warteschlange und dem Playlist-Monitor in den letzten {count} Tagen endeten. Jeder Versuch zählt.',
    },
    outcome: {
      completed: 'Abgeschlossen',
      skipped: 'Übersprungen',
      failed: 'Fehlgeschlagen',
    },
    perDay: 'Pro Tag',
    perWeek: 'Pro Woche',
    downloadedBySource: 'Nach Quelle heruntergeladen · {size}',
    noDownloads: 'In diesem Zeitraum wurde nichts heruntergeladen.',
    logEmptyNote:
      'Noch kein Download gezählt: Downtify zählt sie ab dieser Version.',
    logSinceNote: 'Downloads werden seit dem {date} gezählt.',
    cleanupTitle: 'Ließe sich aufräumen',
    cleanupHint:
      'Speicher, den Downtify als überflüssig oder liegen geblieben erkennt. Hier wird nichts gelöscht.',
    duplicatesTitle: 'Doppelte Songs',
    duplicatesHint:
      '{exact} zweimal als dieselbe Datei gespeichert, {likely} wahrscheinlich derselbe Song aus einer anderen Quelle. Die Größe ist das, was frei würde, wenn nur die größte Kopie bliebe.',
    duplicateKind: {
      exact: 'Dieselbe Datei',
      likely: 'Wahrscheinlich derselbe Song',
    },
    workingTitle: 'Arbeitskopien von slskd',
    workingHint:
      'Soulseek-Übertragungen, die im slskd-Ordner liegen blieben, nachdem Downtify sie in die Bibliothek kopiert hat.',
    workingInPlace:
      'slskd-Dateien bleiben an Ort und Stelle, der slskd-Ordner gehört also zur Bibliothek.',
    leftoversTitle: 'Liegen gebliebene temporäre Dateien',
    leftoversHint:
      'Unvollständige Downloads und Konvertierungen, älter als eine Stunde.',
    orphansTitle: 'Verwaiste Begleitdateien',
    orphansHint:
      'Songtext-Dateien und Album-Cover, deren Songs nicht mehr da sind.',
    foldersTitle: 'Ordner',
    foldersHint: 'Alles in den Ordnern, in die Downtify schreibt, nach Art.',
    rescan: 'Erneut prüfen',
    scanFailed: 'Die Ordner konnten nicht geprüft werden.',
    scanning: 'Ordner werden geprüft…',
    scannedAt: 'Geprüft {when} in {seconds} s',
    folder: {
      downloads: 'Download-Ordner',
      slskd: 'slskd-Ordner',
      lyrics: 'Songtext-Ordner',
    },
    kind: {
      audio: 'Songs',
      podcasts: 'Podcasts',
      lyrics: 'Songtexte',
      images: 'Bilder',
      playlists: 'Playlists',
      metadata: 'Künstlerfotos und -profile',
      temporary: 'Temporäre Dateien',
      other: 'Sonstiges',
    },
    forecast: {
      title: 'Wann die Festplatte voll ist',
      hint: 'Berechnet aus dem Wachstum der letzten {weeks} Wochen, egal welcher Zeitraum oben gewählt ist.',
      fullIn: 'Voll in etwa {span}',
      beyond: 'Mehr als zehn Jahre nicht voll',
      notGrowing: 'Die Festplatte füllt sich nicht',
      notGrowingHint:
        'Die Bibliothek ist zuletzt nicht im üblichen Tempo gewachsen, daher gibt es kein Datum.',
      backlogTooBig: 'Was noch herunterzuladen ist, passt nicht',
      backlogTooBigHint:
        'Etwa {size} sind noch herunterzuladen, und auf der Festplatte sind {free} frei.',
      around: 'Um den {date}, mit jetzt {free} frei.',
      range:
        'Zwischen {soonest}, wenn das Tempo der letzten zwei Wochen anhält, und {latest} beim langsameren Tempo.',
      tenYears: 'mehr als zehn Jahren',
      rough: {
        one: 'Erst {count} Tag Verlauf, daher ist das eine grobe Schätzung.',
        other: 'Erst {count} Tage Verlauf, daher ist das eine grobe Schätzung.',
      },
      span: {
        day: { one: '{count} Tag', other: '{count} Tagen' },
        week: { one: '{count} Woche', other: '{count} Wochen' },
        month: { one: '{count} Monat', other: '{count} Monaten' },
        year: { one: '{count} Jahr', other: '{count} Jahren' },
      },
      usualPace: 'Übliches Tempo',
      recentPace: { one: 'Letzter Tag', other: 'Letzte {count} Tage' },
      stillTitle: 'Noch herunterzuladen',
      stillHint:
        '{songs} Titel, etwa {size} bei {each} pro Titel, werden zuerst vom freien Speicher abgezogen.',
      queue: 'In der Warteschlange',
      leftOutTitle: 'Aus dem üblichen Tempo herausgenommen',
      leftOutHint:
        'Einmalige Schübe, durch die es so aussähe, als würde die Festplatte viel früher voll.',
      firstCheck: '{name}: erster Download',
      busyWeek: 'Volle Woche, {from} – {to}',
      driversTitle: 'Was sie wachsen lässt',
      driversHint:
        'Was jede Beobachtung nach ihrem ersten Download hinzugefügt hat, als Wochendurchschnitt der letzten {weeks} Wochen.',
      moreWatches: {
        one: '{count} weitere Beobachtung',
        other: '{count} weitere Beobachtungen',
      },
      otherGrowth: 'Alles andere (manuelle Downloads, abzüglich Löschungen)',
    },
  },
  album: {
    kicker: 'Album',
    notFound: 'Album nicht gefunden',
    moreBy: 'Mehr von {artist}',
    searchMore: 'Auf YouTube Music suchen',
    delete: 'Album löschen',
    markCompilation: 'Als Various Artists markieren',
    unmarkCompilation: 'Markierung als Various Artists entfernen',
    markedCompilation: 'Album als Various Artists markiert',
    unmarkedCompilation: 'Das Album ist nicht mehr Various Artists',
    compilationPartial: 'Einige Titel konnten nicht geändert werden',
    compilationFailed: 'Das Album konnte nicht geändert werden',
  },
  completeAlbum: {
    menu: 'Album vervollständigen',
    title: 'Album vervollständigen',
    body: 'Lade die Titel herunter, die diesem Album fehlen. Nichts wird heruntergeladen, bevor du bestätigst.',
    loading: 'Album wird gesucht…',
    owned: '{owned} von {total} in deiner Bibliothek',
    edition: 'Ausgabe',
    complete: 'Schon vollständig: Du hast jeden Titel dieser Ausgabe.',
    partial:
      'Einige Ausgaben konnten nicht gelesen werden. Versuche es später erneut, um alle zu sehen.',
    inLibrary: 'In deiner Bibliothek',
    download: {
      one: '{count} Titel herunterladen',
      other: '{count} Titel herunterladen',
    },
    notFound: 'Downtify hat dieses Album nicht gefunden',
    notFoundBody:
      'Weder Deezer noch YouTube Music führt {album} von {artist}. Du kannst trotzdem auf YouTube Music nach seinen Titeln suchen.',
    failed: 'Das Album konnte nicht nachgeschlagen werden',
  },
  artist: {
    guest: 'Gast',
    kicker: 'Künstler',
    notFound: 'Künstler nicht gefunden',
    findMore: 'Mehr finden',
    relatedArtists: 'Fans hören auch',
    topSongsLink: 'Weitere beliebte Titel anzeigen',
    linksTab: 'Links',
    linksPlatforms: 'Streamingdienste',
    linksSocial: 'Soziale Netzwerke',
  },
  artistArt: {
    editPhoto: 'Foto bearbeiten',
    editArtist: 'Künstler bearbeiten',
    titlePhoto: 'Foto von {name}',
    titleBanner: 'Banner von {name}',
    tabBanner: 'Banner',
    tabProfile: 'Profile',
    inUse: 'In Verwendung',
    tabBio: 'Biografie',
    tabSocial: 'Soziale Netzwerke',
    titleBio: 'Biografie von {name}',
    titleSocial: 'Social-Media-Links von {name}',
    bioDescription: 'Schreibe oder bearbeite die Biografie dieses Künstlers',
    socialDescription:
      'Füge Links zu den Social-Media-Profilen und der Website dieses Künstlers hinzu.',
    bioPlaceholder: 'Noch keine Biografie - schreibe hier eine',
    save: 'Speichern',
    bioSaved: 'Biografie gespeichert',
    bioSaveFailed: 'Biografie konnte nicht gespeichert werden',
    socialSaved: 'Social-Media-Links gespeichert',
    socialSaveFailed: 'Social-Media-Links konnten nicht gespeichert werden',
    socialTwitter: 'Twitter / X',
    socialFacebook: 'Facebook',
    socialYoutube: 'YouTube',
    socialInstagram: 'Instagram',
    socialWebsite: 'Website',
    description:
      'Verwende Bilder von großen Streamingdiensten, füge einen Bildlink ein oder lade ein Bild von deinem Gerät hoch.',
    searchPlaceholder: 'Bildlink oder Künstlername',
    upload: 'Von deinem Gerät hochladen',
    noResults:
      'Noch keine Ergebnisse - suche nach dem Künstler oder füge einen Bildlink ein.',
    saved: 'Bild gespeichert',
    saveFailed: 'Bild konnte nicht gespeichert werden',
    searchFailed: 'Bilder konnten nicht gesucht werden',
    sourceLink: 'Link',
    removePhoto: 'Foto entfernen',
    removeBanner: 'Banner entfernen',
    removed: 'Bild entfernt',
    removeFailed: 'Bild konnte nicht entfernt werden',
  },
  artistBio: {
    title: 'Biografie',
    fetchAppleMusic: 'Von Apple Music laden',
    fetchDeezer: 'Von Deezer laden',
    formed: 'Gegründet {year}',
    born: 'Geboren am {date}',
    genre: 'Genre:',
    empty: 'Noch keine Biografie vorhanden.',
    showMore: 'Mehr anzeigen',
    showLess: 'Weniger anzeigen',
    loaded: 'Biografie geladen - zum Speichern auf „Speichern“ klicken',
    fetchFailed: 'Biografie für diesen Künstler konnte nicht geladen werden',
  },
  playlists: {
    kicker: 'Playlist',
    diagnostics: {
      title: 'Playlist-Diagnose',
      check: 'Prüfen',
      refresh: 'Aktualisieren',
      unavailable: 'Für diese Playlist ist keine Diagnose verfügbar.',
      items: {
        spotify_tracks: 'Spotify-Titel',
        downloaded: 'Von Downtify heruntergeladen',
        physical_files: 'Gefundene Dateien',
        track_index: 'TrackIndex-Zuordnungen',
        monitor_history: 'Monitor-Verlauf',
        navidrome_matched: 'In Navidrome gefunden',
        navidrome_rows: 'Titel in der Navidrome-Playlist',
        missing_files: 'Fehlende Dateien',
        orphan_files: 'Verwaiste Dateien',
      },
    },
    notFound: 'Playlist nicht gefunden',
    progress: '{have} von {total} heruntergeladen',
    missingShort: { one: '{count} fehlt', other: '{count} fehlen' },
    missingTitle: {
      one: '{count} Titel noch nicht heruntergeladen',
      other: '{count} Titel noch nicht heruntergeladen',
    },
    missingHint:
      'Diese Titel sind in der Playlist, aber nicht in deiner Bibliothek - entweder ist der Download fehlgeschlagen oder sie wurden später hinzugefügt.',
    heldHint: {
      one: '{count} davon ist schon in deiner Bibliothek, unter anderem Namen oder in einem anderen Ordner.',
      other:
        '{count} davon sind schon in deiner Bibliothek, unter anderem Namen oder in einem anderen Ordner.',
    },
    addFromLibrary: {
      one: '{count} aus der Bibliothek hinzufügen',
      other: '{count} aus der Bibliothek hinzufügen',
    },
    addedFromLibrary: {
      one: '{count} Song aus deiner Bibliothek hinzugefügt',
      other: '{count} Songs aus deiner Bibliothek hinzugefügt',
    },
    addedFromLibraryNone:
      'Keiner passte genau genug, um ihn hinzuzufügen: Länge oder Version weichen von der Playlist ab.',
    showMissing: 'Titel anzeigen',
    downloadMissing: {
      one: '{count} fehlenden Titel herunterladen',
      other: '{count} fehlende Titel herunterladen',
    },
    downloading: {
      one: '{count} wird heruntergeladen',
      other: '{count} werden heruntergeladen',
    },
    complete: 'Abgeschlossen',
    watch: 'Auf neue Titel achten',
    openSource: 'Ursprüngliche Playlist öffnen',
    delete: 'Playlist löschen',
    create: 'Neue Playlist',
    createTitle: 'Playlist erstellen',
    createHint:
      'Gib ihr einen Namen. Danach kannst du Titel aus deiner Bibliothek hinzufügen.',
    name: 'Name',
    namePlaceholder: 'Meine Playlist',
    addSongs: 'Titel hinzufügen',
    addSongsTitle: 'Titel zu „{name}“ hinzufügen',
    addSongsHint: 'Heruntergeladene Titel und Titel aus zusätzlichen Ordnern.',
    addTo: 'Zur Playlist hinzufügen',
    new: 'Neue Playlist …',
    removeTrack: 'Aus Playlist entfernen',
    added: {
      one: 'Zu „{name}“ hinzugefügt',
      other: '{count} Titel zu „{name}“ hinzugefügt',
    },
    alreadyIn: 'Bereits in „{name}“',
    addedSome: {
      one: '{count} Titel zu „{name}“ hinzugefügt, {already} bereits enthalten',
      other:
        '{count} Titel zu „{name}“ hinzugefügt, {already} bereits enthalten',
    },
    removedTrack: 'Aus „{name}“ entfernt',
    reorder: 'Neu anordnen',
    reorderHint:
      'Ziehe die Titel oder nutze die Pfeile und speichere dann die neue Reihenfolge.',
    reorderSave: 'Reihenfolge speichern',
    reordered: 'Reihenfolge gespeichert',
    reorderStale:
      'Jemand hat diese Playlist inzwischen geändert. Sie wurde neu geladen: Ordne sie erneut an.',
    moveUp: 'Nach oben',
    moveDown: 'Nach unten',
    moveTop: 'An den Anfang',
    moveBottom: 'Ans Ende',
    repeatTitle: 'Bereits in dieser Playlist',
    repeatBody: {
      one: 'Dieser Titel ist bereits in „{name}“. Erneut hinzufügen?',
      other:
        '{count} dieser Titel sind bereits in „{name}“. Erneut hinzufügen?',
    },
    repeatConfirm: 'Trotzdem hinzufügen',
    repeatCancel: 'Nicht hinzufügen',
    inPlaylist: 'Bereits hinzugefügt',
    hideTrack: 'In Playlist ausblenden',
    hiddenTrack: 'In „{name}“ ausgeblendet',
    hiddenTitle: {
      one: '{count} ausgeblendeter Titel',
      other: '{count} ausgeblendete Titel',
    },
    hiddenHint:
      'Titel, die du in dieser Playlist ausgeblendet hast. Sie bleiben draußen, wenn sie mit ihrer Quelle abgeglichen wird, und bleiben in deiner Bibliothek.',
    hiddenGone: 'Nicht mehr in deiner Bibliothek',
    unhide: 'Wieder anzeigen',
    unhidden: 'Wieder in „{name}“',
    unhiddenLater:
      'Er kommt zurück in „{name}“, sobald die Playlist herunterlädt, was ihr fehlt',
    created: '„{name}“ erstellt',
    rename: 'Umbenennen',
    renameTitle: 'Playlist umbenennen',
    renameHint:
      'Dadurch wird nur der Name der Playlist geändert, nicht die Titel.',
    renamed: 'In „{name}“ umbenannt',
    nothingYet: 'Noch keine Titel',
    nothingYetHint:
      'Hier erscheinen Titel, sobald der Download abgeschlossen ist.',
    nothingYetManualHint: 'Füge Titel aus deiner Bibliothek hinzu.',
    uploadCover: 'Cover hochladen',
    removeCover: 'Cover entfernen',
    coverSaved: 'Playlist-Cover gespeichert',
    coverRemoved: 'Playlist-Cover entfernt',
    coverInvalid: 'Wähle ein JPEG-, PNG- oder WebP-Bild aus.',
    coverTooLarge: 'Das Bild darf höchstens 10 MiB groß sein.',
  },
  track: {
    title: 'Titel',
    artist: 'Künstler',
    album: 'Album',
    trackNumber: 'Titelnummer',
    year: 'Jahr',
    releaseDate: 'Veröffentlichungsdatum',
    length: 'Länge',
    format: 'Format',
    size: 'Größe',
    added: 'Hinzugefügt',
    file: 'Datei',
  },
  handoff: {
    continueHere: 'Hier fortsetzen',
    moved: 'Wiedergabe an {device} übergeben',
    failed: 'Dieser Titel kann hier nicht fortgesetzt werden',
  },
  player: {
    unlockLayout: 'Player-Layout entsperren',
    lockLayout: 'Player-Layout sperren',
    resetLayout: 'Player-Layout zurücksetzen',
    resizeTrackSection: 'Größe der Titelinformationen ändern',
    resizeTransportSection: 'Größe der Wiedergabesteuerung ändern',
    nowPlaying: 'Wiedergabe',
    openNowPlaying: 'Wiedergabe öffnen',
    moreControls: 'Weitere Steuerelemente',
    closePlayer: 'Player schließen',
    closeNowPlaying: 'Wiedergabe schließen',
    queue: 'Warteschlange',
    upNext: 'Als Nächstes',
    hideUpNext: 'Als Nächstes ausblenden',
    showUpNext: 'Als Nächstes einblenden',
    lyrics: 'Songtexte',
    karaoke: 'Karaoke',
    karaokeWindow: 'In neuem Fenster öffnen',
    karaokeWindowBlocked:
      'Der Browser hat das neue Fenster blockiert. Erlaube Pop-ups für Downtify und versuche es erneut.',
    karaokeWaiting: 'Warte auf einen Song aus dem Downtify-Hauptfenster',
    fullscreen: 'Vollbild',
    details: 'Details',
    playing: 'Wird abgespielt',
    play: 'Abspielen',
    pause: 'Pausieren',
    previous: 'Vorheriger Titel',
    next: 'Nächster Titel',
    seek: 'Position',
    shuffle: 'Zufallswiedergabe',
    repeatOff: 'Wiederholung aus',
    repeatAll: 'Alles wiederholen',
    repeatOne: 'Titel wiederholen',
    volume: 'Lautstärke',
    mute: 'Stummschalten',
    unmute: 'Stummschaltung aufheben',
    playingFrom: {
      album: 'Wiedergabe aus Album',
      playlist: 'Wiedergabe aus Playlist',
      artist: 'Wiedergabe aus Künstlerprofil',
      library: 'Wiedergabe aus deiner Bibliothek',
      search: 'Wiedergabe aus Suche',
      podcast: 'Wiedergabe aus Podcast',
    },
    goToAlbum: 'Album',
    goToArtist: 'Künstler',
    clearUpcoming: 'Leeren',
    removeFromQueue: 'Aus Warteschlange entfernen',
    queueEnds: 'Nach diesem Titel endet die Warteschlange.',
    noLyrics: 'Für diesen Titel sind keine Songtexte vorhanden',
    noLyricsHint:
      'Aktiviere unter „Einstellungen“ die Option „Songtexte herunterladen“, um sie mit neuen Downloads zu speichern.',
    lyricsNotSynced:
      'Diese Songtexte sind nicht mit der Wiedergabe synchronisiert.',
    lyricsTiming: 'Liedtext-Timing anpassen',
    lyricsSooner: 'Liedtext früher zeigen',
    lyricsLater: 'Liedtext später zeigen',
    lyricsOffsetValue: '{value} s',
    lyricsOffsetHint:
      'Verschiebe den Liedtext, bis er zum Gesang passt, und speichere. Andere Player sehen die Änderung auch.',
    lyricsOffsetSave: 'Speichern',
    lyricsOffsetReset: 'Zurücksetzen',
    lyricsOffsetSaved: 'Liedtext-Timing gespeichert',
    lyricsOffsetFailed: 'Liedtext-Timing konnte nicht gespeichert werden',
    cannotPlay: 'Diese Datei kann nicht abgespielt werden.',
    sleepTimer: 'Sleeptimer',
    sleepMinutes: { one: 'In {count} Minute', other: 'In {count} Minuten' },
    sleepEndOfTrack: 'Am Ende dieses Titels',
    sleepEndOfTrackShort: 'Titelende',
    sleepOff: 'Timer ausschalten',
    minutesLeft: '{count} min',
    equalizer: 'Equalizer',
    equalizerOn: 'Ein',
    equalizerOff: 'Aus',
    experimental: 'Experimentell',
    experimentalHint:
      'Diese Funktion wird noch getestet und kann sich ändern oder in manchen Browsern fehlerhaft sein.',
    preset: 'Voreinstellung',
    presets: {
      flat: 'Neutral',
      bassBoost: 'Bassverstärkung',
      trebleBoost: 'Höhenverstärkung',
      vocal: 'Gesang',
      rock: 'Rock',
      electronic: 'Elektronisch',
      acoustic: 'Akustisch',
      custom: 'Benutzerdefiniert',
    },
    preamp: 'Vorverstärkung',
    preampShort: 'Pre',
    bandLabel: '{frequency} Hz',
    resetEqualizer: 'Zurücksetzen',
    equalizerHint:
      'Ziehe ein Frequenzband nach oben oder unten, um den Klang anzupassen. Doppelklick setzt es zurück.',
    headroomHint:
      'Die Lautstärke wurde um {amount} dB reduziert, damit verstärkte Frequenzbänder nicht verzerren.',
    clipWarning:
      'Bei einer Vorverstärkung über 0 dB können laute Passagen verzerren.',
    equalizerUnsupported: 'Dieser Browser unterstützt den Equalizer nicht.',
    equalizerError:
      'Der Equalizer konnte nicht gestartet werden. Die Wiedergabe wird ohne ihn fortgesetzt.',
  },
  monitor: {
    select: 'Auswählen',
    selectDone: 'Fertig',
    selectAllShown: 'Alle angezeigten auswählen',
    selectWatch: '{name} auswählen',
    selectedCount: { one: '{count} ausgewählt', other: '{count} ausgewählt' },
    selectRangeHint: 'Umschalt-Klick wählt einen Bereich',
    bulkInterval: 'Prüfintervall ändern auf…',
    bulkUpdated: {
      one: '{count} Überwachung geändert',
      other: '{count} Überwachungen geändert',
    },
    bulkChecking: {
      one: '{count} Überwachung wird geprüft…',
      other: '{count} Überwachungen werden geprüft…',
    },
    bulkStopped: {
      one: '{count} Überwachung beendet',
      other: '{count} Überwachungen beendet',
    },
    tableColumns: 'Spalten',
    resetTableColumns: 'Spalten zurücksetzen',
    releaseTypes: 'Veröffentlichungen',
    releaseTypesAtLeastOne:
      'Lass mindestens eine Veröffentlichungsart ausgewählt',
    release: { album: 'Alben', single: 'Singles', ep: 'EPs' },
    newOnly: 'Nur neue Veröffentlichungen',
    newOnlyHint:
      'Überspringe alle bisherigen Veröffentlichungen des Künstlers. Heruntergeladen werden nur Titel, die nach Beginn der Überwachung erscheinen.',
    newOnlyTurnOn:
      'Nach dem Speichern werden alle bisherigen Veröffentlichungen übersprungen. Nur spätere Veröffentlichungen werden heruntergeladen.',
    newOnlyTurnOff:
      'Nach dem Speichern werden die übersprungenen Veröffentlichungen beim nächsten Prüfen heruntergeladen.',
    newOnlyBadge: 'Nur neue',
    title: 'Playlist-Überwachung',
    subtitle:
      'Neue Titel aus diesen Playlists und von diesen Künstlern werden automatisch heruntergeladen.',
    interval: 'Prüfen alle',
    addFailed:
      'Dieser Link kann nicht überwacht werden. Prüfe ihn und versuche es erneut.',
    checkAll: 'Alle jetzt prüfen',
    checkNow: 'Jetzt prüfen',
    checking: '{name} wird geprüft …',
    filterAll: 'Alle',
    filterPlaylists: 'Playlists',
    filterArtists: 'Künstler',
    filterWanted: 'Gesucht',
    wantedSummary: 'Fehlend: {songs} in {releases}',
    wantedSongs: { one: '{count} Song', other: '{count} Songs' },
    wantedReleases: {
      one: '{count} Veröffentlichung',
      other: '{count} Veröffentlichungen',
    },
    wantedUpcoming: '{count} angekündigt',
    wantedUnchecked: {
      one: '{count} Veröffentlichung noch nicht geprüft',
      other: '{count} Veröffentlichungen noch nicht geprüft',
    },
    wantedCheckAll: 'Alle Künstler prüfen',
    wantedDownloadAll: 'Alle fehlenden herunterladen',
    wantedConfirmTitle: {
      one: '{count} fehlenden Song herunterladen?',
      other: '{count} fehlende Songs herunterladen?',
    },
    wantedConfirmUnchecked: {
      one: 'Dazu kommt, was in {count} noch nicht geprüften Veröffentlichung fehlt. Prüfe zuerst alle Künstler für eine genaue Anzahl.',
      other:
        'Dazu kommt, was in {count} noch nicht geprüften Veröffentlichungen fehlt. Prüfe zuerst alle Künstler für eine genaue Anzahl.',
    },
    wantedConfirmBody:
      'Die fehlenden Songs werden Künstler für Künstler heruntergeladen. Du kannst sie in der Warteschlange verfolgen.',
    wantedStop: 'Stopp',
    wantedChecking: 'Prüfe {done} von {total}: {name}',
    wantedDownloading: 'Lade herunter {done} von {total}: {name}',
    wantedFinished: {
      one: 'Fertig: {count} Künstler',
      other: 'Fertig: {count} Künstler',
    },
    wantedFailed: {
      one: '{count} fehlgeschlagen',
      other: '{count} fehlgeschlagen',
    },
    wantedSkipped: {
      one: '{count} übersprungen',
      other: '{count} übersprungen',
    },
    wantedStopped: 'Gestoppt',
    wantedStoppingDownload: 'Stoppe nach {name} …',
    wantedStoppingCheck: 'Stoppe …',
    wantedBusy: '„Alle prüfen“ oder „Alle herunterladen“ läuft bereits.',
    wantedNotChecked: 'Noch nicht geprüft: {names}',
    wantedMore: { one: 'und {count} weitere', other: 'und {count} weitere' },
    wantedUncheckedBadge: 'Noch nicht geprüft',
    wantedEmpty:
      'Nichts fehlt: Alle Künstler, die du beobachtest, sind vollständig.',
    wantedSearch: 'Künstler oder Veröffentlichungen suchen',
    wantedAllTypes: 'Alle Typen',
    filterPaused: 'Pausiert',
    sortAdded: 'Hinzugefügt am',
    sortName: 'Name',
    sortChecked: 'Zuletzt geprüft',
    sortInterval: 'Prüfhäufigkeit',
    sortSize: 'Größe',
    ascending: 'Aufsteigend',
    descending: 'Absteigend',
    colSource: 'Quelle',
    colChecks: 'Prüfungen',
    colLastChecked: 'Zuletzt geprüft',
    colSize: 'Größe',
    colActive: 'Aktiv',
    kindPlaylist: 'Playlist',
    kindArtist: 'Künstler',
    never: 'Noch nicht geprüft',
    releases: {
      one: '{count} Veröffentlichung',
      other: '{count} Veröffentlichungen',
    },
    pause: 'Pausieren',
    resume: 'Fortsetzen',
    stop: 'Überwachung beenden',
    watched: 'Wird überwacht',
    personalMixTitle: 'Ein Spotify-Mix, gemacht für eine Person',
    personalMixBody:
      'Daily Mixes, Dein Mix der Woche, Release Radar und die anderen „Für dich“-Playlists von Spotify zeigen deine Songs nur dir, wenn du angemeldet bist. Downtify liest Spotify ohne Konto und bekommt daher die Version, die Spotify nicht angemeldeten Personen zeigt – oft mit völlig anderen Songs. Um deine Version zu behalten, kopiere die Songs in eine eigene Playlist auf Spotify und nutze diese.',
    personalMixWatch: 'Trotzdem überwachen',
    personalMixBadge: 'Persönlicher Mix',
    companionQueued:
      'Der Spotify-Begleiter liest „{name}“ als Nächstes, danach wird geprüft',
    openSource: 'Original öffnen',
    everyMinutes: { one: 'Jede Minute', other: 'Alle {count} Minuten' },
    everyHours: { one: 'Jede Stunde', other: 'Alle {count} Stunden' },
    everyDays: { one: 'Jeden Tag', other: 'Alle {count} Tage' },
    everyWeeks: { one: 'Jede Woche', other: 'Alle {count} Wochen' },
    everyMonths: { one: 'Jeden Monat', other: 'Alle {count} Monate' },
    urlLabelPlaylist: 'Playlist-Link',
    urlLabelArtist: 'Künstler-Link',
    urlPlaceholderPlaylist:
      'Spotify-, Deezer- oder YouTube-Music-Playlist-Link einfügen',
    urlPlaceholderArtist: 'Künstlerlink einfügen oder Namen eingeben',
    searchArtists: 'Suchen',
    searchArtistsFor: 'Künstler namens „{name}“',
    searchArtistsHelp:
      'Prüfe das Foto und öffne im Zweifel das Profil, dann folge dem richtigen.',
    userLinkTitle: 'Das ist ein Spotify-Nutzerlink, kein Künstlerlink',
    userLinkBody:
      'open.spotify.com/user/… ist das Konto eines Hörers: Playlists, die jemand erstellt hat, nicht die Musik eines Künstlers. Downtify kann es nicht überwachen. Die Veröffentlichungen eines Künstlers stehen auf seiner Künstlerseite, open.spotify.com/artist/…, die jeder Künstler mit Musik auf Spotify hat.',
    userLinkYours: 'Dein Link',
    userLinkArtist: 'Künstlerlink',
    userLinkHint:
      'Suche stattdessen nach dem Namen und wähle den Künstler anhand des Fotos.',
    userLinkBack: 'Nein, zurück',
    userLinkSearch: 'Künstler suchen',
    watchPlaylist: 'Playlist überwachen',
    watchArtist: 'Künstler überwachen',
    explainerPlaylists:
      'Beim Hinzufügen einer Playlist wird zunächst alles heruntergeladen. Danach wird sie regelmäßig geprüft und neue Musik wird heruntergeladen.',
    explainerArtists:
      'Beim Hinzufügen eines Künstlers wird zunächst die gesamte Diskografie heruntergeladen. Danach wird regelmäßig nach neuen Veröffentlichungen gesucht und diese werden heruntergeladen.',
    explainerArtistsNewOnly:
      'Beim Hinzufügen eines Künstlers wird zunächst nichts heruntergeladen. Danach wird regelmäßig nach neuen Veröffentlichungen der ausgewählten Arten gesucht und diese werden heruntergeladen.',
    emptyPlaylistsTitle: 'Noch keine Playlists überwacht',
    emptyPlaylistsBody:
      'Füge oben einen Playlist-Link ein, um sie synchron zu halten.',
    emptyArtistsTitle: 'Noch keine Künstler überwacht',
    emptyArtistsBody:
      'Füge oben einen Künstlerlink ein, um neue Veröffentlichungen automatisch herunterzuladen.',
    searchPlaceholder: 'Nach Name oder Link filtern',
    colPlaylist: 'Playlist',
    colArtist: 'Künstler',
    sortReleases: 'Anzahl der Veröffentlichungen',
    isArtistLink: 'Das ist ein Künstlerlink.',
    isPlaylistLink: 'Das ist ein Playlist-Link.',
    addUnderArtists: 'Unter „Künstler“ hinzufügen',
    addUnderPlaylists: 'Unter „Playlists“ hinzufügen',
    checkingAllPlaylists: 'Alle aktiven Playlists werden geprüft …',
    checkingAllArtists: 'Alle aktiven Künstler werden geprüft …',
    edit: 'Bearbeiten',
    editTitle: 'Überwachung bearbeiten',
    link: 'Link',
    copyLink: 'Link kopieren',
    linkCopied: 'Link kopiert',
    undoLink: 'Linkänderung rückgängig machen',
    editLinkHintPlaylist:
      'Ein weiterer Link zu derselben Playlist aktualisiert nur die Adresse. Ein Link zu einer anderen Playlist ändert das Ziel dieser Überwachung: Sie wird von Grund auf geprüft, bereits vorhandene Titel werden aber nicht erneut heruntergeladen.',
    editLinkHintArtist:
      'Ein weiterer Link zu demselben Künstler aktualisiert nur die Adresse. Ein Link zu einem anderen Künstler ändert das Ziel dieser Überwachung: Seine Veröffentlichungen werden von Grund auf geprüft, bereits vorhandene Titel werden aber nicht erneut heruntergeladen.',
    linkRequired: 'Füge einen Link ein',
    needArtistLink:
      'Diese Überwachung folgt einem Künstler - füge einen Künstlerlink ein.',
    needPlaylistLink:
      'Diese Überwachung folgt einer Playlist - füge einen Playlist-Link ein.',
    activeOn: 'Wird planmäßig geprüft',
    activeOff: 'Pausiert',
    added: 'Hinzugefügt',
    save: 'Speichern',
    saved: 'Überwachung aktualisiert',
    retargeted: '{name} wird jetzt überwacht',
    filterCantRead: 'Nicht lesbar',
    cantRead: 'Nicht lesbar',
    cantReadLine:
      '{reason}. Die letzten {count} Prüfungen sind gescheitert, daher bekommt diese Beobachtung keine neuen Titel, bis sie wieder gelesen werden kann.',
    cantReadTitle:
      '{reason}. {count} Prüfungen in Folge gescheitert (zuerst {when}); die Beobachtung bekommt keine neuen Titel, bis sie gelesen werden kann. Fehler: {error}',
  },
  artistReleases: {
    title: 'Veröffentlichungen',
    hint: 'Alles, was YouTube Music, Deezer und MusicBrainz für diesen Künstler listen, Stand der letzten Prüfung, und was deine Bibliothek davon hat. Schalte eine Veröffentlichung ein, um sie auch dann herunterzuladen, wenn ihr Typ nicht beobachtet wird, oder aus, damit sie nicht mehr heruntergeladen wird (Vorhandenes bleibt).',
    empty: 'Noch keine Veröffentlichungen',
    emptyHint: 'Sie erscheinen nach der nächsten Prüfung.',
    summary:
      '{complete} vollständig · {partly} teilweise · {missing} noch leer',
    kinds: 'Von MusicBrainz auch herunterladen',
    kindsHint:
      'Arten von Veröffentlichungen, die nur MusicBrainz unterscheidet. Mixtapes und Soundtracks sind eigene Musik des Künstlers; Live-Alben, Compilations und Remixe wiederholen sie meist. Nur für diesen Künstler.',
    byYou: 'von dir gesetzt',
    switch: '{name} herunterladen',
    switchedOn: '{name} eingeschaltet',
    switchedOff: '{name} ausgeschaltet',
    noneHere: 'Hier ist nichts.',
    check: 'Prüfen, was ich habe',
    checking: 'Titellisten werden gelesen: {done} von {total}…',
    checkDone: 'Fertig: {count} Titellisten gelesen, {failed} fehlgeschlagen',
    checkHint:
      'Liest die Titelliste jeder Veröffentlichung und vergleicht sie mit deiner ganzen Bibliothek, sodass auch Alben zählen, die du schon vor der Beobachtung hattest. Es wird nichts heruntergeladen. Bei großen Künstlern langsam: MusicBrainz erlaubt eine Anfrage pro Sekunde.',
    tracks: 'Titel von {name}',
    tracksNotRead:
      'Titelliste noch nicht gelesen: drücke „Prüfen, was ich habe“.',
    trackHave: 'In deiner Bibliothek',
    trackMissing: 'Fehlt',
    downloadMissing: 'Fehlendes herunterladen',
    downloadMissingCount: '{count} fehlende herunterladen',
    missingTitle: 'Fehlendes herunterladen?',
    missingBody: {
      one: 'Fehlende Songs: {tracks}, aus 1 Veröffentlichung, die die Beobachtung herunterlädt. Songs, die schon in deiner Bibliothek sind, werden verknüpft, nicht erneut heruntergeladen.',
      other:
        'Fehlende Songs: {tracks}, aus {count} Veröffentlichungen, die die Beobachtung herunterlädt. Songs, die schon in deiner Bibliothek sind, werden verknüpft, nicht erneut heruntergeladen.',
    },
    missingBodyUnread: {
      one: 'Fehlende Songs: {tracks}, aus 1 Veröffentlichung, die die Beobachtung herunterlädt, dazu alle aus Veröffentlichungen, deren Titelliste noch nicht gelesen wurde ({unread}). Songs, die schon in deiner Bibliothek sind, werden verknüpft, nicht erneut heruntergeladen.',
      other:
        'Fehlende Songs: {tracks}, aus {count} Veröffentlichungen, die die Beobachtung herunterlädt, dazu alle aus Veröffentlichungen, deren Titelliste noch nicht gelesen wurde ({unread}). Songs, die schon in deiner Bibliothek sind, werden verknüpft, nicht erneut heruntergeladen.',
    },
    missingConfirm: 'Herunterladen',
    missingStarted:
      'Fehlendes wird heruntergeladen: verfolge es in der Warteschlange',
    busy: 'Dieser Künstler wird gerade geprüft: verfolge es in der Warteschlange.',
    missingHint:
      'Fehlendes herunterladen geht jede eingeschaltete Veröffentlichung durch und lädt die Songs, die du nicht hast; schalte eine Veröffentlichung zuerst ein, um sie einzubeziehen.',
    kind: {
      mixtape: 'Mixtapes',
      soundtrack: 'Soundtracks',
      live: 'Live-Alben',
      compilation: 'Compilations',
      remix: 'Remixe',
      'dj-mix': 'DJ-Mixe',
      demo: 'Demos',
    },
    section: {
      album: 'Alben',
      mixtape: 'Mixtapes',
      ep: 'EPs',
      single: 'Singles',
      other: 'Live, Compilations und Remixe',
    },
    filter: {
      all: 'Alle',
      missing: 'Herunterzuladen',
      upcoming: 'Demnächst',
      partly: 'Teilweise da',
      complete: 'Vollständig',
      not_watched: 'Nicht beobachtet',
      off: 'Ausgeschaltet',
      not_own: 'Gastauftritte',
    },
    state: {
      complete: 'Vollständig · {have}/{total}',
      partly: 'Teilweise · {have}/{total}',
      missing: 'Herunterzuladen',
      upcoming: 'Erscheint {date}',
      upcomingNoDate: 'Erscheint bald',
      skipped: 'Vor der Beobachtung erschienen',
      not_watched: 'Nicht beobachtet',
      off: 'Aus',
      not_own: 'Gastauftritt oder Bootleg',
    },
  },
  watchProgress: {
    title: 'Download-Fortschritt',
    titleArtists: 'Beobachtete Künstler: Download-Fortschritt',
    titlePlaylists: 'Beobachtete Playlists: Download-Fortschritt',
    colProgress: 'Fortschritt',
    done: 'Heruntergeladen',
    toGo: 'Noch offen',
    failed: 'Fehlgeschlagen',
    summary:
      '{done} von {total} Titeln heruntergeladen · {complete} von {watches} Beobachtungen vollständig',
    tooltip:
      '{done} von {total} Titeln heruntergeladen · {toGo} noch offen · {failed} fehlgeschlagen',
    failedShort: '{count} fehlgeschlagen',
    failedHint:
      'Keine Quelle hatte diese Titel bisher. Die Beobachtungen versuchen es später erneut; öffne in der Warteschlange die Liste „Fehlt noch“, um es jetzt zu versuchen.',
    unread: 'Noch nicht gezählte Veröffentlichungen: {count}',
    unreadHint:
      'Ihre Titellisten wurden noch nicht gelesen, die Gesamtzahl kann also noch steigen. „Alle Künstler prüfen“ im Tab „Gesucht“ liest sie, ohne etwas herunterzuladen.',
    repeats: 'Mehr als einmal heruntergeladene Titel: {count}',
    repeatsHint:
      'Ein paar sind normal (eine gelöschte und neu geladene Datei). Viele bei einer Beobachtung können bedeuten, dass sie immer wieder dieselben Titel herunterlädt.',
    filterFailing: 'Fehlschlagende Titel',
    sortProgress: 'Fortschritt',
    sortFailed: 'Fehlgeschlagene Titel',
    loadFailed: 'Der Fortschritt konnte nicht geladen werden.',
  },
  watchStats: {
    colActivity: 'Aktivität',
    colStorage: 'Speicher',
    period: 'Zeitraum',
    days: { one: '{count} Tag', other: '{count} Tage' },
    totalNew: { one: 'Neu am letzten Tag', other: 'Neu in {count} Tagen' },
    totalSongs: 'Titel aus Überwachungen',
    totalSize: 'Auf dem Datenträger',
    totalShared: 'In mehreren Überwachungen',
    statsFailed: 'Die Statistiken konnten nicht geladen werden.',
    rateWeekShort: '{rate}/Woche',
    sharedShort: '+{count} geteilt',
    activityTooltip:
      '{added} neu in den letzten {count} Tagen · {rate} pro Woche · {trend}',
    storageTooltip:
      '{unique} nur in dieser Überwachung · {shared} mit anderen Überwachungen geteilt',
    sortActivity: 'Letzte Aktivität',
    sortRate: 'Durchschnittliches Tempo',
    sortGrowth: 'Speicherzuwachs',
    sortStorage: 'Eigener Speicher',
    sortContributed: 'Heruntergeladene Titel',
    details: 'Aktivität und Titel',
    openInLibrary: 'In der Bibliothek öffnen',
    notFound: 'Überwachung nicht gefunden',
    notFoundHint:
      'Sie wurde vielleicht entfernt oder gehört zu einem anderen Konto.',
    since: 'Überwacht seit {date}',
    tileSongs: 'Titel auf dem Datenträger',
    tileDownloaded: 'Von ihr heruntergeladen',
    tileLinked: 'Schon in der Bibliothek',
    tileUnique: 'Nur in dieser Überwachung',
    tileUniqueHint: {
      one: '{count} Titel, den keine andere Überwachung hat',
      other: '{count} Titel, die keine andere Überwachung hat',
    },
    tileShared: 'Geteilt',
    tileSharedHint: '{size}, auch in anderen Überwachungen, einmal gespeichert',
    tileFailing: 'Fehlgeschlagen',
    unknownNote: {
      one: '{count} Titel wurde hinzugefügt, bevor Downtify festhielt, wie Titel in eine Überwachung kommen.',
      other:
        '{count} Titel wurden hinzugefügt, bevor Downtify festhielt, wie Titel in eine Überwachung kommen.',
    },
    missingNote: {
      one: '{count} Titel, den diese Überwachung erfasst hat, ist nicht mehr auf dem Datenträger.',
      other:
        '{count} Titel, die diese Überwachung erfasst hat, sind nicht mehr auf dem Datenträger.',
    },
    activityTitle: 'Aktivität',
    activityHint:
      'Neue Titel, die sie hinzugefügt hat: nicht die, die schon in deiner Bibliothek waren, und nicht die ihrer ersten Prüfung.',
    newSongsLabel: {
      one: 'neuer Titel hinzugefügt',
      other: 'neue Titel hinzugefügt',
    },
    rateDay: 'Pro Tag',
    rateWeek: 'Pro Woche',
    rateMonth: 'Pro Monat',
    trendUp: 'Fügt zuletzt mehr hinzu',
    trendDown: 'Fügt zuletzt weniger hinzu',
    trendSteady: 'Gleichmäßiges Tempo',
    trendIdle: 'Zuletzt nichts Neues',
    trendNew: 'Noch zu neu',
    periodGrowth: '{size} neues Audio',
    periodLinked: {
      one: '{count} weiterer war schon in deiner Bibliothek',
      other: '{count} weitere waren schon in deiner Bibliothek',
    },
    periodInitial: {
      one: '{count} kam mit ihrer ersten Prüfung',
      other: '{count} kamen mit ihrer ersten Prüfung',
    },
    periodUnknown: {
      one: '{count} davon wurde erfasst, bevor Downtify festhielt, wie',
      other: '{count} davon wurden erfasst, bevor Downtify festhielt, wie',
    },
    barsPerDay: 'Neue Titel pro Tag',
    barsPerWeek: 'Neue Titel pro Woche',
    providersTitle: 'Woher das Audio kam',
    failuresTitle: {
      one: '{count} Titel schlägt immer wieder fehl',
      other: '{count} Titel schlagen immer wieder fehl',
    },
    failuresClear: 'Leeren',
    failuresClearHint:
      'Leeren beginnt die Liste neu, nachdem du eine Einstellung geändert hast; Songs, die weiter scheitern, erscheinen bei der nächsten Prüfung wieder.',
    attempts: { one: '{count} Versuch', other: '{count} Versuche' },
    lastTried: 'zuletzt versucht {when}',
    songsTitle: 'Titel aus dieser Überwachung',
    songsHint:
      'Neueste zuerst, auch Titel, die die Playlist inzwischen verlassen haben. Wähle welche aus, um sie abzuspielen, zu einer Playlist hinzuzufügen oder zu löschen.',
    filter: {
      all: 'Alle',
      recent: { one: 'Letzter Tag', other: 'Letzte {count} Tage' },
      downloaded: 'Von ihr heruntergeladen',
      linked: 'Schon in der Bibliothek',
      unknown: 'Vor der Erfassung',
    },
    noSongs: 'Keine Titel dieser Überwachung auf dem Datenträger',
    noSongsHint:
      'Sie erscheinen hier, sobald eine Prüfung sie herunterlädt oder in deiner Bibliothek findet.',
    nextTry: 'nächster Versuch {when}',
    nextTryNextCheck: 'wird bei der nächsten Prüfung erneut versucht',
  },
  origin: {
    menu: 'Woher er kommt',
    title: 'Woher dieser Titel kommt',
    body: 'Die Playlist-Überwachungen, die ihn in deine Bibliothek gebracht haben.',
    failed: 'Die Herkunft dieses Titels konnte nicht geladen werden.',
    firstTitle: 'Zuerst heruntergeladen von',
    none: 'Keine Überwachung hat ihn heruntergeladen: Er wurde von Hand geladen oder bevor Downtify das festhielt.',
    otherAccount: 'Eine Überwachung eines anderen Kontos',
    backfill: 'Erste Prüfung',
    estimated: 'Vermutlich',
    gone: 'Diese Überwachung wurde entfernt oder folgt jetzt einem anderen Link.',
    watchesTitle: {
      one: 'In {count} Überwachung',
      other: 'In {count} Überwachungen',
    },
    noWatches: 'Gerade hat ihn keine Überwachung.',
    others: {
      one: '{count} davon gehört zu einem anderen Konto.',
      other: '{count} davon gehören zu anderen Konten.',
    },
    oneFile: 'Es ist eine Datei: Alle Überwachungen zeigen auf dieselbe Kopie.',
    outcome: {
      downloaded: 'Hat ihn geladen',
      linked: 'Schon in der Bibliothek',
      unknown: 'Vor der Erfassung',
    },
  },
  sharing: {
    title: '„{name}“ teilen',
    hint: 'Wer sie bekommt, kann sie abspielen, ihr folgen und eine Kopie speichern. Titel hinzufügen oder entfernen kann nur, wem du das Bearbeiten erlaubst.',
    private: 'Privat',
    privateHint: 'Nur du kannst sie sehen.',
    shared: 'Bestimmte Personen',
    sharedHint: 'Wähle, wer sie sehen darf.',
    public: 'Öffentlich',
    publicHint: 'Alle auf diesem Server können sie sehen.',
    noOtherUsers: 'Es gibt keine weiteren Konten zum Teilen.',
    findUser: 'Person suchen',
    loadingUsers: 'Personen werden geladen…',
    saved: {
      private: '„{name}“ ist wieder privat',
      shared: '„{name}“ geteilt',
      public: '„{name}“ ist jetzt öffentlich',
    },
    share: 'Teilen…',
    new: 'Neu',
    following: 'Folge ich',
    follow: 'Folgen',
    unfollow: 'Nicht mehr folgen',
    followed: 'Du folgst jetzt „{name}“',
    unfollowed: 'Du folgst „{name}“ nicht mehr',
    saveCopy: 'Kopie speichern',
    copied: 'Kopie als „{name}“ gespeichert',
    open: 'Öffnen',
    detach: 'Von der Quelle lösen',
    detachTitle: '„{name}“ von der Quelle lösen?',
    detachBody:
      'Du kannst dann Titel hinzufügen und entfernen. Die Titel bleiben, wie sie sind, aber Downtify hält die Playlist nicht mehr mit Spotify oder YouTube Music abgeglichen und entfernt ihre Überwachung, falls vorhanden.',
    detached: '„{name}“ kann jetzt bearbeitet werden',
    by: 'von {owner}',
    sharedWithCount: {
      one: 'Mit {count} Person geteilt',
      other: 'Mit {count} Personen geteilt',
    },
    sharedWithMe: 'Mit mir geteilt',
    sharedWithMeHint:
      'Playlists, die andere mit dir geteilt haben. Du kannst sie abspielen und, wo es der Besitzer erlaubt, Titel hinzufügen oder entfernen.',
    publicPlaylists: 'Öffentliche Playlists',
    publicPlaylistsHint:
      'Mit allen auf diesem Server geteilt. Folge einer, um sie in der Seitenleiste zu behalten.',
    navTitle: 'Mit dir geteilt',
    showMore: '{count} weitere anzeigen',
  },
  settings: {
    apps: 'Apps',
    title: 'Einstellungen',
    subtitle: 'So findet, lädt und versieht Downtify deine Musik mit Tags.',
    sections: 'Bereiche',
    general: 'Allgemein',
    sources: 'Audioquellen',
    files: 'Downloads und Dateien',
    tags: 'Tags und Songtexte',
    library: 'Bibliothek',
    about: 'Über',
    unsaved: 'Du hast ungespeicherte Änderungen',
    save: 'Änderungen speichern',
    discard: 'Verwerfen',
    saved: 'Einstellungen gespeichert',
    required: 'Erforderlich',
    reset: 'Zurücksetzen',
    custom: 'Benutzerdefinierter Wert',
    leaveTitle: 'Ungespeicherte Änderungen verwerfen?',
    leaveBody:
      'Deine Änderungen an den Einstellungen wurden nicht gespeichert.',
    appearance: 'Darstellung',
    theme: 'Design',
    themeHint: '„System“ übernimmt den Hell- oder Dunkelmodus deines Geräts.',
    themeDark: 'Dunkel',
    themeLight: 'Hell',
    themeSystem: 'System',
    language: 'Sprache',
    languageHint: 'Wird für die gesamte Benutzeroberfläche verwendet.',
    playerGroup: 'Player',
    showLyrics: 'Songtexte im Player anzeigen',
    showLyricsHint:
      'Deaktiviere die Option, um das Songtextfeld, die Schaltfläche und den Tastaturkurzbefehl auszublenden. Songtexte bleiben in deinen Dateien und werden weiterhin heruntergeladen.',
    playVideos: 'Musikvideos abspielen',
    playVideosHint:
      'Hat ein Song ein Musikvideo, zeigt „Wiedergabe“ es abgedunkelt und ohne Ton im Hintergrund – Cover, Songtext und Song bleiben, wie sie sind.',
    musicVideosGroup: 'Musikvideos',
    musicVideos: 'Musikvideos herunterladen',
    musicVideosHint:
      'Speichert das offizielle Musikvideo jedes heruntergeladenen Songs im selben Ordner, für Plex, Jellyfin und den Player. Videos werden nacheinander nach dem Song geholt, bis 1080p.',
    musicVideoName: 'Dateiname des Videos',
    musicVideoNameHint:
      'Ohne Endung. Variablen: {variables}. Standard ist der Dateiname des Songs plus „-video“ – so verknüpft Plex ein Video mit seinem Titel.',
    musicVideoFormat: 'Videoformat',
    musicVideoFormatHint:
      'MP4 läuft überall. Wähle MKV, wenn dein Medienserver MP4-Videos als Songs auflistet.',
    searchGroup: 'Suche',
    searchPlaceholder: 'Einstellungen durchsuchen',
    searchLabel: 'Einstellungen durchsuchen',
    searchClear: 'Suche leeren',
    searchLoading: 'Suche…',
    searchNothing: 'Nichts in den Einstellungen passt zu „{query}“',
    playlistsGroup: 'Playlists',
    showPublicPlaylists: 'Öffentliche Playlists anzeigen',
    showPublicPlaylistsHint:
      'Listet öffentliche Playlists anderer in der Bibliothek auf. Playlists, denen du folgst, erscheinen immer.',
    allowPlaylistSharing: 'Nutzern das Teilen von Playlists erlauben',
    allowPlaylistSharingHint:
      'Nutzer können ihre Playlists mit anderen teilen oder öffentlich machen. Ausgeschaltet bleiben alle geteilten Playlists verborgen, bis du es wieder einschaltest.',
    perUserLibrary: 'Jeder Benutzer hat seine eigene Bibliothek',
    perUserLibraryHint:
      'Benutzer sehen nur die Songs, die sie heruntergeladen haben, und die der Playlists, die sie öffnen dürfen. Admins sehen weiterhin alles. Songs, die niemand über Downtify heruntergeladen hat (von Hand in den Ordner gelegt), sehen dann nur Admins.',
    searchAlbums: 'Alben in Suchergebnissen anzeigen',
    searchAlbumsHint:
      'Suche auch nach Alben und biete die Möglichkeit, das gesamte Album herunterzuladen.',
    shortcutsGroup: 'Tastatur',
    shortcutsHint: 'Steuere die Wiedergabe und navigiere ohne Maus.',
    showShortcuts: 'Tastenkürzel anzeigen',
    sourcesTitle: 'Audioquellen',
    sourcesHint:
      'Jeder Titel wird nacheinander bei den aktivierten Quellen gesucht, bis ein Treffer gefunden wird.',
    sourcesOwnServersOnly:
      'Nur deine eigenen Server sind an: Ein Song, den sie nicht haben, schlägt fehl, statt von YouTube zu kommen. Schalte YouTube Music wieder ein, um es als Ausweichquelle zu nutzen.',
    moveUp: 'Nach oben',
    moveDown: 'Nach unten',
    sourceSlskd: 'Soulseek (slskd)',
    sourceSlskdHint: 'Dein eigener slskd-Server - oft verlustfrei',
    sourceYtm: 'YouTube Music',
    sourceYtmHint: 'Beste Metadaten-Übereinstimmungen',
    sourceYt: 'YouTube',
    sourceYtHint: 'Ersatzquelle für Titel, die auf YouTube Music fehlen',
    sourceSoundcloud: 'SoundCloud',
    sourceSoundcloudHint:
      'Uploads, die anderswo fehlen, und der Titel selbst bei SoundCloud-Links',
    sourceNeedsTitle: 'Was jede Quelle braucht',
    sourceNeedsSlskd:
      'slskd: ein eigener slskd-Server, verbunden mit dem kostenlosen Soulseek-Netz. Kein Abo; die Qualität ist, was Leute teilen, oft FLAC oder MP3 320.',
    sourceNeedsDeemix:
      'Deemix: ein eigener Deemix-Server und ein eigenes Deezer-Konto. Ein kostenloses Konto bekommt nur MP3 128 kbit/s; MP3 320 und FLAC brauchen ein bezahltes Deezer-Abo. Downtify stellt keins bereit und umgeht keins.',
    sourceNeedsYoutube:
      'YouTube Music und YouTube: nichts einzurichten. Der Ton ist verlustbehaftet (etwa 128–160 kbit/s).',
    sourceNeedsSoundcloud:
      'SoundCloud: nichts einzurichten, kein Konto. Streams haben meist 128–160 kbit/s.',
    sourceNeedsCover:
      'Egal welche Quelle: Eingebettet wird das Cover, das Downtify für den Song lädt (Einstellungen → Downloads → Covergröße).',
    deemixTitle: 'Deemix',
    deemixHint:
      'Download from your own Deemix server. Requested quality requires the matching Deezer entitlement.',
    deemixEnabled: 'Use Deemix',
    deemixInPlace:
      'Keep audio, artwork and lyrics in the shared Deemix folder, without rewriting its tags. Configure a private ARL file on the server; do not paste it here.',
    deemixUrl: 'Deemix server URL',
    deemixRemote: 'Download folder inside Deemix',
    deemixLocal: 'Same folder inside Downtify (read-only is supported)',
    deemixQuality: 'Audio quality',
    slskdTitle: 'slskd',
    slskdFormats: 'Formatpriorität',
    slskdFormatsHint:
      'Kommagetrennte Dateiendungen, zuerst die höchste Priorität (z. B. flac, mp3).',
    slskdMinBitrate: 'Minimale Bitrate für verlustbehaftete Formate',
    slskdMinBitrateHint:
      'Verlustbehaftete Dateien mit niedrigerer gemeldeter Bitrate werden übersprungen. Dateien ohne Angabe bleiben erlaubt, außer die strikte Formatpriorität ist an. Im strikten Modus ist FLAC ausgenommen.',
    slskdAttempts: 'Kandidatenversuche',
    slskdAttemptsHint:
      'Im strikten Modus wird diese Anzahl je Format versucht, sonst insgesamt.',
    slskdStrictPriority: 'Strikte Formatpriorität',
    slskdStrictPriorityHint:
      'Formate der Reihe nach versuchen und Treffer innerhalb jedes Formats bewerten.',
    slskdWhitelist: 'Nur aufgeführte Formate zulassen',
    slskdWhitelistHint:
      'Ergebnisse mit einer nicht aufgeführten Dateiendung ablehnen.',
    slskdHint:
      'Lade Musik über deinen slskd-Server von Soulseek herunter. Nicht gefundene Titel werden bei der nächsten Quelle gesucht.',
    slskdEnabled: 'slskd verwenden',
    slskdEnabledHint:
      'Dazu werden die Server-URL und ein API-Schlüssel benötigt.',
    slskdUrl: 'Server-URL',
    slskdKey: 'API-Schlüssel',
    slskdFolder: 'slskd-Downloadordner',
    slskdFolderHint:
      'Der Pfad innerhalb des Downtify-Containers, nicht auf dem Host.',
    slskdTimeout: 'Gesamtzeitlimit',
    slskdQueuedTimeout: 'Zeitlimit in Warteschlange',
    slskdTimeoutHint:
      'Wie lange ein Download dauern darf, bevor der nächste Kandidat versucht wird.',
    slskdQueuedTimeoutHint:
      'Wie lange in der Upload-Warteschlange eines anderen Nutzers gewartet wird, bevor es weitergeht.',
    slskdProfile: 'Qualitätsprofil',
    slskdProfileHint:
      'Ein Ausgangspunkt für die Formatliste. Passe beliebige Felder unten an.',
    slskdProfileDefault: 'Standard',
    slskdProfileLossless: 'Verlustfrei zuerst',
    slskdProfileLossy: 'Nur verlustbehaftet',
    slskdAdvanced: 'Qualität und Abgleich feinabstimmen',
    slskdAdvancedHint:
      'Zusätzliche Bitrate-Regeln, Kandidatenversuche und Zeitlimits. Ausgeschaltet werden die zusätzlichen Bitrate-Regeln nicht verwendet.',
    slskdUnknownBitrate: 'Dateien ohne angegebene Bitrate',
    slskdUnknownBitrateHint:
      'Manche Soulseek-Nutzer geben keine Bitrate an. Standard lehnt diese nur im strikten Modus mit Mindestbitrate ab.',
    slskdUnknownAuto: 'Standard',
    slskdUnknownAllow: 'Erlauben',
    slskdUnknownReject: 'Ablehnen',
    slskdPreferBitrate: 'Höchste Bitrate zuerst versuchen',
    slskdPreferBitrateHint:
      'Unter ausreichend passenden Dateien mit der besten Qualität beginnen statt mit dem ähnlichsten Dateinamen.',
    slskdFormatFloors: 'Mindestbitrate pro Format',
    slskdFormatFloorsHint:
      'Leer lassen, um das Minimum oben zu verwenden. Effiziente Formate wie AAC (m4a) und Opus klingen schon bei niedrigeren Bitraten gut als MP3.',
    slskdMaxBitrate: 'Maximale Bitrate',
    slskdMaxBitrateHint:
      '0 erlaubt alles. Etwa 400 überspringt verlustfreies Audio in .m4a-Dateien (ALAC) und hält Dateien klein.',
    slskdInPlace: 'Dateien im slskd-Ordner belassen',
    slskdInPlaceHint:
      'Ein: Dateien am Speicherort taggen und behalten. Aus: in Downloads kopieren und taggen; die Quelle wird erst nach erfolgreichem Import entfernt. Bei Fehlern bleibt sie erhalten.',
    slskdKeepCover: 'Eigenes Cover der Datei behalten, wenn es größer ist',
    slskdKeepCoverHint:
      'Geteilte Dateien enthalten oft das Album-Cover in voller Größe. An: Eine slskd-Datei behält ihr Cover, wenn es größer ist als das, das Downtify lädt (Spotify, YouTube Music). Aus: Das geladene Cover ersetzt es immer.',
    youtubeTitle: 'YouTube',
    cookies: 'YouTube-Cookies',
    cookiesHint:
      'Manche Titel - insbesondere solche mit expliziten Inhalten - lassen sich nur mit einem angemeldeten Erwachsenen-Konto abspielen. Lade eine cookies.txt-Datei hoch, die aus einem bei YouTube angemeldeten Browser exportiert wurde.',
    cookiesOn: 'Eingerichtet',
    cookiesUpload: 'cookies.txt hochladen',
    cookiesReplace: 'Ersetzen',
    cookiesUpdated: 'Aktualisiert {when}',
    cookiesSaved: 'Cookies gespeichert',
    cookiesDeleteTitle: 'Gespeicherte cookies.txt löschen?',
    cookiesLocked:
      'Über die Umgebungsvariable DOWNTIFY_COOKIES_FILE festgelegt.',
    cookiesEnvMissing:
      'Diese Datei ist im Container nicht vorhanden - prüfe den Pfad und das eingebundene Volume.',
    cookiesCheck: 'Jetzt prüfen',
    cookiesChecked: 'geprüft {when}',
    cookiesStateValid: 'Angemeldet',
    cookiesStateSignedOut: 'Abgemeldet',
    cookiesStateNoAccount: 'Kein Konto',
    cookiesStateError: 'Prüfung fehlgeschlagen',
    cookiesStateUnknown: 'Noch nicht geprüft',
    cookiesBotCheck: 'Bot-Prüfung {when}',
    cookiesSignedOutHint:
      'YouTube akzeptiert diese Cookies nicht mehr. Melde dich in einem privaten Fenster bei YouTube an, exportiere eine neue cookies.txt, schließe das Fenster und lade die Datei hier hoch.',
    cookiesKeepAliveHint:
      'Downtify hält diese Cookies angemeldet, indem es sie alle paar Minuten erneuert. Exportiere sie aus einem privaten Fenster und schließe es danach: Ein offener Browser-Tab rotiert sie und meldet diese Kopie ab.',
    audioGroup: 'Audio',
    format: 'Format',
    formatHint:
      'Von YouTube heruntergeladene Dateien werden in dieses Format konvertiert.',
    formatOriginal: 'Original',
    formatOriginalHint:
      'Den besten verfügbaren Audiostream ohne erneute Kodierung beibehalten. Die Dateiendung hängt von der Quelle ab.',
    bitrate: 'Qualität',
    bitrateHint: 'Bitrate für verlustbehaftete Formate.',
    bitrateLossless: 'Wird für verlustfreies FLAC nicht verwendet.',
    bitrateOriginal:
      'Wird beim Beibehalten des Originalformats nicht verwendet.',
    avoidFormats: 'Zu meidende Formate',
    avoidFormatsHint:
      'Downloads bringen nie eine Datei in diesen Formaten in deine Bibliothek. slskd überspringt sie und sucht eine andere Datei; liefert eine Quelle trotzdem eine, gilt das als nichts gefunden, und die nächste Quelle wird versucht. Dein Download-Format kann keines davon sein.',
    avoidFormatsLocked: 'Dein Download-Format kann nicht gemieden werden',
    verifyAudio: 'Heruntergeladenes Audio prüfen',
    verifyAudioHint:
      'Jeder von YouTube oder SoundCloud heruntergeladene Titel wird einmal dekodiert. Kam das Audio beschädigt an – falsche Länge oder Dekodierfehler –, wird stattdessen das nächstbeste Format heruntergeladen. Dauert pro Titel einen Moment.',
    filesGroup: 'Dateien',
    template: 'Dateiname',
    templateHint: 'Verwende /, um Ordner zu erstellen.',
    templatePreview: 'Beispiel:',
    byArtist: 'Nach Künstler sortieren',
    byArtistHint:
      'Speichere Titel in einem Ordner pro Künstler - auch Playlist-Titel.',
    byAlbum: 'Nach Album sortieren',
    byAlbumHint:
      'Speichere Titel in einem Ordner pro Album. Zusammen mit „Nach Künstler sortieren“ ergibt sich Künstler/Album.',
    matchFolderCase:
      'Ordner und Dateinamen unabhängig von Groß-/Kleinschreibung wiederverwenden',
    matchFolderCaseHint:
      'Auf einem Datenträger, der Groß- und Kleinschreibung unterscheidet, landet ein neuer Download in einem vorhandenen Ordner, dessen Name sich nur darin unterscheidet („LINKIN PARK“ in „Linkin Park“), statt einen zweiten anzulegen, und eine Datei, deren Name sich nur darin unterscheidet, gilt als Datei des Songs, statt ihn ein zweites Mal zu speichern. Tags bleiben unverändert.',
    overwrite: 'Bei vorhandener Datei erneut herunterladen',
    overwriteHint:
      'Deaktiviere die Option, um Titel in deiner Bibliothek zu überspringen und Datenvolumen zu sparen.',
    overwriteKeepBetter: 'Nur durch gleich gutes oder besseres Audio ersetzen',
    overwriteKeepBetterHint:
      'Ein erneut heruntergeladener Titel ersetzt deine Datei nur, wenn sein Audio mindestens so gut ist: Verlustfrei schlägt verlustbehaftet, danach entscheidet die Bitrate. Sonst bleibt deine Datei, wie sie ist.',
    completeAlbums: 'Jedes Album vollständig halten',
    completeAlbumsHint:
      'Die Künstlerbeobachtung lädt einen Song für jede Veröffentlichung, auf der er ist (ein Album, ein Best-of, eine Deluxe-Edition), erneut herunter, statt die vorhandene Kopie zu verknüpfen. Braucht mehr Speicherplatz.',
    artistWatchDeezer: 'Künstlerbeobachtung liest auch Deezer',
    artistWatchDeezerHint:
      'Ergänzt die Veröffentlichungen, die die Künstlerseite auf YouTube Music auslässt. Später eingeschaltet, geht die nächste Prüfung jede Veröffentlichung durch, die Deezer listet; Songs, die du schon hast, werden verknüpft.',
    artistWatchMusicbrainz: 'Künstlerbeobachtung liest auch MusicBrainz',
    artistWatchMusicbrainzHint:
      'Ergänzt Mixtapes und ältere Veröffentlichungen, die weder YouTube Music noch Deezer listen. Später eingeschaltet, geht die nächste Prüfung jede Veröffentlichung durch, die dazukommt; die erste Prüfung eines großen Künstlers dauert ein paar Minuten.',
    artistWatchKinds: 'MusicBrainz-Veröffentlichungsarten',
    artistWatchKindsHint:
      'Werden zusätzlich zu Alben, EPs und Singles geladen, außer eine Beobachtung wählt auf ihrer Seite eigene.',
    m3u: 'M3U-Playlists erstellen',
    m3uHint:
      'Speichere für jede heruntergeladene Playlist eine .m3u-Datei für Jellyfin, Plex, Navidrome und andere.',
    playlistCover: 'Playlist-Cover speichern',
    playlistCoverHint:
      'Speichere das Cover der Playlist neben der .m3u-Datei, damit Medienserver es statt eines Standardsymbols anzeigen.',
    pacingGroup: 'Drosselung',
    parallel: 'Parallele Downloads',
    parallelHint:
      'Wie viele Titel gleichzeitig heruntergeladen oder synchronisiert werden.',
    delay: 'Pause zwischen Downloads',
    delayHint:
      'Warte zwischen Titeln, damit große Playlists weniger automatisiert wirken.',
    maxDuration: 'Maximale Titellänge',
    maxDurationHint:
      'Längere Titel werden weder heruntergeladen noch gestreamt. 0 bedeutet unbegrenzt.',
    unlimited: 'Unbegrenzt',
    syncDelay: 'Pause zwischen Synchronisierungsabfragen',
    syncDelayHint:
      'Warte nach jedem Stapel importierter Titel (Größe = parallele Downloads), bevor Songtexte, Cover und Genre gesucht werden. Das hilft, bei großen Ordnern Ratenbegrenzungen zu vermeiden.',
    loudnessGroup: 'Lautheit',
    replaygain: 'ReplayGain-Tags schreiben',
    replaygainHint:
      'Misst jeden neuen Download und schreibt Track-Gain und Spitzenpegel in die Datei, damit Navidrome und andere Player die Lautstärke angleichen können. Kostet pro Song ein paar Sekunden. Ältere Dateien bekommen sie über Bibliothek → Bibliothek aufwerten. Standardmäßig aus.',
    idsGroup: 'Song-IDs',
    isrc: 'ISRC-Codes schreiben',
    isrcHint:
      'Speichert bei jedem neuen Download den ISRC – den Code einer Aufnahme –, damit derselbe Song auch unter anderem Namen erkannt wird. Wird bei Deezer nachgeschlagen und weggelassen, wenn er nicht sicher ist.',
    acoustid: 'Songs am Klang erkennen (AcoustID)',
    acoustidHint:
      'Lässt Bibliothek → Bibliothek aufwerten ältere Dateien an ihrem Audio-Fingerabdruck erkennen und ihre ISRC bei sicherem Treffer ergänzen. Braucht deinen eigenen kostenlosen AcoustID-API-Schlüssel. Standardmäßig aus.',
    acoustidKey: 'AcoustID-API-Schlüssel',
    acoustidKeyHint:
      'Registriere eine Anwendung bei AcoustID (kostenlos) und füge ihren API-Schlüssel hier ein. Er wird getrennt von den übrigen Einstellungen gespeichert und nie wieder vollständig angezeigt.',
    acoustidKeyPlaceholder: 'API-Schlüssel einfügen',
    acoustidBad: 'Das sieht nicht wie ein API-Schlüssel aus',
    acoustidSaveKey: 'Schlüssel speichern',
    acoustidTest: 'Schlüssel testen',
    acoustidRemoveKey: 'Schlüssel entfernen',
    acoustidKeyWorks: 'AcoustID hat den Schlüssel akzeptiert.',
    acoustidKeyRefused:
      'AcoustID hat den Schlüssel abgelehnt. Verwende den API-Schlüssel einer Anwendung (acoustid.org → Your applications), nicht den Benutzer-API-Schlüssel auf deiner Kontoseite.',
    acoustidSaveFailed: 'Server nicht erreichbar',
    acoustidToolFpcalc: 'Fingerabdrücke werden mit fpcalc erstellt.',
    acoustidToolFfmpeg:
      'Fingerabdrücke werden mit Chromaprint aus FFmpeg erstellt.',
    acoustidToolMissing:
      'Kein Fingerabdruck-Werkzeug gefunden: Installiere fpcalc (Chromaprint) auf dem Server.',
    artGroup: 'Cover',
    coverArt: 'Cover einbetten',
    coverArtHint:
      'Deaktiviere die Option für kleinere Dateien und schnellere Downloads.',
    coverMin: 'Mindestgröße des Covers',
    coverMinHint:
      'Hebt das Ziel der Covergröße oben auf mindestens diesen Wert. Aus: Nur die Covergröße ist das Ziel.',
    coverMinOff: 'Aus',
    coverLargest: 'Immer das größte Cover verwenden',
    coverLargestHint:
      'Bei jedem Download werden Spotify, iTunes und YouTube Music nach dem Cover der Veröffentlichung gefragt und das größte eingebettet (oft 1200 px von iTunes). Etwas langsamer pro Titel. Aus: das Cover der Quelle des Titels, außer es liegt unter dem Minimum.',
    coverSize: 'Covergröße',
    coverSizeHint:
      'Die Größe, die das Cover jedes Downloads anstrebt. Ein kleineres – das größte von Spotify hat 640 px – wird durch das größte ersetzt, das Spotify, iTunes, YouTube Music oder Deezer für denselben Titel haben. Cover werden nie vergrößert.',
    coverSizeRaised:
      'Die Mindest-Covergröße unten hebt dies auf {px} px an, kleinere Größen sind daher ausgegraut.',
    coverSizeRaisedShort: 'Durch die Mindest-Covergröße auf {px} px angehoben',
    artistCover: 'Künstlerfotos automatisch laden',
    artistCoverHint:
      'Speichert das schärfste gefundene Künstlerfoto (Apple Music, Spotify, YouTube Music oder Deezer) in .metadata/ArtistImage; auch von Diensten wie Navidrome verwendbar. Früher gespeicherte kleine Fotos werden einmal am Tag durch schärfere ersetzt.',
    artistCoverBanner: 'Künstlerbanner automatisch laden',
    artistCoverBannerHint:
      'Speichert das schärfste gefundene breite Banner (Spotify, YouTube Music oder Apple Music) in .metadata/ArtistBannerImage. Früher gespeicherte kleine oder leere Banner werden einmal am Tag durch schärfere ersetzt.',
    lyricsGroup: 'Songtexte',
    lyrics: 'Songtexte herunterladen',
    lyricsHint:
      'Bette Songtexte in jede Datei ein. Zeitsynchronisierte Songtexte werden zusätzlich als .lrc-Datei gespeichert.',
    lyricsLrcBeside: '.lrc-Datei neben Audiodatei speichern',
    lyricsLrcBesideHint:
      'Deaktiviere die Option, um zusätzliche Dateien in einem eigenen Ordner statt neben jeder MP3 zu speichern.',
    lyricsLrcFolder: 'Songtextordner',
    lyricsLrcFolderHint:
      'Muss außerhalb der Download- und zusätzlichen Musikordner liegen. Die relative Ordnerstruktur der Audiodateien wird hier nachgebildet.',
    lyricsLrcFolderPlaceholder: '/data/lyrics',
    lyricsProviders: 'Anbieter',
    lyricsProvidersHint:
      'Jeder Titel wird bei den aktivierten Anbietern in dieser Reihenfolge gesucht, bis Songtexte gefunden werden. Fehlende Songtexte werden einen Monat lang gespeichert, damit nicht bei jedem Download erneut gesucht wird.',
    lyricsLrclibHint:
      'Community-Datenbank - einfache und zeitsynchronisierte Songtexte',
    lyricsNetease: 'NetEase Cloud Music',
    lyricsNeteaseHint: 'Großer Katalog, meist zeitsynchronisierte Songtexte',
    lyricsKugou: 'Kugou Music',
    lyricsKugouHint: 'Großer Katalog, zeitsynchron',
    lyricsSyncedOnly: 'Nur zeitsynchrone Songtexte',
    lyricsSyncedOnlyHint:
      'Songtexte ohne Zeitstempel werden übersprungen, stattdessen wird der nächste Anbieter gefragt. „Bibliothek verbessern“ zählt dann Titel mit nur einfachem Text als fehlend. Synchronisierte Texte ersetzen sie dann, auch in den Tags der Datei selbst.',
    ratingsGroup: 'Bewertungen von Deezer',
    ratingsHint:
      'Vergibt an deine Songs in Navidrome 0–5 Sterne danach, wie beliebt sie auf Deezer sind – wie dztnr. Die Sterne gehören zum oben eingetragenen Navidrome-Konto.',
    ratingsRepeat: 'Wiederholen',
    ratingsRepeatOff: 'Aus',
    ratingsRepeatDaily: 'Jeden Tag',
    ratingsRepeatWeekly: 'Jede Woche',
    ratingsRepeatMonthly: 'Jeden Monat',
    ratingsSkipRated: 'Songs mit Sternen überspringen',
    ratingsSkipRatedHint:
      'Sterne, die du selbst vergeben hast, bleiben erhalten. Spätere Durchläufe überspringen jeden Song, der schon Sterne hat.',
    ratingsSkipStarred: 'Favoriten überspringen',
    ratingsGrading: 'Bewertung',
    ratingsGradingAbsolute: 'Weltweite Beliebtheit',
    ratingsGradingArtist: 'Im Vergleich zum Top-Song des Künstlers',
    ratingsGradingAlbum: 'Im Vergleich zum Top-Song des Albums',
    ratingsGradingHint:
      'Der Vergleich mit dem Top-Song des Künstlers gibt auch den Hits kleinerer Künstler 5 Sterne.',
    ratingsRun: 'Jetzt ausführen',
    ratingsPreview: 'Vorschau',
    ratingsStop: 'Stopp',
    ratingsReading: 'Deine Navidrome-Bibliothek wird gelesen…',
    ratingsProgress: '{done} von {total} Songs',
    ratingsLast:
      'Letzter Durchlauf {when}: {rated} bewertet, {skipped} übersprungen, {notFound} auf Deezer nicht gefunden',
    ratingsLastPreview:
      'Vorschau {when}: {rated} würden bewertet, {skipped} übersprungen, {notFound} auf Deezer nicht gefunden',
    ratingsStopped: 'Angehalten',
    ratingsNext: 'Nächster Durchlauf {when}',
    ratingsNextSoon: 'Nächster Durchlauf innerhalb der nächsten Stunde',
    ratingsNever: 'Noch nicht ausgeführt',
    ratingsFailedDeezer:
      'Deezer hat mehrere Minuten nicht geantwortet. Bereits vergebene Sterne bleiben erhalten, und der nächste Lauf macht dort weiter, wo dieser aufgehört hat.',
    ratingsFailedNavidrome: 'Navidrome-Fehler: {message}',
    ratingsFailed: 'Der Bewertungslauf ist fehlgeschlagen: {message}',
    ratingsNotConfigured: 'Speichere zuerst die Navidrome-Anmeldung.',
    ratingsBusy: 'Ein Bewertungslauf läuft bereits.',
    ratingsColSong: 'Song',
    ratingsColRank: 'Deezer-Beliebtheit',
    ratingsColStars: 'Sterne',
    ratingsUnmatched: 'Auf Deezer nicht gefunden ({count})',
    ratingsFirstRows: 'Die ersten {count} Songs werden angezeigt.',
    navidromeTitle: 'Navidrome',
    navidromeHint:
      'Spiegele heruntergeladene Playlists in Navidrome. Der Musikordner muss Downtifys Downloads enthalten.',
    navidromeEnabled: 'Navidrome verwenden',
    navidromeEnabledHint:
      'Dazu werden Server-URL, Benutzername und Passwort benötigt.',
    navidromeUrl: 'Server-URL',
    navidromeUser: 'Benutzername',
    navidromePassword: 'Passwort',
    navidromeAdminUser: 'Admin-Benutzername',
    navidromeAdminPassword: 'Admin-Passwort',
    navidromeAdminHint:
      'Optional - ermöglicht Downtify, eine Bibliotheksprüfung zu starten, damit neue Titel schneller angezeigt werden.',
    test: {
      connection_not_deemix: 'The server is not a compatible Deemix instance.',
      quality_unavailable:
        'The Deezer account cannot stream the requested quality.',

      button: 'Verbindung testen',
      testing: 'Verbindung wird getestet …',
      needFields: 'Fülle zuerst die obigen Felder aus.',
      requestFailed:
        'Der Test konnte nicht ausgeführt werden. Ist Downtify noch erreichbar?',
      connected: 'Mit {server} verbunden.',
      unknown: 'Unerwartete Antwort beim Test ({code}).',
      config_missing: 'Fülle zuerst die erforderlichen Felder aus.',
      connection_unreachable:
        '{url} ist nicht erreichbar. Prüfe die Adresse und ob der Server läuft und von Downtify aus erreichbar ist.',
      connection_timeout: '{url} hat nicht rechtzeitig geantwortet.',
      connection_bad_url:
        'Diese Adresse ist ungültig. Sie muss mit http:// oder https:// beginnen.',
      connection_tls:
        'Dem HTTPS-Zertifikat wird nicht vertraut. Verwende http:// oder ein Zertifikat einer vertrauenswürdigen Stelle.',
      connection_not_slskd:
        '{url} hat geantwortet, scheint aber kein slskd zu sein. Prüfe Adresse und Port.',
      connection_not_navidrome:
        '{url} hat geantwortet, scheint aber nicht Navidrome zu sein. Prüfe Adresse und Port.',
      connection_http_error:
        'Der Server hat mit einem Fehler geantwortet ({detail}).',
      auth_bad_key: 'slskd hat den API-Schlüssel abgelehnt.',
      auth_bad_credentials:
        'Navidrome hat den Benutzernamen oder das Passwort abgelehnt.',
      auth_api_error: 'Antwort von Navidrome: {detail}',
      soulseek_ok: 'slskd ist bei Soulseek angemeldet.',
      soulseek_offline:
        'slskd ist nicht bei Soulseek angemeldet und wird daher nichts finden.',
      folder_ok: 'Downtify kann {detail} lesen.',
      folder_missing:
        'Downtify kann {detail} nicht lesen. Das muss der Ordner sein, in den slskd herunterlädt und der in diesen Container eingebunden ist.',
      scan_ok: 'Dieses Konto kann Bibliotheksprüfungen starten.',
      scan_not_admin:
        'Dieses Konto kann keine Bibliotheksprüfungen starten - Navidrome erlaubt das nur Admins. Gib Admin-Benutzername und Passwort ein, damit neue Titel schneller angezeigt werden.',
      scan_not_admin_separate:
        'Das Admin-Konto hat keine Admin-Rechte und kann daher keine Bibliotheksprüfungen starten.',
      scan_bad_admin:
        'Navidrome hat den Admin-Benutzernamen oder das Passwort abgelehnt.',
    },
    navidromeSync: 'Playlists in Navidrome erstellen',
    navidromeSyncHint:
      'Halte nach Playlist-Downloads und Überwachungsprüfungen eine gleichnamige Playlist in Navidrome aktuell.',
    doctor: 'Doktor',
    navidromeM3uImport: 'Navidrome die M3U-Playlists importieren lassen',
    navidromeM3uImportHint:
      'Navidrome macht aus jeder M3U, die Downtify schreibt, eine Playlist mit Cover. Ist das an, legt Downtify keine zweite über die API an.',
    discoverNavidromePlays: 'Navidrome-Wiedergaben in Entdecken nutzen',
    discoverNavidromePlaysHint:
      'Was dieses Navidrome-Konto abspielt und mit Sternen markiert, zählt für die Vorschläge in Entdecken, für Admins (Navidrome verrät nur die Wiedergaben des eigenen Kontos).',
    navidromeScanWhenIdle: 'Scans warten, bis niemand zuhört',
    navidromeScanWhenIdleHint:
      'Solange eine Navidrome-App abspielt, wartet der Scan, den Downtify nach Downloads startet (geprüft jede Minute), damit die Wiedergabe nicht unterbrochen wird. Neue Songs erscheinen in Navidrome, sobald die Wiedergabe endet.',
    navidromePublic: 'Navidrome-Playlists öffentlich machen',
    primaryLibrary: 'Primary library folder',
    primaryLibraryHint:
      'Prefer this folder for matching artist, song and album. Files and saved playlist paths are preserved; nothing is deleted.',
    libraryGroup: 'Bibliothek',
    coverCache: 'Cover zwischenspeichern',
    coverCacheHint:
      'Speichere extrahierte Cover auf dem Datenträger, damit die Bibliothek schneller lädt. Benötigt zusätzlichen Speicherplatz.',
    reconcile: 'Bibliothekspfade korrigieren',
    reconcileHint:
      'Dateien außerhalb von Downtify verschoben oder umbenannt? Aktualisiert die gespeicherten Pfade und schreibt bei Bedarf M3U- und Navidrome-Playlists neu.',
    reconcileButton: 'Pfade korrigieren',
    reconcilePaths: {
      one: '{count} Pfad aktualisiert.',
      other: '{count} Pfade aktualisiert.',
    },
    reconcilePruned: {
      one: '{count} Eintrag für eine fehlende Datei entfernt.',
      other: '{count} Einträge für fehlende Dateien entfernt.',
    },
    reconcileIndexed: {
      one: '{count} Titel indexiert.',
      other: '{count} Titel indexiert.',
    },
    reconcilePlaylists: 'Playlists aktualisiert: {playlists}.',
    reconcileNone: 'Alles war bereits auf dem neuesten Stand.',
    reconcileError: 'Bibliothekspfade konnten nicht korrigiert werden.',
    externalLibraryTitle: 'Vorhandene Musikordner',
    externalLibraryHint:
      'Ordner mit deiner vorhandenen Musik. Dateien bleiben an ihrem Speicherort. Bei der Synchronisierung werden Tags gelesen, fehlende Songtexte und Cover geladen und die Dateien passenden Künstlern zugeordnet - wie bei einem Download. Verwende in Docker den Pfad im Container und binde den Host-Ordner ein.',
    externalLibraryFolder: 'Ordner',
    externalLibraryFolderHint:
      'Der Pfad innerhalb des Downtify-Containers, nicht auf dem Host.',
    externalLibraryPlaceholder: '/music/collection',
    externalLibraryAdd: 'Ordner hinzufügen',
    externalLibraryRemove: 'Ordner entfernen',
    externalLibrarySync: 'Ordner synchronisieren',
    externalLibrarySyncing: 'Ordner werden synchronisiert …',
    externalLibrarySyncProgress: '{done} von {total} Titeln',
    externalLibraryUnmapError:
      'Zuordnung des Ordners konnte nicht aufgehoben werden.',
    externalLibrarySynced: {
      one: '{count} Titel hinzugefügt.',
      other: '{count} Titel hinzugefügt.',
    },
    externalLibrarySkipped: {
      one: '{count} bereits in der Bibliothek vorhandener Titel übersprungen.',
      other: '{count} bereits in der Bibliothek vorhandene Titel übersprungen.',
    },
    externalLibraryMissing: {
      one: '{count} Ordner konnte nicht gelesen werden.',
      other: '{count} Ordner konnten nicht gelesen werden.',
    },
    externalLibraryLyrics: {
      one: 'Songtexte in {count} Titel eingebettet.',
      other: 'Songtexte in {count} Titel eingebettet.',
    },
    externalLibraryCovers: {
      one: 'Cover für {count} Titel geladen.',
      other: 'Cover für {count} Titel geladen.',
    },
    externalLibrarySyncError:
      'Diese Ordner konnten nicht synchronisiert werden.',
    externalLibraryErrors: {
      one: 'Bei {count} Titel ist ein Fehler aufgetreten.',
      other: 'Bei {count} Titeln sind Fehler aufgetreten.',
    },
    externalLibraryLogTitle: 'Letztes Synchronisierungsprotokoll',
    externalLibraryLogImported: 'Importiert · {artist} — {title}',
    externalLibraryLogDuplicate: 'Duplikat · {artist} — {title}',
    externalLibraryLogDuplicateFolder:
      'Bereits aufgeführt · {artist} — {title}',
    externalLibraryLogError: 'Fehler · {artist} — {title}',
    externalLibraryLogMissingFolder: 'Ordner nicht gefunden · {file}',
    externalLibraryLogUnknownArtist: 'Unbekannter Künstler',
    externalLibraryLogNoteLyrics: 'Songtexte',
    externalLibraryLogNoteCover: 'Cover',
    externalLibraryLogNoteGenre: 'Genre',
    externalLibraryLogNoteNoLyrics: 'keine Songtexte gefunden',
    version: 'Version {version}',
    upToDate: 'Auf dem neuesten Stand',
    source: 'Quellcode',
    sourceHint: 'Downtify ist Open Source.',
    docs: 'Dokumentation',
    docsHint: 'Einrichtung, Einstellungen und API-Referenz.',
    openDocs: 'Dokumentation öffnen',
    users: 'Benutzer',
    activity: 'Aktivität',
    personalHint:
      'Nur für dich: Diese Daten folgen deinem Konto in jeden Browser und ändern nichts für andere.',
    notifications: 'Benachrichtigungen',
    server: 'Server',
    networkGroup: 'Netzwerk',
    networkHint:
      'So ist dieser Server erreichbar. Nur Admins können dies sehen.',
    experimental: 'Experimentell',
    experimentalHint:
      'Die mobilen Apps befinden sich noch in Entwicklung. Die Android-App wurde noch nicht veröffentlicht; Kopplung und Streaming können sich zwischen Downtify-Versionen noch ändern.',
    slskdOutagePause: 'Downloads pausieren, wenn slskd ausfällt',
    slskdOutagePauseHint:
      'Nach so vielen Titeln in Folge, nach denen slskd nicht suchen konnte (offline oder vom Soulseek-Netzwerk getrennt), pausiert die Warteschlange, statt sie von YouTube zu holen, und die Benachrichtigungskanäle werden informiert. Sie läuft von selbst weiter, sobald slskd wieder da ist. 0 schaltet das aus.',
    ytdlpTitle: 'yt-dlp',
    ytdlpHint:
      'Das Programm, das von YouTube herunterlädt. YouTube ändert sich oft, und ein älteres yt-dlp lässt dann jeden Download scheitern, bis es aktualisiert wird.',
    ytdlpRunning: 'In Verwendung: {version}',
    ytdlpFromImage: 'integriert',
    ytdlpFromUpdate: 'aktualisiert',
    ytdlpLatest: 'Neueste: {version}',
    ytdlpChecked: 'geprüft {when}',
    ytdlpAuto: 'yt-dlp selbst aktualisieren',
    ytdlpAutoHint:
      'Einmal am Tag sucht Downtify nach einem neueren yt-dlp, lädt es von PyPI herunter, prüft es gegen die veröffentlichte Prüfsumme und testet es an einem YouTube-Video. Nur eine Version, die besteht, wird verwendet; die vorherige bleibt erhalten.',
    ytdlpAutoRestart: 'Neu starten, wenn es ruhig ist',
    ytdlpAutoRestartHint:
      'Ein neues yt-dlp wird beim Start von Downtify geladen. Ist dies an, startet Downtify von selbst neu, sobald nichts mehr heruntergeladen wird oder läuft.',
    ytdlpCheck: 'Jetzt prüfen',
    ytdlpChecking: 'Wird geprüft…',
    ytdlpDownloading: 'Wird heruntergeladen…',
    ytdlpTesting: 'Wird getestet…',
    ytdlpRestart: 'Jetzt neu starten',
    ytdlpRestarting: 'Downtify wird neu gestartet…',
    ytdlpPending:
      'yt-dlp {version} ist bereit und wird beim nächsten Neustart geladen.',
    ytdlpPendingImage:
      'Das integrierte yt-dlp wird beim nächsten Neustart wieder geladen.',
    ytdlpUsePrevious: 'Zurück zu {version}',
    ytdlpUseImage: 'Integrierte Version verwenden',
    ytdlpUseImageConfirm:
      'Zurück zum yt-dlp, das mit Downtify kam? Die automatische Aktualisierung wird ebenfalls ausgeschaltet.',
    ytdlpUpdateOut:
      'yt-dlp {version} ist erschienen. Schalte die automatische Aktualisierung ein, um es vor der nächsten Downtify-Version zu nutzen.',
    ytdlpFailing:
      'YouTube-Downloads scheitern immer wieder ({count} in Folge). Letzter Fehler: {error}',
    ytdlpBootError: 'Das aktualisierte yt-dlp ließ sich nicht laden: {error}',
    ytdlpNotify:
      'Unter Einstellungen > Benachrichtigungen kannst du dich informieren lassen, wenn YouTube-Downloads immer wieder scheitern, wenn yt-dlp aktualisiert wird und wenn die Cookies abgemeldet sind.',
    diskSpaceGroup: 'Speicherplatz',
    minFreeSpace: 'Downloads unter so viel freiem Speicher pausieren (GB)',
    minFreeSpaceHint:
      'Wird alle 30 Sekunden für den Download- und den Datenordner geprüft. Downloads laufen von selbst weiter, sobald 1 GB mehr frei ist. 0 schaltet das aus.',
    themeGrey: 'Grau',
    slskdOutagePause: 'Downloads pausieren, wenn slskd ausfällt',
    slskdOutagePauseHint:
      'Nach so vielen Titeln in Folge, nach denen slskd nicht suchen konnte (offline oder vom Soulseek-Netzwerk getrennt), pausiert die Warteschlange, statt sie von YouTube zu holen, und die Benachrichtigungskanäle werden informiert. Sie läuft von selbst weiter, sobald slskd wieder da ist. 0 schaltet das aus.',
  },
  shortcuts: {
    title: 'Tastenkürzel',
    equalizer: 'Equalizer',
    playPause: 'Abspielen / pausieren',
    seek: '5 Sekunden springen',
    next: 'Nächster Titel',
    previous: 'Vorheriger Titel',
    volume: 'Lautstärke',
    mute: 'Stummschalten',
    shuffle: 'Zufallswiedergabe',
    repeat: 'Wiederholen',
    lyrics: 'Songtexte',
    queue: 'Als Nächstes',
    search: 'Suche',
    findInPlaylist: 'In der Playlist suchen (auf ihrer Seite)',
    goLibrary: 'Zur Bibliothek',
    goQueue: 'Zur Warteschlange',
    close: 'Wiedergabe schließen',
    help: 'Tastenkürzel anzeigen',
  },
  auth: {
    signInTitle: 'Bei Downtify anmelden',
    signInBody: 'Melde dich mit deinem Benutzernamen und Passwort an.',
    signInBodyOidcOnly: 'Melde dich über deinen Identitätsanbieter an.',
    username: 'Benutzername',
    password: 'Passwort',
    signIn: 'Anmelden',
    oidcSignIn: 'Mit Identitätsanbieter fortfahren',
    or: 'oder',
    oidcFailed:
      'Die Anmeldung über den Identitätsanbieter ist fehlgeschlagen. Bitte versuche es erneut.',
    wrongPassword: 'Benutzername oder Passwort falsch',
    tooMany: 'Zu viele Versuche. Warte einige Minuten und versuche es erneut.',
    forgotHint:
      'Admin-Passwort vergessen? Führe auf dem Server „python main.py auth-reset“ aus.',
    noticeTitle: 'Downtify unterstützt jetzt Benutzerkonten',
    noticeBody:
      'Alle melden sich jetzt mit Benutzername und Passwort an. Admins können unter „Einstellungen → Benutzer“ Konten hinzufügen. Melde dich an mit:',
    noticeKeptPassword: 'dem zuvor festgelegten Passwort',
    noticeChange:
      'Ändere anschließend das Passwort unter „Einstellungen → Allgemein“.',
    noticeOk: 'Verstanden',
  },
  companion: {
    title: 'Spotify-Begleiter',
    hint: 'Lässt Überwachungen deiner eigenen Version von Spotifys persönlichen Mixes folgen (Daily Mix, Discover Weekly, Stimmungsmixe…), statt der allgemeinen, die Downtify abgemeldet sieht. Der Begleiter ist eine Browser-Erweiterung, die sie in einem Browser liest, in dem du bei Spotify angemeldet bist: auf deinem Rechner oder in einem Browser-Container auf deinem Server. Deine Spotify-Anmeldung bleibt in diesem Browser.',
    enable: 'Persönliche Mixe mit dem Begleiter lesen',
    enableHint:
      'Solange das an ist, werden persönliche Mixe nie abgemeldet gelesen: Kann der Begleiter sie nicht lesen, warten sie.',
    status: 'Status',
    status_off: 'Aus',
    status_never_connected: 'Wartet auf die Erweiterung',
    status_ready: 'Bereit',
    status_signed_out: 'Bei Spotify abgemeldet',
    status_no_player: 'Kein Spotify-Tab',
    status_other_account: 'Anderes Konto',
    status_away: 'Keine Meldung',
    status_error: 'Etwas ist schiefgelaufen',
    signedInAs: 'Angemeldet als {name}',
    lastSeen: 'zuletzt gemeldet {when}',
    counts: '{mixes} persönliche Mixe · {due} fällig · {reads} heute gelesen',
    readingNow: 'Liest {name}…',
    nextSlot: 'Nächstes Zeitfenster: {name}, {time}',
    otherAccount:
      'Der Browser des Begleiters ist bei {name} angemeldet, nicht bei {expected}. Deine Überwachungen persönlicher Mixe warten, bis du dich wieder anmeldest oder hier wechselst.',
    useAccount: 'Stattdessen für {name} lesen',
    slots: 'Zeitfenster',
    slotsHint:
      'Mixe werden nur in diesen Zeitfenstern gelesen, einer nach dem anderen und über das Fenster verteilt. Plätze ist, wie viele Mixe ein Fenster lesen darf.',
    slotName: 'Name',
    slotNamePlaceholder: 'Fenster {n}',
    start: 'Von',
    end: 'Bis',
    seats: 'Plätze',
    days: 'Tage',
    removeSlot: 'Dieses Zeitfenster entfernen',
    addSlot: 'Zeitfenster hinzufügen',
    seatsUsed: 'Jetzt offen: {used} von {seats} Plätzen belegt',
    kind_daily: 'Daily Mixes',
    kind_weekly: 'Discover Weekly und Release Radar',
    kind_mixes: 'Andere Mixe und Radios',
    problemDays: 'Wähle mindestens einen Tag.',
    problemKinds: 'Wähle mindestens eine Mix-Art.',
    problemTimes: 'Start und Ende müssen sich unterscheiden.',
    minGap: 'Kürzester Abstand zwischen Lesevorgängen',
    minGapHint: 'Sekunden (20 bis 3600).',
    awayAlert: 'Melde dich, wenn er so lange still war',
    awayAlertHint:
      'Stunden. Kommt als Benachrichtigung „Spotify-Begleiter“ (Einstellungen > Benachrichtigungen), wie Abmeldungen, Kontowechsel und wenn er wieder da ist.',
    save: 'Speichern',
    saved: 'Gespeichert',
    download: 'Begleiter herunterladen',
    downloadHint:
      'Die Browser-Erweiterung als ZIP, mit der Adresse dieses Servers und einem neuen Schlüssel darin (unter Gekoppelte Apps aufgeführt, wo du ihn widerrufen kannst). Halte sie privat. Lade den entpackten Ordner in Chrome, Brave oder Edge (Erweiterungen > Entwicklermodus > Entpackte Erweiterung laden) oder in einen Browser-Container auf deinem Server.',
    guide: 'Anleitung',
    badgeYours: 'Deine Version',
    badgeYoursHint:
      'Ein Spotify-Mix für eine Person, vom Spotify-Begleiter als deine Version gelesen.',
    badgeHeld: 'Wartet',
    badgeHeldHint:
      'Ein Spotify-Mix für eine Person. Der Spotify-Begleiter kann ihn gerade nicht lesen, daher wartet er: siehe Einstellungen > Apps > Spotify-Begleiter.',
    agent: 'Mit einem KI-Agenten einrichten',
    agentHint:
      'Anweisungen für einen KI-Agenten auf deinem Server (Hermes, OpenClaw, Claude Code…), damit er den Begleiter dort in einem Browser, einem Browser-Container oder einem Headless-Chromium installiert und prüft, ob er läuft. Sie enthalten einen privaten Link, der einen Tag gilt: Damit lädt der Agent die Erweiterung herunter und sieht ihren Zustand. Bei Spotify meldest du dich weiterhin selbst an; der Agent ist angewiesen, nie nach deinem Passwort zu fragen.',
    agentAddress: 'Adresse, die der Browser verwendet',
    agentAddressHint:
      'Optional. Leer lassen für die Adresse dieser Seite. Aus einem Container die Netzwerkadresse des Servers verwenden, nicht localhost.',
    agentMake: 'Anweisungen erstellen',
    agentReady:
      'Füge das in deinen KI-Agenten ein. Der Link gilt bis {time}; halte ihn privat.',
    agentCopy: 'Kopieren',
    agentCopied: 'Kopiert',
  },
  aurral: {
    title: 'Aurral',
    hint: 'Lass Aurral Musik über Downtify herunterladen. Optional: Nichts ändert sich, bis du es einschaltest.',
    enable: 'Aurral über Downtify herunterladen lassen',
    enableHint:
      'Das Downtify-Plugin von Aurral kann dann hier suchen und Songs und Alben holen. Seine Downloads landen in einem eigenen Ordner, nicht in deiner Bibliothek, und werden gelöscht, sobald Aurral sie hat.',
    key: 'Schlüssel für Aurral',
    keyHint:
      'Füge ihn in Aurral in den Einstellungen des Downtify-Plugins ein, zusammen mit der Adresse dieses Servers. Er steht unter Gekoppelte Apps, wo du ihn widerrufen kannst.',
    makeKey: 'Schlüssel erstellen',
    plugin: 'Das Aurral-Plugin',
    keyOnce: 'Jetzt kopieren: Er wird nicht noch einmal angezeigt.',
    copy: 'Kopieren',
    copied: 'Kopiert',
  },
  apps: {
    serverGroup: 'Dieser Server',
    serverGroupHint: 'So sehen die Downtify-Apps diesen Server.',
    serverName: 'Servername',
    serverNameHint:
      'Wird in den Apps und bei der Suche nach Servern in deinem Netzwerk angezeigt.',
    serverId: 'Server-ID {id}',
    save: 'Speichern',
    saved: 'Gespeichert',
    devicesGroup: 'Verbundene Apps',
    devicesGroupHint:
      'Telefone und andere Geräte, die deine Bibliothek abspielen können.',
    deviceCount: {
      one: '{count} App verbunden',
      other: '{count} Apps verbunden',
    },
    pair: 'Telefon koppeln',
    revoke: 'Verbindung trennen',
    revokeTitle: 'Verbindung zu {name} trennen?',
    revokeBody:
      'Die App funktioniert sofort nicht mehr, bis sie erneut gekoppelt wird.',
    lastSeen: 'zuletzt gesehen {when}',
    signOutEverywhere: 'Überall abmelden',
    signOutEverywhereButton: 'Überall abmelden',
    signOutEverywhereTitle: 'Überall abmelden?',
    pairTitle: 'Telefon koppeln',
    pairBody:
      'Wähle in der Downtify-App „Code scannen“ und richte die Kamera hierauf.',
    qrLabel: 'QR-Code zum Koppeln',
    orTypeCode: 'oder gib diesen Code ein',
    expiresIn: 'Läuft ab in {time}',
    paired: '{name} ist gekoppelt',
    pairExpired: 'Dieser Code ist abgelaufen.',
    newCode: 'Neuer Code',
    devicesGroupAdminHint:
      'Telefone und andere Geräte, die die Bibliothek aller Benutzer abspielen können. Von dir gekoppelte Apps gehören zu deinem Konto.',
    ownedBy: 'Gehört {name}',
    signOutGroup: 'Abmelden',
    signOutEverywhereHint:
      'Trennt die Kopplung aller deiner Apps und meldet dich in jedem Browser ab, auch in diesem.',
    signOutEverywhereBody:
      'Deine Apps müssen erneut gekoppelt werden und du musst dich in jedem Browser wieder anmelden.',
    androidGroup: 'Downtify für Android',
    androidHint:
      'Eine App, mit der du deine Bibliothek direkt von diesem Server durchsuchen und abspielen kannst.',
    androidBody:
      'Kopple die App, indem du einen Code auf dieser Seite scannst. Danach kannst du deine Bibliothek durchsuchen, Musik in Originalqualität oder datenfreundlicher Qualität abspielen, Titel zum Offlinehören auf dem Telefon speichern und auf einen Chromecast übertragen. Alles auf dieser Seite - Kopplung, Servername und verbundene Apps - funktioniert bereits serverseitig.',
    androidUnreleased:
      'Es wurde noch keine Version veröffentlicht: Die App befindet sich noch in Entwicklung und kann derzeit nicht installiert werden.',
    androidRepo: 'Repository ansehen',
    iosGroup: 'Downtify für iOS',
    iosHint:
      'Eine iPhone- und iPad-App zum Durchsuchen und Abspielen deiner Bibliothek auf diesem Server.',
    iosBody:
      'Melde dich mit deinem Konto an oder kopple die App mit einem Code von dieser Seite. Durchsuche und spiele deine Bibliothek, speichere Titel für die Offline-Wiedergabe und steuere die Wiedergabe auf dem Sperrbildschirm.',
    iosRepo: 'Repository ansehen',
  },
  replace: {
    menu: 'Audio ersetzen …',
    title: 'Audio ersetzen',
    body: 'Falscher Titel oder falsche Version? Wähle die richtige. Dateiname, Tags, Cover und Songtexte bleiben erhalten, ebenso die Zugehörigkeit zu Playlists.',
    current: 'Aktuell',
    search: 'Suche',
    searchHint:
      'Oder füge einen YouTube-, YouTube-Music- oder SoundCloud-Link ein.',
    searchButton: 'Suchen',
    results: 'Version auswählen',
    none: 'Nichts gefunden. Versuche andere Begriffe oder füge einen Link ein.',
    open: 'Auf YouTube zur Prüfung öffnen',
    confirm: 'Audio ersetzen',
    running: 'Audio wird ersetzt …',
    done: 'Audio ersetzt',
    failed: 'Audio konnte nicht ersetzt werden',
    handReplaced:
      'Du hast dieses Audio am {date} von Hand ersetzt. Downloads lassen die Datei, wie sie ist.',
    unprotect: 'Downloads dürfen sie ersetzen',
    unprotected: 'Downloads können diese Datei wieder ersetzen',
    uploading: 'Datei wird hochgeladen…',
    fileTitle: 'Oder eine Datei von deinem Gerät verwenden',
    fileHint:
      'Eine {format}-Datei wird unverändert verwendet. Andere Audiodateien (MP3, FLAC, M4A, WAV…) werden in {format} umgewandelt.',
    fileChoose: 'Datei auswählen…',
    fileOther: 'Andere Datei auswählen…',
    fileConverted: 'In {format} umgewandelt',
    source: {
      'youtube-music': 'YouTube Music',
      youtube: 'YouTube',
      link: 'Link',
    },
  },
  backup: {
    title: 'Sicherungen',
    hint: 'Einstellungen, jede Überwachung mit ihren Optionen und eine Liste aller Songs der Bibliothek (Künstler, Titel, Album, Herkunft). Nicht die Musikdateien: Gehen diese verloren, weiß eine wiederhergestellte Installation, welche Songs sie hatte, und lädt sie erneut herunter.',
    schedule: 'Automatische Sicherungen',
    scheduleHint:
      'Die neuesten {keep} Sicherungen bleiben erhalten. Eine neue wird geschrieben und geprüft, bevor die älteste gelöscht wird.',
    every0: 'Aus',
    every24: 'Täglich',
    every72: 'Alle 3 Tage',
    every168: 'Wöchentlich',
    saved: 'Gespeicherte Sicherungen',
    savedHint:
      'Liegen im Ordner backups neben settings.json. Laden Sie eine herunter, um eine Kopie außerhalb dieses Servers zu haben. Sie enthält Ihre Einstellungen samt Passwörtern und API-Schlüsseln: Halten Sie sie privat.',
    now: 'Jetzt sichern',
    done: 'Sicherung gespeichert',
    failed: 'Die letzte Sicherung ist fehlgeschlagen: {error}',
    none: 'Noch keine Sicherungen.',
    counts: 'Überwachungen: {watches} · Songs: {songs} · {size}',
    download: 'Herunterladen',
    restore: 'Wiederherstellen',
    fromFile: 'Sicherungsdatei wiederherstellen',
    fromFileHint:
      'Laden Sie eine Sicherung dieses oder eines anderen Downtify, zum Beispiel in eine neue Installation. Überwachungen, die es hier schon gibt, bleiben unverändert.',
    part_settings: 'Einstellungen',
    part_watches: 'Überwachungen',
    part_songs: 'In der Bibliothek fehlende Songs erneut herunterladen',
    chooseFile: 'Sicherungsdatei wählen…',
    confirmTitle: 'Diese Sicherung wiederherstellen?',
    confirmBody:
      'Wiederhergestellt wird: {parts}. Ihre aktuellen Einstellungen werden durch die der Sicherung ersetzt.',
    restored: 'Sicherung wiederhergestellt',
    resultSettings: 'Einstellungen wiederhergestellt',
    resultWatches:
      '{added} Überwachungen hinzugefügt, {present} schon vorhanden',
    resultSongs: '{missing} Songs fehlen, {queued} zum Download eingereiht',
    resultNoSongs: 'Es fehlten keine Songs',
  },
  notify: {
    title: 'Benachrichtigungen',
    hint: 'Nachrichten über lange Aufgaben und Downloads an Discord, ntfy, Gotify oder einen Webhook. Aus, bis du es einschaltest. Die Nachrichten sind auf Englisch.',
    enabled: 'Benachrichtigungen senden',
    enabledHint:
      'Der Hauptschalter. Jeder Kanal unten hat zusätzlich seinen eigenen.',
    progressEvery: 'Fortschritt',
    progressEveryHint:
      'Wie oft der Fortschritt einer laufenden Aufgabe aktualisiert wird. In Discord wird pro Aufgabe eine Nachricht bearbeitet; andere Kanäle bekommen bei jedem Viertel eine Zeile.',
    channel_discord: 'Discord',
    channel_discordHint:
      'Ein Webhook postet in einen Kanal. Ein Bot postet auch und beantwortet Befehle wie /status.',
    channel_ntfy: 'ntfy',
    channel_ntfyHint:
      'Push-Benachrichtigungen an die ntfy-App, über ntfy.sh oder deinen eigenen Server.',
    channel_gotify: 'Gotify',
    channel_gotifyHint: 'Push-Benachrichtigungen an deinen Gotify-Server.',
    channel_webhook: 'Webhook',
    channel_webhookHint:
      'Ein JSON-POST an eine beliebige Adresse. Eine Apprise-API-/notify-Adresse funktioniert direkt.',
    channelOn: 'Diesen Kanal nutzen',
    discordMode: 'Wie Downtify sich verbindet',
    discordModeHint:
      'Webhook: nur senden. Bot: senden und Befehle beantworten; braucht einen Bot aus dem Discord Developer Portal, der auf deinen Server eingeladen ist.',
    modeWebhook: 'Webhook (nur senden)',
    modeBot: 'Bot (senden + Befehle)',
    webhookUrl: 'Webhook-URL',
    webhookUrlHint:
      'Discord: Kanaleinstellungen → Integrationen → Webhooks → Webhook-URL kopieren. Bleibt auf dem Server und wird nie wieder angezeigt.',
    botToken: 'Bot-Token',
    botTokenHint:
      'Discord Developer Portal → deine Anwendung → Bot → Token zurücksetzen. Bleibt auf dem Server und wird nie wieder angezeigt.',
    channelId: 'Kanal-ID',
    channelIdHint:
      'Wo der Bot postet und antwortet. In Discord den Entwicklermodus einschalten, dann Rechtsklick auf den Kanal → Kanal-ID kopieren.',
    commands: 'Befehle beantworten',
    commandsHint:
      'Die Befehle lesen nur: Niemand in Discord kann in Downtify etwas starten, stoppen oder ändern.',
    allowedUsers: 'Erlaubte Nutzer',
    allowedUsersHint:
      'Discord-Nutzer-IDs, die die Befehle nutzen dürfen, durch Leerzeichen getrennt. Leer: alle im Kanal.',
    botState: 'Bot',
    bot_off: 'Aus',
    bot_connecting: 'Verbinde…',
    bot_connected: 'Verbunden',
    bot_error: 'Gestoppt',
    invite: 'Bot auf deinen Server einladen',
    commandList: 'Befehle, die du im Kanal senden kannst:',
    server: 'Server',
    topic: 'Thema',
    topicHint:
      'Wer das Thema kennt, kann es auf einem öffentlichen Server lesen: wähle etwas schwer zu Erratendes.',
    accessToken: 'Zugriffstoken',
    optional: 'Optional.',
    appToken: 'App-Token',
    appTokenHint:
      'Gotify → Apps → Anwendung erstellen. Bleibt auf dem Server und wird nie wieder angezeigt.',
    genericHint:
      'Bleibt auf dem Server und wird nie wieder angezeigt. Der Inhalt hat title, body, type, event und fields.',
    what: 'Was gesendet wird',
    whatHint:
      'Wähle die Aufgaben, welche Momente davon und die anderen Ereignisse.',
    group_tasks: 'Aufgaben',
    group_phases: 'Wann',
    group_events: 'Andere Ereignisse',
    task_doctor: 'Doctor',
    task_upgrade: 'Bibliotheks-Upgrade (Cover, Songtexte, Tags)',
    task_ratings: 'Sternebewertungen',
    task_wanted: 'Gesucht-Abgleich',
    task_backup: 'Sicherungen',
    phase_start: 'Gestartet',
    phase_progress: 'Fortschritt',
    phase_finish: 'Fertig',
    phase_fail: 'Fehlgeschlagen',
    event_download_failed: 'Download fehlgeschlagen',
    event_download_done: 'Songs heruntergeladen',
    event_new_releases: 'Neue Veröffentlichungen gefunden',
    event_watch_done: 'Downloads von Beobachtungen',
    event_spotify_companion:
      'Spotify-Begleiter: abgemeldet, anderes Konto, still oder zurück',
    event_youtube_cookies: 'YouTube-Cookies: abgemeldet oder wieder angemeldet',
    test: 'Test',
    testHint:
      'Sendet jetzt eine Nachricht mit dem, was oben eingetragen ist, gespeichert oder nicht.',
    sendTest: 'Test senden',
    testSent: 'Testnachricht gesendet',
    testFailed: 'Der Test ist fehlgeschlagen: {error}',
    lastError: 'Die letzte Nachricht ist fehlgeschlagen: {error}',
    secretSaved: 'Gespeichert (tippen zum Ersetzen)',
    remove: 'Entfernen',
    save: 'Benachrichtigungen speichern',
    saved: 'Benachrichtigungen gespeichert',
    unsaved: 'Ungespeicherte Änderungen',
    event_slskd_outage:
      'slskd nicht bei Soulseek: Downloads pausiert oder fortgesetzt',
    event_ytdlp:
      'yt-dlp: YouTube-Downloads scheitern oder gehen wieder, aktualisiert, Update erschienen',
    event_youtube_cookies: 'YouTube-Cookies abgemeldet oder Anmeldung verlangt',
    event_watch_failing: 'Eine Beobachtung ist nicht lesbar oder geht wieder',
    event_disk_space:
      'Festplatte fast voll: Downloads pausiert oder fortgesetzt',
    event_spotify:
      'Spotify hat seinen Player geändert: selbst repariert oder kaputt',
  },
  port: {
    label: 'Port',
    hint: 'Der Port, an dem Downtify Anfragen entgegennimmt. Die Änderung gilt beim nächsten Serverstart oder sofort mit „Speichern und neu starten“.',
    locked:
      'Auf dem Server durch {source} festgelegt. Entferne diese Einstellung, um den Port hier auszuwählen.',
    save: 'Speichern',
    saveRestart: 'Speichern und neu starten',
    listening: 'Lauscht auf Port {port}',
    nextStart: 'Beim nächsten Start: {port}',
    saved: 'Port {port} für den nächsten Start gespeichert',
    invalid: 'Gib einen Port zwischen {min} und {max} an',
    dockerWarning:
      'Downtify läuft in Docker: Ändere die Portzuordnung auf denselben Port (ports: NEU:NEU) und erstelle den Container neu oder verwende network_mode: host. Andernfalls ist Downtify nicht erreichbar. Wenn DOWNTIFY_PORT gesetzt ist, wird wieder der alte Port verwendet.',
    proxyWarning:
      'Du erreichst Downtify über eine andere Adresse (Reverse-Proxy oder Portzuordnung): Stelle auch diese auf den neuen Port um.',
    confirmTitle: 'Mit Port {port} neu starten?',
    confirmBody:
      'Laufende Downloads werden angehalten und alle Seiten und Apps verbinden sich erneut über den neuen Port.',
    restartingTitle: 'Neustart auf Port {port}',
    restartingBody:
      'Warte, bis Downtify wieder verfügbar ist … Diese Seite öffnet automatisch die neue Adresse.',
    unreachable:
      'Downtify antwortet noch nicht auf dem neuen Port. Versuche die neue Adresse oder prüfe die Serverprotokolle.',
    openNew: 'Downtify wird neu gestartet. Öffne es unter der neuen Adresse:',
  },
  account: {
    title: 'Konto',
    hint: 'Wer in diesem Browser angemeldet ist.',
    roleAdmin: 'Admin',
    roleUser: 'Benutzer',
    signOut: 'Abmelden',
    defaultPasswordWarning:
      'Du verwendest noch das Standardpasswort. Ändere es unten, damit sich niemand sonst als du anmelden kann.',
    username: 'Benutzername',
    usernameHint:
      '3 bis 32 Buchstaben, Ziffern, Punkte, Bindestriche oder Unterstriche.',
    password: 'Passwort',
    passwordHint: 'Mindestens {count} Zeichen.',
    currentPassword: 'Aktuelles Passwort',
    newPassword: 'Neues Passwort',
    confirmPassword: 'Neues Passwort wiederholen',
    passwordsDiffer: 'Die neuen Passwörter stimmen nicht überein',
    wrongCurrentPassword: 'Das aktuelle Passwort ist falsch',
    passwordSaved: 'Passwort geändert',
    saved: 'Gespeichert',
    needsAdmin: 'Das kann nur ein Admin erledigen',
    defaultPasswordTitle: 'Standardpasswort ändern',
    defaultPasswordBody:
      '{name} ist mit dem Standardpasswort angemeldet, das allen bekannt ist, die Downtify kennen. Ändere es unter „Einstellungen → Allgemein“.',
    later: 'Später',
    changePassword: 'Passwort ändern',
  },
  visibility: {
    hide: 'Vor Nutzern verbergen',
    show: 'Nutzern zeigen',
    hiddenShort: 'Verborgen',
    hidden: {
      one: 'Vor Nutzern verborgen',
      other: '{count} Einträge vor Nutzern verborgen',
    },
    shown: {
      one: 'Nutzern gezeigt',
      other: '{count} Einträge Nutzern gezeigt',
    },
    hiddenBy: {
      track: 'Vor Nutzern verborgen',
      album: 'Vor Nutzern verborgen, zusammen mit dem Album',
      artist: 'Vor Nutzern verborgen, zusammen mit dem Interpreten',
    },
    title: 'Vor Nutzern verborgen',
    hint: 'Alle sehen jeden heruntergeladenen Song. Was du hier verbirgst, sehen Nutzer nicht mehr; Admins sehen weiterhin alles. Verberge Songs, Alben oder Interpreten über die Bibliothek.',
    none: 'Nichts ist verborgen. Nutze „Vor Nutzern verbergen“ bei einem Song, Album oder Interpreten in der Bibliothek.',
    group: {
      artists: 'Interpreten',
      albums: 'Alben',
      tracks: 'Songs',
    },
  },
  users: {
    title: 'Benutzer',
    hint: 'Wer sich an diesem Server anmelden kann. Admins können alles ändern; Benutzer können Musik hören, suchen und herunterladen sowie ihr eigenes Konto ändern.',
    count: {
      one: '{count} Benutzer',
      other: '{count} Benutzer',
    },
    add: 'Benutzer hinzufügen',
    you: 'Du',
    edit: '{name} bearbeiten',
    delete: '{name} löschen',
    everyoneGroup: 'Alle',
    signOutAll: 'Alle abmelden',
    signOutAllHint:
      'Trennt alle App-Kopplungen und meldet alle Benutzer in jedem Browser ab - auch dich.',
    signOutAllTitle: 'Alle abmelden?',
    signOutAllBody:
      'Alle Benutzer müssen sich erneut anmelden und ihre Apps wieder koppeln.',
    editTitle: '{name} bearbeiten',
    addTitle: 'Benutzer hinzufügen',
    newPassword: 'Neues Passwort',
    newPasswordHint:
      'Lass das Feld leer, um das aktuelle Passwort beizubehalten. Ein neues Passwort meldet die Person in ihren Browsern ab.',
    role: 'Rolle',
    roleAdminHint:
      'Alles: alle Einstellungen, Benutzer und das Aktivitätsprotokoll.',
    roleUserHint:
      'Musik hören, suchen, herunterladen und liken; unter „Einstellungen“ nur „Allgemein“, „Apps“ und „Über“.',
    lastSignIn: 'Angemeldet {when}',
    neverSignedIn: 'Noch nie angemeldet',
    defaultPassword: 'Standardpasswort',
    tracksStat: { one: '{count} Titel', other: '{count} Titel' },
    likesStat: { one: '{count} Like', other: '{count} Likes' },
    playlistsStat: { one: '{count} Playlist', other: '{count} Playlists' },
    trafficStat: 'eingehend {down} · ausgehend {up}',
    usageTotal: 'Bibliothek insgesamt',
    deleteTitle: '{name} löschen?',
    deleteBody:
      'Die Apps werden entkoppelt und die Browser abgemeldet. Dateien bleiben in der Bibliothek; Likes, Playlists und Überwachungen werden gelöscht.',
    deleteConfirm: 'Löschen',
  },
  activity: {
    nowTitle: 'Wird gerade abgespielt',
    nowHint:
      'Was in den einzelnen Browsern und Apps läuft. Wird alle paar Sekunden aktualisiert.',
    nowEmpty: 'Gerade wird nichts abgespielt.',
    paused: 'Pausiert',
    logTitle: 'Verlauf',
    logHint:
      'Aktivitäten aller Benutzer: Anmeldungen, abgespielte Titel, Downloads und Änderungen. Wird 90 Tage gespeichert.',
    filterUser: 'Benutzer',
    filterKind: 'Aktivität',
    logEmpty: 'Noch keine Einträge vorhanden.',
    someone: 'Jemand',
    more: 'Mehr anzeigen',
    allUsers: 'Alle Benutzer',
    allKinds: 'Alles',
    kinds: {
      login: 'Anmeldungen',
      login_failed: 'Fehlgeschlagene Anmeldungen',
      logout: 'Abmeldungen',
      playback: 'Abgespielte Titel',
      download: 'Downloads',
      like: 'Likes',
      unlike: 'Likes entfernt',
      delete: 'Gelöschte Dateien',
      audio_replaced: 'Audio ersetzt',
      album_compilation: 'Markierte Compilations',
      lyrics_offset: 'Liedtext-Timing angepasst',
      library_hidden: 'Vor Nutzern verborgene Einträge',
      library_shown: 'Nutzern gezeigte Einträge',
      device_paired: 'Apps gekoppelt',
      device_unpaired: 'Apps entkoppelt',
      user_created: 'Benutzer hinzugefügt',
      user_updated: 'Benutzer geändert',
      user_deleted: 'Benutzer gelöscht',
      password_changed: 'Passwörter geändert',
      settings_changed: 'Einstellungen geändert',
    },
    did: {
      login: 'hat sich angemeldet',
      login_failed: 'konnte sich nicht anmelden (falsches Passwort)',
      logout: 'hat sich abgemeldet',
      playback: 'hat {what} abgespielt',
      download: 'hat {what} heruntergeladen',
      like: 'hat {what} gelikt',
      unlike: 'hat den Like für {what} entfernt',
      delete: 'hat {what} gelöscht',
      audio_replaced: 'hat das Audio von {what} ersetzt',
      album_compilation:
        'hat geändert, ob {what} eine Various-Artists-Compilation ist',
      lyrics_offset: 'hat das Liedtext-Timing von {what} angepasst',
      library_hidden: 'hat {what} vor Nutzern verborgen',
      library_shown: 'hat {what} Nutzern gezeigt',
      device_paired: 'hat {what} gekoppelt',
      device_unpaired: 'hat die Kopplung von {what} aufgehoben',
      user_created: 'hat den Benutzer {what} hinzugefügt',
      user_updated: 'hat den Benutzer {what} geändert',
      user_deleted: 'hat den Benutzer {what} gelöscht',
      password_changed: 'hat das Passwort von {what} geändert',
      settings_changed: 'hat Einstellungen geändert: {what}',
    },
  },
  discover: {
    title: 'Entdecken',
    subtitle:
      'Künstler, die du noch nicht kennst - empfohlen anhand deiner Bibliothek und deiner Wiedergaben.',
    refresh: 'Aktualisieren',
    hiddenButton: 'Ausgeblendete Künstler ({count})',
    emptyLibraryTitle: 'Noch keine Empfehlungen möglich',
    emptyLibraryBody:
      '„Entdecken“ schlägt Künstler anhand deiner Bibliothek vor. Lade zuerst etwas Musik herunter.',
    findMusic: 'Musik finden',
    failed: 'Empfehlungen konnten nicht geladen werden',
    noneTitle: 'Keine neuen Empfehlungen',
    noneBody:
      'Alle für deine Bibliothek vorgeschlagenen Künstler sind bereits enthalten oder ausgeblendet. Lade mehr Musik herunter oder höre weitere Titel, um neue Empfehlungen zu erhalten.',
    partial:
      'Einige deiner Künstler konnten gerade nicht geprüft werden. Deshalb ist diese Liste kürzer als sonst. Versuche es später erneut.',
    because: 'Weil dir {names} gefällt',
    moreFor: 'Weitere Empfehlungen für {name}',
    findSongs: 'Titel finden',
    openDeezer: 'Auf Deezer öffnen',
    notInterested: 'Kein Interesse',
    hidden: '{name} wird nicht mehr vorgeschlagen',
    undo: 'Rückgängig',
    actionFailed: 'Ein Fehler ist aufgetreten. Versuche es erneut.',
    hiddenTitle: 'Ausgeblendete Künstler',
    hiddenBody: 'Diese Künstler werden unter „Entdecken“ nie vorgeschlagen.',
    hideByName: 'Künstler ausblenden',
    hideByNamePlaceholder: 'Künstlername',
    hide: 'Ausblenden',
    unhide: 'Wieder anzeigen',
    hiddenEmpty: 'Keine Künstler ausgeblendet.',
    listensBody:
      'Ein Titel zählt für „Entdecken“, sobald mindestens die Hälfte oder vier Minuten davon abgespielt wurden.',
    clearListens: 'Hörverlauf löschen',
    clearListensTitle: 'Hörverlauf löschen?',
    clearListensBody:
      '„Entdecken“ vergisst, was du abgespielt hast. Deine Bibliothek und Lieblingssongs bleiben unverändert.',
    listensCleared: 'Hörverlauf gelöscht',
    artistsTitle: 'Künstler für dich',
    showAll: 'Alle anzeigen ({count})',
    showLess: 'Weniger anzeigen',
    albumsTitle: 'Alben für dich',
    albumsBody:
      'Die bekanntesten Alben von Künstlern, die dir gefallen könnten.',
    moreAlbumsTitle: 'Mehr von deinen Künstlern',
    moreAlbumsBody:
      'Beliebte Alben von Künstlern, die du bereits kennst, aber noch nicht in deiner Bibliothek hast.',
    playlistsTitle: 'Playlists für dich',
    playlistsBody:
      'Die wichtigsten Titel von Künstlern, die dir gefallen könnten: Deezer-Playlists „100 %“ und Spotify-Playlists „This Is“.',
    onPlatform: 'Auf {name}',
    essentialsOf: 'Die wichtigsten Titel von {name}',
    collectionsFailed:
      'Alben und Playlists konnten gerade nicht geladen werden. Versuche es später erneut.',
    poweredBy:
      'Künstlerempfehlungen stammen von Deezer; Alben von Deezer und Spotify; Playlists von beiden Diensten.',
  },
  podcasts: {
    title: 'Podcasts',
    subtitle:
      'Abonniere einen Podcast, damit neue Folgen automatisch heruntergeladen werden.',
    addTitle: 'Podcast hinzufügen',
    addBody:
      'Füge die URL eines RSS-Feeds oder einen Spotify-Link zu einem Podcast oder einer Folge ein oder gib einen Namen ein.',
    findPlaceholder: 'RSS-Feed, Spotify-Link oder Podcastname',
    find: 'Suchen',
    noResults: 'Keine Podcasts gefunden',
    findFailed:
      'Der Link oder die Suche hat nicht funktioniert - versuche es erneut',
    alreadySubscribed: 'Du hast diesen Podcast bereits abonniert',
    keep: 'Behalten',
    retentionAll: 'Alle neuen Folgen',
    retentionCount: {
      one: 'Neueste Folge',
      other: 'Neueste {count} Folgen',
    },
    subscribe: 'Abonnieren',
    subscribed: '{name} abonniert',
    emptyTitle: 'Noch keine Podcasts',
    emptyBody:
      'Abonniere oben einen Podcast, damit seine Folgen hier erscheinen.',
    kicker: 'Podcast',
    notFound: 'Dieser Podcast ist nicht mehr abonniert',
    noEpisodesTitle: 'Noch keine Folgen',
    noEpisodesBody: 'Downtify prüft diesen Feed automatisch.',
    download: 'Folge herunterladen',
    downloadFailed: 'Die Folge konnte nicht heruntergeladen werden',
    played: 'Abgespielt',
    markPlayed: 'Als abgespielt markieren',
    markUnplayed: 'Als nicht abgespielt markieren',
    removeDownload: 'Download entfernen',
    resumeAt: 'Bei {time} fortsetzen',
    unsubscribe: 'Abo beenden',
    unsubscribeKeepFiles: 'Abo beenden, Folgen behalten',
    skipBack: '15 Sekunden zurück',
    skipForward: '30 Sekunden vor',
    playbackSpeed: 'Wiedergabegeschwindigkeit',
  },
  confirm: {
    stopWatchingManyTitle: {
      one: '{count} Überwachung beenden?',
      other: '{count} Überwachungen beenden?',
    },
    deleteTrackTitle: '„{title}“ löschen?',
    deleteTracksTitle: '{count} Titel löschen?',
    deleteTracksBody:
      'Die Dateien werden vom Datenträger gelöscht. Playlists mit diesen Titeln werden aktualisiert.',
    deletePlaylistTitle: 'Playlist „{name}“ löschen?',
    deletePlaylistBody:
      'Die Titel werden vom Datenträger gelöscht - auch wenn andere Playlists sie verwenden. Die M3U-Datei wird ebenfalls entfernt.',
    deleteManualPlaylistBody:
      'Die Playlist wird entfernt. Die Titel bleiben in deiner Bibliothek.',
    clearQueueTitle: 'Warteschlange leeren?',
    clearQueueBody:
      'Wartende und abgeschlossene Elemente werden aus der Liste entfernt. Heruntergeladene Dateien bleiben erhalten.',
    stopWatchingTitle: 'Überwachung von „{name}“ beenden?',
    stopWatchingBody: 'Heruntergeladene Titel bleiben in deiner Bibliothek.',
    removeEpisodeTitle: 'Download von „{name}“ entfernen?',
    removeEpisodeBody:
      'Die Folge wird nicht erneut automatisch heruntergeladen. Du kannst sie jederzeit auf der Podcastseite erneut herunterladen.',
    unsubscribeTitle: '„{name}“ nicht mehr abonnieren?',
    unsubscribeBody: 'Die heruntergeladenen Folgen werden ebenfalls entfernt.',
    unsubscribeKeepBody:
      'Heruntergeladene Folgen bleiben erhalten; nur das Abo wird beendet.',
    removeArtistPhotoTitle: 'Foto von {name} entfernen?',
    removeArtistBannerTitle: 'Banner von {name} entfernen?',
    removeArtistArtBody:
      'Dadurch wird nur die gespeicherte Bilddatei entfernt - alles andere bleibt unverändert.',
  },
  toast: {
    playingNext: {
      one: 'Wird als Nächstes abgespielt',
      other: '{count} Titel werden als Nächstes abgespielt',
    },
    addedToQueue: {
      one: 'Zur Warteschlange hinzugefügt',
      other: '{count} Titel zur Warteschlange hinzugefügt',
    },
    deleted: { one: 'Titel gelöscht', other: '{count} Titel gelöscht' },
    releasedShared: {
      one: '{count} Song bleibt in der gemeinsamen Bibliothek (jemand anderes hat ihn auch heruntergeladen)',
      other:
        '{count} Songs bleiben in der gemeinsamen Bibliothek (andere haben sie auch heruntergeladen)',
    },
    deletePartial: {
      one: '{count} Datei konnte nicht gelöscht werden',
      other: '{count} Dateien konnten nicht gelöscht werden',
    },
    deleteFailed: 'Löschen fehlgeschlagen',
    zipStarted: {
      one: 'Download wird vorbereitet …',
      other: '{count} Titel werden als ZIP vorbereitet …',
    },
    zipFailed: 'ZIP-Datei konnte nicht vorbereitet werden',
    queuedTracks: {
      one: '{name} zur Warteschlange hinzugefügt',
      other: '{count} Titel von {name} zur Warteschlange hinzugefügt',
    },
    queuedMissing: {
      one: '{count} fehlenden Titel zur Warteschlange hinzugefügt',
      other: '{count} fehlende Titel zur Warteschlange hinzugefügt',
    },
    playlistComplete: 'Nichts fehlt - die Playlist ist vollständig',
    playlistDeleted: '„{name}“ gelöscht',
    csvQueued: {
      one: '{count} Titel aus der CSV zur Warteschlange hinzugefügt',
      other: '{count} Titel aus der CSV zur Warteschlange hinzugefügt',
    },
    watching: '{name} wird überwacht',
    actionFailed: 'Ein Fehler ist aufgetreten',
  },
  source: {
    from: 'Heruntergeladen von {source}',
  },
  doctor: {
    formatsTitle: 'Formate umwandeln',
    formatsHint:
      'Dateien der Bibliothek in Formaten, die du nicht willst, etwa FLACs aus der Zeit vor deinen Formatregeln. Jede wird zu einer MP3 in deiner Download-Qualität, die ihre Playlists, Likes und Beobachtungen übernimmt, wie beim Zusammenführen von Duplikaten.',
    formatsPick: 'Formate',
    formatsPickHint:
      'Wähle die Formate, nach denen gesucht wird. Ein verlustfreies Format (FLAC, WAV, AIFF, APE, WavPack) klingt als MP3 320 gleich; ein verlustbehaftetes (M4A, OGG, Opus) verliert bei erneuter Umwandlung etwas.',
    formatsFind: 'Dateien suchen',
    formatsNone: 'Keine {formats}-Dateien in der Bibliothek.',
    formatsFound: 'Dateien in {formats}: {count}, insgesamt {size}.',
    formatsEstimate: 'Als MP3 {bitrate}k: etwa {size}, spart etwa {saved}.',
    formatsDuplicatesFirst:
      'Führe zuerst doppelte Songs zusammen, damit jeder Song nur einmal umgewandelt wird.',
    formatsLeftovers:
      '{count} weitere {formats}-Dateien ({size}) liegen im Download-Ordner von slskd. Die Bibliothek-Seite zählt sie mit, aber es sind slskd-Reste, keine Bibliothekssongs: Der Abschnitt „slskd-Reste“ entfernt die, die die Bibliothek schon hat.',
    formatsListLabel: 'Umzuwandelnde Dateien',
    formatsAbout: 'etwa {size}',
    formatsConvert: 'In MP3 {bitrate}k umwandeln ({count})',
    formatsConvertTitle: 'Diese Dateien umwandeln?',
    formatsConvertBody:
      'Umzuwandelnde Dateien: {count}. Jede wird zu einer MP3 mit {bitrate}k mit denselben Tags, Cover und Songtexten, übernimmt ihre Playlists, Likes und Beobachtungen, und das Original kommt {where}. Das kann dauern; zwischen den Dateien kannst du anhalten.',
    formatsConvertConfirm: 'Umwandeln',
    formatsConverted: 'Umgewandelt: {count}. Gespart: {saved}.',
    formatsStopped: 'Angehalten. Unverändert gelassen: {count}.',
    formatsInTrash: 'Die Originale liegen 30 Tage im Musik-Papierkorb.',
    formatsDeleted: 'Die Originale wurden gelöscht.',
    formatsFailed: 'Nicht umwandelbar, unverändert gelassen: {count}',
    broken: {
      title: 'Defekte Songs',
      hint: 'Songs, die nicht abspielen: leere Dateien oder Dateien, die sich nicht als Audio lesen lassen, oft Reste eines mittendrin abgebrochenen Downloads. Jeder lässt sich wie jeder Song neu herunterladen, und die neue Datei übernimmt seine Playlists, Likes und Watches. Findet auch die Reste unfertiger Downloads (.part, .ytdl, .webm).',
      find: 'Defekte Songs suchen',
      none: 'Keine defekten Songs.',
      found: 'Defekte Songs: {count}.',
      unknownNote:
        'Downtify kann nicht sagen, welche Songs das sind (kein Eintrag, keine Tags, kein Name „Künstler - Titel“), daher lassen sie sich nicht neu herunterladen: {count}.',
      reasonEmpty: 'leere Datei',
      reasonUnreadable: 'nicht als Audio lesbar',
      reasonDamaged: 'spielt beschädigt ab',
      thorough: 'Gründliche Prüfung: jeden Song einmal dekodieren',
      thoroughHint:
        'Findet auch Songs, die lesbar sind, aber beschädigt abspielen (viel kürzer als angegeben oder voller Dekodierfehler), wie YouTubes Premium-Opus-Stream manchmal ankommt. Langsam: Eine ganze Bibliothek zu dekodieren kann auf einem kleinen Server Stunden dauern. Nicht jedes Mal nötig; nach einer Reihe schlechter YouTube-Downloads oder ab und zu.',
      unknown: 'unbekannter Song',
      listLabel: 'Defekte Songs',
      again: 'Neu herunterladen ({count})',
      againTitle: 'Diese Songs neu herunterladen?',
      againBody:
        'Neu herunterzuladende Songs: {count}. Jeder wird aus deinen Quellen in deiner Reihenfolge geladen, die neue Datei übernimmt Playlists, Likes und Watches der defekten, und die defekte Datei kommt {where}. Ein Song, der sich nicht laden lässt, behält seine Datei wie sie war. Das kann dauern; du kannst zwischen den Songs anhalten.',
      againConfirm: 'Neu herunterladen',
      replaced: 'Neu heruntergeladen: {count}.',
      stopped: 'Angehalten. Unverändert gelassen: {count}.',
      failed:
        'Konnten nicht neu heruntergeladen werden, unverändert gelassen: {count}',
      leftovers: 'Reste unfertiger Downloads: {count} · {size}',
      leftoversNone: 'Keine Reste unfertiger Downloads.',
      leftoversRemove: 'Reste entfernen',
      leftoversTitle: 'Diese Reste entfernen?',
      leftoversBody:
        'Endgültig zu entfernende Dateien: {count} ({size}). Es sind Teile nie fertiger Downloads (.part, .ytdl, .webm…), keine Songs.',
      leftoversConfirm: 'Entfernen',
      leftoversRemoved: 'Entfernt: {count} · {size}.',
      badge: 'Zu beheben: {count}',
      error: {
        missing: 'die Datei ist weg',
        broken_plays: 'sie spielt jetzt',
        broken_unknown: 'Downtify kann nicht sagen, welcher Song es ist',
        broken_download_failed: 'keine deiner Quellen hatte ihn',
      },
    },
    albums: {
      title: 'Unvollständige Alben',
      hint: 'Alben, von denen du nur einige Songs hast, wie sie beim Importieren von Playlists entstehen. Jedes Album wird so nachgeschlagen wie bei „Album vervollständigen“ (Deezer, sonst YouTube Music), und ein Song zählt nur, wenn du ihn auf diesem Album hast. Was jede Suche findet, wird einige Wochen gespeichert, daher geht eine erneute Prüfung schnell.',
      scope: 'Zu prüfende Alben',
      scopeEvery: 'Alle Alben',
      scopeAtLeast: 'Mindestens {count} Songs',
      compilations: 'Compilations einbeziehen (Various Artists)',
      scopeHint:
        'Die erste Prüfung schlägt jedes Album nach, im Rahmen der Limits von Deezer, daher dauert eine große Bibliothek eine Weile; du kannst sie jederzeit stoppen. Spätere Prüfungen schlagen nur neue Alben nach.',
      check: 'Alben prüfen',
      checked: {
        one: '{count} Album geprüft · {when}',
        other: '{count} Alben geprüft · {when}',
      },
      count: {
        incomplete: 'Unvollständig: {count}',
        complete: 'Vollständig: {count}',
        not_found: 'Nicht gefunden: {count}',
        failed: 'Nicht prüfbar: {count}',
        ignored: 'Kein Interesse: {count}',
      },
      lookups:
        'Jetzt nachgeschlagen: {looked} · Aus früheren Prüfungen: {kept}',
      stopped: 'Gestoppt. Nicht geprüft: {count}.',
      failedHint:
        'Konnten nicht nachgeschlagen werden (Deezer antwortete nicht und YouTube Music hatte nichts); später erneut prüfen: {names}',
      capped:
        'Aufgeführt: die {count}, die am nächsten an vollständig sind. Lade einige herunter oder lege sie beiseite und prüfe dann erneut für den Rest.',
      none: 'Keine unvollständigen Alben.',
      selectAll: 'Alle auswählen ({count})',
      selectHint:
        'Hake Alben an, um herunterzuladen, was ihnen fehlt, oder prüfe eines, um Songs oder eine andere Edition zu wählen.',
      selectAlbum: '{title} auswählen',
      listLabel: 'Unvollständige Alben',
      owned: '{owned} von {total}',
      missing: {
        one: '{count} fehlt',
        other: '{count} fehlen',
      },
      queued: {
        one: '{count} Song in der Warteschlange',
        other: '{count} Songs in der Warteschlange',
      },
      review: 'Prüfen',
      ignore: 'Kein Interesse',
      ignoredToast: '{album} wird nicht mehr aufgeführt.',
      ignored: 'Kein Interesse: {count} (nicht aufgeführt)',
      listAgain: 'Wieder aufführen',
      selected: {
        one: '{count} Album · fehlende Songs: {songs}',
        other: '{count} Alben · fehlende Songs: {songs}',
      },
      download: {
        one: '{count} fehlenden Song herunterladen',
        other: '{count} fehlende Songs herunterladen',
      },
      downloadTitle: 'Die fehlenden Songs herunterladen?',
      downloadBody:
        'Herunterzuladende Songs: {songs}, aus Alben: {count}. Sie werden aus deinen Quellen in deiner Reihenfolge geladen und landen in ihrem Album (und dessen Ordner), wie bei „Album vervollständigen“. Songs, die seit der Prüfung in die Bibliothek kamen, werden übersprungen.',
      downloadConfirm: 'Herunterladen',
      queuedToast: 'Songs in der Warteschlange: {count} (Alben: {albums}).',
      skippedOwned: 'Seit der Prüfung schon in der Bibliothek: {count}.',
      failedAlbums: 'Nicht eingereiht: {names}.',
      badge: '{count} unvollständig',
      error: {
        albums_not_listed: 'nicht in der letzten Prüfung',
        albums_not_in_library: 'nicht mehr in der Bibliothek',
        albums_check_again: 'erst erneut prüfen',
        albums_edition_unknown: 'diese Edition wurde nicht gefunden',
      },
    },
    convertError: {
      missing: 'die Datei ist weg',
      convert_failed: 'ffmpeg konnte sie nicht lesen',
      convert_length: 'die MP3 hat eine andere Länge',
      convert_exists: 'eine MP3 mit diesem Namen gibt es schon',
      convert_no_ffmpeg: 'ffmpeg ist nicht installiert',
      convert_trash: 'der Musik-Papierkorb deckt ihren Ordner nicht ab',
      convert_remove: 'das Original ließ sich nicht entfernen, beide bleiben',
      convert_playing: 'sie lief gerade, darum blieb sie, wie sie ist',
      convert_busy:
        '„Bibliothek verbessern“ lief, darum blieb sie, wie sie ist; wandle erneut um, wenn es fertig ist',
      convert_error:
        'etwas Unerwartetes ging schief; Details stehen im Server-Log',
      dedupe_missing: 'die Datei ist weg',
      dedupe_invalid: 'keine Datei der Bibliothek',
      dedupe_replacement_pending: 'Audio ersetzen arbeitet noch daran',
    },
    title: 'Doktor',
    intro:
      'Neuere Downtify-Versionen beheben Probleme ab dann, aber Dateien und Playlists einer älteren Version bleiben, wie sie waren. Der Doktor findet diese Reste und repariert, was nachweislich sicher ist.',
    checkup: 'Gesundheitscheck',
    checkupHint:
      'Prüft slskd-Reste, doppelte Songs und Playlists und was Navidrome zeigt. Ändert nichts.',
    lastCheckup: 'Zuletzt geprüft: {when}',
    runCheckup: 'Jetzt prüfen',
    stop: 'Stoppen',
    step: {
      convert: 'Dateien werden umgewandelt…',
      convert_publish: 'Bibliothek wird aktualisiert…',
      broken_list: 'Dateien der Bibliothek werden aufgelistet…',
      broken_read: 'Jeder Song wird geprüft…',
      broken_decode: 'Jeder Song wird dekodiert…',
      redownload: 'Songs werden neu heruntergeladen…',
      leftovers_clean: 'Reste werden entfernt…',
      albums_list: 'Bibliothek wird gelesen…',
      albums_check: 'Alben werden nachgeschlagen…',
      starting: 'Startet…',
      library: 'Bibliothek wird gelesen…',
      playlists: 'Playlists werden gelesen…',
      duplicates: 'Suche nach doppelten Songs…',
      monitor: 'Überwachte Playlists werden geprüft…',
      navidrome: 'Navidrome wird gefragt…',
      pausing: 'Warten, bis laufende Downloads fertig sind…',
      listing: 'slskd-Ordner wird aufgelistet…',
      verifying: 'Audio wird mit der Bibliothek verglichen…',
      deleting: 'Wird entfernt…',
      navidrome_scan: 'Warten auf den Navidrome-Scan…',
      dedupe_check: 'Kopien werden geprüft…',
      dedupe_relink: 'Playlists, Likes und Überwachungen werden verschoben…',
      dedupe_remove: 'Die anderen Kopien werden entfernt…',
      dedupe_group: 'Doppelte Songs werden zusammengeführt…',
      dedupe_publish: 'Bibliothek wird aktualisiert…',
      merging: 'Playlists werden zusammengeführt…',
    },
    slskdTitle: 'slskd-Reste',
    slskdHint:
      'Ältere Versionen ließen jede Soulseek-Datei nach dem Kopieren in die Bibliothek im slskd-Ordner liegen. Zum Löschen angeboten wird nur eine Datei, deren Audio mit einem Bibliothekssong identisch ist.',
    slskdLeftovers: 'Dateien im slskd-Ordner',
    slskdNotChecked: 'Den Gesundheitscheck starten, um sie zu zählen.',
    slskdInPlace:
      'Dateien bleiben im slskd-Ordner, er gehört also zur Bibliothek. Nichts aufzuräumen.',
    slskdFound: 'Keine Bibliothekssongs: {files} · {size}',
    slskdCheck: 'Downloads pausieren und prüfen',
    slskdCheckTitle: 'slskd-Reste prüfen?',
    slskdCheckBody:
      'Zuerst werden Downloads pausiert und laufende zu Ende geführt, damit beim Vergleichen nichts geschrieben wird. Gelöscht wird erst nach deiner Bestätigung.',
    queueHeld:
      'Downloads sind pausiert, solange du entscheidest. Nach einer Stunde laufen sie von selbst weiter.',
    slskdKeepResume: 'Behalten und Downloads fortsetzen',
    status: {
      verified: 'Identisch in der Bibliothek',
      different: 'Ähnlich, nicht identisch',
      unmatched: 'Nicht in der Bibliothek',
      unreadable: 'Nicht lesbar',
      recent: 'Kürzlich geändert',
      missing: 'Verschwunden',
    },
    slskdVerifiedHint:
      'Jede davon hat bitgenau dasselbe Audio wie die darunter genannte Bibliotheksdatei.',
    showMore: 'Mehr zeigen',
    slskdDelete: 'Identische Kopien löschen ({files} · {size})',
    slskdDeleteTitle: 'Identische Kopien löschen?',
    slskdDeleteBody:
      'Aus dem slskd-Ordner zu entfernende Dateien: {files} ({size}). Jede wird direkt davor erneut geprüft: unverändert, und ihre Bibliothekskopie noch da. Danach laufen die Downloads weiter.',
    slskdDeleteConfirm: 'Löschen',
    slskdCleaned: 'Entfernt: {files} · frei: {size}',
    slskdKeptChanged:
      'Behalten, weil geändert oder Bibliothekskopie fehlte: {files}',
    checkGone: 'Die Dateien sind von der Platte verschwunden',
    checkQueueResumed: 'Downloads fortgesetzt',
    checkNavidromeScan: 'Navidrome hat neu gescannt',
    playlistsTitle: 'Doppelte Playlists',
    playlistsHint:
      'Zwei M3U-Dateien für eine Playlist, etwa eine, die dort liegen blieb, wo eine ältere Version schrieb. Zusammenführen behält jeden Song einmal, das Cover und eine Datei. Die Originale werden vorher gesichert.',
    playlistsOk: 'Jede Playlist hat eine M3U-Datei.',
    groupReason: {
      name: 'Gleicher Name',
      songs: 'Gleiche Songs',
      manual: 'Deine Auswahl',
      assistant: 'Vom Assistenten gewählt',
    },
    songsCount: 'Songs: {count}',
    hasCover: 'Hat ein Cover',
    keeps: 'Bleibt',
    ai: {
      title: 'KI-Helfer',
      hint: 'Lass einen KI-Assistenten wie Claude die Funde des Doctors mit dir durchgehen. Sag ihm in einfachen Worten, was du willst: Er erklärt jede Gruppe und schlägt vor, was zu tun ist, und du entscheidest.',
      helper: 'KI-Helfer',
      offHint:
        'Aus. Starte ihn, wenn du Hilfe möchtest. Er stoppt von selbst nach 2 Stunden ohne Nutzung und wenn Downtify neu startet.',
      connected:
        'An · {client} ist verbunden · stoppt nach {minutes} Min. ohne Nutzung',
      waitingForAi:
        'An · wartet auf einen Assistenten · stoppt nach {minutes} Min. ohne Nutzung',
      start: 'KI-Helfer starten',
      stop: 'Stoppen',
      on: 'An',
      waitingBadge: '{count} zu prüfen',
      whoTitle: 'Welche KI-Apps sich verbinden können',
      whoCode:
        'Claude Code (im Terminal oder in der Claude-Desktop-App) auf einem Computer, der diesen Server erreicht, im Heimnetz oder über Tailscale.',
      whoDesktop:
        'Claude Desktop, über eine kleine Brücke (braucht Node.js auf diesem Computer).',
      whoWeb:
        'Claude im Web oder auf dem Handy: nur, wenn dieser Server aus dem Internet per HTTPS erreichbar ist (zum Beispiel mit Tailscale Funnel oder Cloudflare Tunnel).',
      whoChatgpt:
        'ChatGPT: braucht den Entwicklermodus (nicht in jedem Abo) und denselben Internetzugang.',
      scope:
        'Er hilft in jedem Doctor-Bereich: doppelte Playlists, doppelte Songs (auch Remixe und andere Versionen, die die Prüfung nicht gruppiert), Songs, die unter einer neuen Spotify-ID erneut geladen wurden, slskd-Reste und Navidrome. Er schaut und schlägt vor; nichts ändert sich, bevor ein Vorschlag angewendet wird.',
      connectTitle: 'Assistenten verbinden',
      clientCode: 'Claude Code',
      clientDesktop: 'Claude Desktop',
      clientOther: 'Andere Apps',
      codeHint:
        'Führe das einmal in einem Terminal aus, starte dann Claude Code und füge die erste Nachricht unten ein.',
      desktopHint:
        'Füge das in claude_desktop_config.json ein (Einstellungen › Entwickler › Konfiguration bearbeiten), speichere und starte Claude Desktop neu.',
      otherHint:
        'Jede App, die MCP über HTTP spricht: Gib ihr diese Adresse und diesen Header.',
      keyHint:
        'Der Schlüssel ändert sich bei jedem Start des Helfers und gilt nicht mehr, sobald du ihn stoppst. Behalte ihn für dich: Solange der Helfer läuft, kann jeder damit deine Playlists ändern.',
      copy: 'Kopieren',
      copied: 'Kopiert',
      copyFailed:
        'Kopieren ging nicht. Markiere den Text und kopiere ihn von Hand.',
      firstTitle: 'Erste Nachricht an deinen Assistenten',
      firstHint:
        'Füge das zum Start ein und sag dann in deinen eigenen Worten, was du willst.',
      firstMessage:
        'Nutze die downtify-doctor-Werkzeuge, um mir beim Aufräumen meiner Downtify-Bibliothek zu helfen. Beginne mit get_overview (führe eine Prüfung durch, wenn sie alt ist) und sag mir dann in einfachen Worten, was der Doctor in jedem Bereich gefunden hat. Geh einen Bereich nach dem anderen durch: Erkläre bei jedem Fund, was drin ist, was sich unterscheidet und was du empfiehlst. Wende nichts an: Mach Vorschläge, damit ich sie in Downtify prüfen kann.',
      canApply: 'Assistent darf anwenden, was du im Chat bestätigst',
      canApplyHint:
        'Aus: Du drückst hier auf Anwenden. An: Sobald du im Chat zustimmst, darf der Assistent diese Vorschläge selbst anwenden. Schaltet sich bei jedem Start des Helfers wieder aus.',
      suggestionsTitle: 'Vorschläge des Assistenten',
      none: 'Noch keine Vorschläge.',
      decisionMerge: 'Zusammenführen',
      decisionApart: 'Verschiedene Playlists',
      why: 'Warum:',
      apply: 'Anwenden',
      dismiss: 'Verwerfen',
      applyAll: 'Alle anwenden ({count})',
      clear: 'Erledigte entfernen',
      state: {
        queued: 'In der Warteschlange',
        waiting: 'Wartet auf dich',
        applying: 'Wird angewendet…',
        applied: 'Erledigt',
        failed: 'Fehlgeschlagen',
      },
      decisionKeep: 'Eine Kopie behalten',
      decisionSongsApart: 'Verschiedene Songs',
      decisionClean: 'Reste löschen',
      decisionNavidrome: 'Navidrome aufräumen',
      songsTrash:
        'Die anderen Kopien kommen in den Musik-Papierkorb und lassen sich 30 Tage lang wiederherstellen. Ihre Playlists, Likes und Beobachtungen wechseln vorher zur behaltenen Kopie.',
      songsForGood:
        'Der Musik-Papierkorb ist aus: Die anderen Kopien werden endgültig gelöscht. Ihre Playlists, Likes und Beobachtungen wechseln vorher zur behaltenen Kopie.',
      slskdSummary:
        '{count} Dateien · {size}, jeweils dasselbe Audio wie eine Datei der Bibliothek',
      andMore: 'und {count} weitere',
      ndRemoved: 'Wird entfernt',
      ndImport:
        'Schaltet außerdem „Navidrome die M3U-Playlists importieren lassen“ ein, damit Downtify keine zweite Kopie mehr anlegt.',
      lockedHint:
        'Eine Reparatur hat diesen Bereich verändert. Führe die Prüfung erneut aus, bevor du diese anwendest.',
      section: {
        playlists: 'Doppelte Playlists',
        songs: 'Doppelte Songs',
        slskd: 'slskd-Reste',
        navidrome: 'Navidrome',
      },
      ndKind: {
        import: 'Aus einer M3U importiert',
        downtify: 'Kopie von Downtify',
        other: 'Andere',
      },
    },
    outOfDate: 'Veraltet',
    staleHint:
      'Eine Reparatur in einem anderen Bereich kann geändert haben, was hier gefunden wurde. Prüfe erneut, bevor du hier etwas änderst.',
    checkAgain: 'Erneut prüfen',
    coverOf: 'Cover von {name}',
    noCover: 'Kein Cover',
    decideMerge: 'Zusammenführen',
    decideApart: 'Verschiedene Playlists',
    decideHint: 'Für jede Gruppe wählen, dann alles auf einmal anwenden.',
    kindLabel: 'Anzeigen',
    kindAll: 'Alle',
    applyCounts: '{merge} zusammenführen · {apart} getrennt lassen',
    applyChanges: 'Änderungen anwenden',
    clearChoices: 'Auswahl löschen',
    applyTitle: 'Diese Änderungen anwenden?',
    applyBody:
      '{merge} Gruppen zusammenführen und {apart} getrennt lassen. Die ursprünglichen M3U-Dateien werden vorher gesichert, Navidrome wird am Ende einmal neu gescannt.',
    appliedMerged: '{count} Gruppen zusammengeführt.',
    appliedApart:
      '{count} Gruppen bleiben getrennt und werden nicht mehr aufgeführt.',
    appliedFailed: 'Nicht zusammengeführt: {names}',
    playlistsKeptApart:
      '{count} Gruppen, die du als verschiedene Playlists markiert hast, werden nicht aufgeführt',
    folder: {
      title: 'Was in slskds Ordner liegt',
      total: '{files} Dateien · {size}',
      files: '{count} Dateien',
      library: 'Songs der Bibliothek',
      libraryHint: 'Was die Speicherseite als slskd-Songs zählt.',
      leftover: 'Überbleibsel',
      leftoverHint:
        'Kopien, die die slskd-Prüfung oben mit der Bibliothek vergleicht.',
      unlisted_audio: 'Audio, das Downtify nicht kennt',
      unlisted_audioHint:
        'Nie importiert oder nach einem fehlgeschlagenen Import behalten. Nicht in der Bibliothek und nirgends sonst gezählt.',
      other: 'Andere Dateien',
      otherHint: 'Cover, Songtexte und alles, was kein Song ist.',
      otherKinds: 'Andere Dateien nach Typ:',
      unlisted_audioList: 'Größte Audiodateien, die Downtify nicht kennt',
      otherList: 'Größte andere Dateien',
      units:
        'Größen zählen 1 GB als 1024³ Bytes; manche Dateibrowser zählen 1000³, dort kann derselbe Ordner also größer erscheinen.',
    },
    badge: {
      toConvert: '{count} · {size}',
      notChecked: 'Nicht geprüft',
      allGood: 'Alles in Ordnung',
      toDelete: '{count} zu löschen',
      leftovers: '{size} übrig',
      off: 'Aus',
      unreachable: 'Nicht erreichbar',
      toFix: '{count} zu beheben',
      toMerge: '{count} zusammenzuführen',
      toReview: '{count} zu prüfen',
      songsFound: '{count} Songs',
    },
    mergePlan: 'Ergebnis: {songs} Songs. Sie teilen {overlap} % ihrer Songs.',
    mergeUnsafe:
      'Nur {overlap} % der Songs stimmen überein; das könnten verschiedene Playlists sein. Nicht zusammengeführt.',
    merge: 'Zusammenführen',
    mergeTitle: 'Diese Playlists zusammenführen?',
    mergeBody:
      '{keeper} enthält dann alle {songs} Songs und das Cover; die anderen Dateien werden nach einer Sicherung entfernt.',
    merged: '{path} enthält jetzt {songs} Songs.',
    checkOthersGone: 'Die anderen M3U-Dateien sind weg',
    checkCover: 'Das Cover liegt daneben',
    checkNavidromeOne:
      'Navidrome zeigt diese Playlist einmal (gefunden: {count})',
    backupAt: 'Sicherung: {path}',
    manualTitle: 'Playlists selbst wählen',
    manualHint:
      'Wähle zwei oder mehr M3U-Dateien, die eine Playlist sein sollten. Sie werden nur zusammengeführt, wenn die meisten Songs übereinstimmen.',
    manualFilter: 'Playlists filtern',
    manualCompare: 'Vergleichen',
    navidromeHint:
      'Was Navidrome und jede damit verbundene App wirklich zeigt.',
    navidromeOff: 'Navidrome ist nicht eingerichtet.',
    navidromeDown: 'Navidrome hat nicht geantwortet.',
    navidromeNoAdmin:
      'Trage unter Einstellungen → Navidrome einen Admin-Login ein, damit der Doktor importierte Playlists und ihre Dateien sieht.',
    navidromeSummary: 'Playlists',
    navidromeCounts:
      'Doppelt: {duplicates} · M3U fehlt: {orphans} · Fehlende Songs: {incomplete}',
    navidromeFix: 'Reparieren',
    navidromeFixTitle: 'Navidrome-Playlists reparieren?',
    navidromeFixBody:
      'Die als „wird entfernt“ markierten Playlists werden gelöscht ({count}), dann scannt Navidrome neu.',
    navidromeFixImport:
      'Downtify legt außerdem keine eigene Kopie der Playlists mehr an, die Navidrome importiert.',
    navidromeSuggestImport:
      'Navidrome importiert Downtifys M3U-Dateien (mit Cover), und Downtify legt dieselben Playlists auch über die API an, daher erscheint jede doppelt.',
    reason: {
      m3u_and_api: 'Importierte M3U und Downtifys Kopie',
      imports: 'Zweimal importiert',
      api: 'Zweimal angelegt',
      name: 'Gleicher Name',
      orphan: 'Ihre M3U fehlt',
    },
    kind: {
      import: 'Aus M3U importiert',
      downtify: 'Von Downtify angelegt',
      other: 'Andere',
    },
    willRemove: 'wird entfernt',
    wouldLoseSongs: 'bleibt: hat Songs, die dem Import fehlen',
    incomplete: 'Navidrome zeigt {songs} der {m3u} Songs aus der M3U.',
    incompleteOutside: 'Songs außerhalb von Navidromes Musikordner: {count}.',
    navidromeSongDupes: 'Doppelte Songs in Navidrome',
    songDupesCounts:
      'Mehrfach gelistete Songs: {groups} · zusätzliche Kopien: {extra} · in einem slskd-Ordner: {slskd}',
    ndRemoved: 'Entfernte Playlists: {count}',
    ndRemaining: 'Übrig: doppelt {duplicates}, M3U fehlt {orphans}',
    duplicatesTitle: 'Doppelte Songs',
    duplicatesHint:
      'Bibliotheksdateien mit demselben Song. Hör dir jede Kopie an und behalte die beste: Ihre Playlists, Likes und Überwachungen übernehmen die der anderen, sodass nichts fehlt oder erneut heruntergeladen wird. Kopien, die wirklich verschiedene Versionen sind, lassen sich alle behalten.',
    duplicatesExact: 'Gleiche Datei',
    duplicatesLikely: 'Wahrscheinlich derselbe Song',
    duplicatesCounts: 'Songs: {groups} · zusätzliche Dateien: {files} · {size}',
    dupeKeep: 'Diese Kopie behalten',
    dupeIn: 'In {playlists}',
    dupeInNone: 'In keiner Playlist',
    dupeTags: 'Tags: {title} · {album}',
    dupeMerge: 'Ausgewählte Kopie behalten',
    dupeKeepAll: 'Alle behalten, sie sind verschieden',
    dupeMergeTitle: 'Nur diese Kopie behalten?',
    dupeMergeBody:
      '{keep} bleibt. Die anderen Kopien ({count}) werden {where} entfernt. Jede Playlist, jedes Like und jede Überwachung, die sie genutzt hat, nutzt jetzt die behaltene – nichts wird erneut heruntergeladen.',
    dupeToTrash: 'in den Musik-Papierkorb (30 Tage)',
    dupeForGood: 'endgültig',
    dupeMergeConfirm: 'Behalten und die anderen entfernen',
    dupeMerged: '{keep} behalten · entfernte Kopien: {count}',
    dupeMergedPlaylists: 'Aktualisierte Playlists: {playlists}',
    dupeCheckClean: 'Nichts verweist mehr auf die entfernten Kopien',
    dupeLeftovers:
      'Etwas verweist noch auf eine entfernte Kopie ({where}). Den Gesundheitscheck erneut starten.',
    dupeFailed: 'Nicht entfernt: {files}',
    dupeKeptApart: 'Als verschiedene Songs behalten: {count}',
    dupeListAgain: 'Wieder anzeigen',
    dupeKeptAllDone:
      'Alle behalten. Sie erscheinen erst wieder, wenn eine weitere Kopie auftaucht.',
    dupeSelectAll: 'Alle auswählen ({count})',
    dupeSelectHint:
      'Ausgewählte Gruppen auf einmal zusammenführen. Jede behält ihre ausgewählte Kopie.',
    dupeSelectGroup: '{title} auswählen',
    dupeSelected: {
      one: '{count} Gruppe ausgewählt · zu entfernende Kopien: {copies}',
      other: '{count} Gruppen ausgewählt · zu entfernende Kopien: {copies}',
    },
    dupeSelectNone: 'Auswahl aufheben',
    dupeMergeMany: {
      one: '{count} Gruppe zusammenführen',
      other: '{count} Gruppen zusammenführen',
    },
    dupeMergeManyTitle: {
      one: '{count} Gruppe zusammenführen?',
      other: '{count} Gruppen zusammenführen?',
    },
    dupeMergeManyBody:
      'Jede Gruppe behält ihre ausgewählte Kopie: die von dir gewählte oder die vorgeschlagene. Die anderen Kopien ({copies}) werden {where} entfernt. Jede Playlist, jedes Like und jede Überwachung, die sie genutzt hat, nutzt jetzt die behaltene – nichts wird erneut heruntergeladen.',
    dupeMergedMany:
      'Zusammengeführte Gruppen: {count} · entfernte Kopien: {copies}',
    dupeStopped: {
      one: 'Angehalten. {count} Gruppe blieb unverändert.',
      other: 'Angehalten. {count} Gruppen blieben unverändert.',
    },
    dupeNotMerged: 'Nicht zusammengeführt: {count}',
    relinkedTitle: 'Mit neuer Spotify-ID erneut geladen',
    relinkedHint:
      'Spotify ersetzt manchmal einen Titel einer Playlist durch denselben Song mit neuer ID. Eine überwachte Playlist lädt ihn dann erneut.',
    relinkedLabel: 'Gleicher Song, mehrere IDs',
    relinkedCounts: 'Songs: {songs} · zusätzliche Dateien: {extra}',
    error: {
      formats_none: 'Wähle mindestens ein Format.',
      convert_no_ffmpeg:
        'ffmpeg ist auf dem Server nicht installiert, daher kann nichts umgewandelt werden.',
      ai_not_running: 'Der KI-Helfer ist aus. Starte ihn zuerst.',
      albums_unreachable:
        'Weder Deezer noch YouTube Music waren erreichbar: mehrere Alben hintereinander konnten nicht nachgeschlagen werden. Prüfe die Verbindung des Servers und versuche es erneut.',
      doctor_busy: 'Der Doktor arbeitet bereits.',
      broken_no_ffmpeg:
        'ffmpeg ist auf dem Server nicht installiert, daher können Songs nicht dekodiert werden. Prüfe ohne die gründliche Option.',
      rescan_first:
        'Eine Reparatur an anderer Stelle hat diesen Bereich verändert. Prüfe ihn zuerst erneut.',
      m3u_twice:
        'Eine Playlist steckt in zwei der Gruppen. Führe den Gesundheitscheck erneut aus.',
      doctor_failed: 'Der Doktor brach mit einem Fehler ab. Siehe Server-Log.',
      queue_busy:
        'Laufende Downloads wurden nicht rechtzeitig fertig. Später erneut versuchen.',
      scan_first: 'Zuerst die Reste erneut prüfen.',
      m3u_not_found: 'Diese M3U ist weg. Den Gesundheitscheck erneut starten.',
      m3u_manual:
        'In der Bibliothek erstellte Playlists werden nicht zusammengeführt.',
      need_two: 'Mindestens zwei Playlists wählen.',
      playlists_differ:
        'Zu wenige Songs stimmen überein; das sind wohl verschiedene Playlists.',
      not_flagged: 'Zuerst den Gesundheitscheck erneut starten.',
      dedupe_rescan:
        'Die Liste ist veraltet. Den Gesundheitscheck erneut starten.',
      dedupe_missing:
        'Eine der Dateien ist weg. Den Gesundheitscheck erneut starten.',
      dedupe_invalid: 'Eine Kopie zum Behalten auswählen.',
      dedupe_trash:
        'Der Musik-Papierkorb kann eine der Kopien nicht aufnehmen (ihr Ordner ist nicht abgedeckt oder sie wird abgespielt). Es wurde nichts geändert.',
      dedupe_replacement_pending:
        '„Audio ersetzen“ arbeitet noch an einer dieser Dateien.',
      dedupe_twice:
        'Ein Song steckt in zwei der Gruppen. Führe den Gesundheitscheck erneut aus.',
      dedupe_remove:
        'Die anderen Kopien ließen sich nicht entfernen, daher bleiben alle. Ihre Playlists, Likes und Überwachungen nutzen schon die behaltene.',
      doctor_not_ready: 'Downtify startet noch. Gleich noch einmal versuchen.',
      navidrome_off: 'Navidrome ist nicht eingerichtet.',
    },
  },
  quota: {
    title: 'Speicher',
    used: '{used} von {limit} belegt',
    usedUnlimited: '{used} heruntergeladen',
    left: '{left} frei',
    unlimited: 'Kein Limit',
    full: 'Dein Speicher ist voll: Neue Downloads werden abgelehnt, bis du einige deiner Downloads löschst oder ein Admin dir mehr gibt.',
    fullBadge: 'Speicher voll',
    groupTitle: 'Speicherkontingente',
    groupHint:
      'Wie viel jeder Benutzer herunterladen darf. Admins sind nie begrenzt. Ein Song, den zwei Benutzer heruntergeladen haben, zählt für beide.',
    defaultLabel: 'Standardkontingent',
    defaultHint:
      'Für jeden Benutzer ohne eigenes Kontingent. Leer lassen für kein Limit.',
    quotaLabel: 'Speicherkontingent',
    modeDefault: 'Standard',
    modeUnlimited: 'Unbegrenzt',
    modeCustom: 'Eigenes',
    modeDefaultHint: 'Folgt dem Standardkontingent ({limit}).',
    modeDefaultNone: 'Folgt dem Standard: kein Limit.',
    modeUnlimitedHint: 'Kein Limit für diesen Benutzer.',
    modeCustomHint: 'Ein eigenes Kontingent, in GB.',
    adminHint: 'Admins sind nie begrenzt.',
    usageOf: 'Kontingent {used} von {limit}',
    resetUsage: 'Verbrauch zurücksetzen',
    resetTitle: 'Verbrauch von {name} zurücksetzen?',
    resetBody:
      'Vergisst, welche Songs der Benutzer heruntergeladen hat, sodass der Verbrauch bei null beginnt. Keine Datei wird gelöscht, aber er kann diese Songs nicht mehr als derjenige löschen, der sie heruntergeladen hat.',
    resetDone: 'Verbrauch zurückgesetzt',
    invalid: 'Gib eine Größe in GB über 0 ein',
  },
  lowBitrate: {
    title: 'Bericht zu niedriger Bitrate',
    subtitle:
      'Dateien unter einer Bitrate und bessere Kopien aus Soulseek, um sie zu ersetzen.',
    backToUpgrade: 'Bibliothek verbessern',
    adminOnly: 'Nur Admins können das sehen',
    howItWorks:
      'Nichts ändert sich, bis du eine Kopie freigibst. Suchen schaut in Soulseek (slskd) nach und schreibt nichts. Ersetzen lädt die gewählte Kopie herunter, gibt ihr Tags, Cover und Songtext der alten Datei, überträgt jede Playlist, jedes Like und jede Bewertung darauf und legt die alte Datei in den Musik-Papierkorb, wo du sie wiederherstellen kannst.',
    slskdOff:
      'Soulseek (slskd) ist nicht eingerichtet, daher lassen sich keine besseren Kopien finden. Schalte es unter Einstellungen → Quellen ein.',
    trashOff:
      'Der Musik-Papierkorb ist auf diesem Server aus. Ersetzen braucht ihn, damit jede Ersetzung rückgängig gemacht werden kann.',
    threshold: 'Dateien auflisten',
    under: 'Unter {kbps} kbps',
    includeLossless: 'Auch verlustfrei anbieten (FLAC)',
    includeLosslessHint:
      'Aus: nur verlustbehaftete Kopien (zuerst MP3 320, ab 256 kbps). Gilt für die nächste Suche.',
    selectShown: 'Alle angezeigten auswählen',
    findSelected: {
      one: 'Bessere Kopien suchen ({count})',
      other: 'Bessere Kopien suchen ({count})',
    },
    replaceSelected: {
      one: '{count} Datei ersetzen',
      other: '{count} Dateien ersetzen',
    },
    summary: {
      one: '{count} Datei unter {kbps} kbps · {size}',
      other: '{count} Dateien unter {kbps} kbps · {size}',
    },
    empty: 'Keine Dateien unter {kbps} kbps',
    emptyHint:
      'Jede verlustbehaftete Datei der Bibliothek liegt bei dieser Bitrate oder darüber.',
    select: '„{title}“ auswählen',
    kbps: '{kbps} kbps',
    sources: {
      youtube: 'Von YouTube',
      'youtube-music': 'Von YouTube Music',
      soundcloud: 'Von SoundCloud',
      slskd: 'Von Soulseek',
      deemix: 'Von Deemix',
      folder: 'Aus einem Musikordner',
    },
    states: {
      queued: 'Wartet',
      downloading: 'Lädt herunter',
      replacing: 'Wird ersetzt',
      done: 'Ersetzt',
      error: 'Fehlgeschlagen',
    },
    searching: 'Suche läuft…',
    searchAgain: 'Erneut suchen',
    find: 'Suchen',
    replace: 'Ersetzen',
    noneFound: 'Gerade keine bessere Kopie auf Soulseek.',
    candidatesFor: 'Kopien von „{title}“',
    quality: '{kbps} kbps {format}',
    qualityVbr: 'VBR ~{kbps} kbps {format}',
    noBitrate: '{format}, Bitrate nicht angegeben',
    best: 'Beste',
    peer: 'von {name}',
    queued: {
      one: '{count} in der Warteschlange',
      other: '{count} in der Warteschlange',
    },
    showMore: {
      one: '{count} weitere zeigen',
      other: '{count} weitere zeigen',
    },
    finishedTitle: 'Fertig',
    finishedHint:
      'Die alten Dateien liegen im Musik-Papierkorb. Stelle dort eine wieder her, um ihre Ersetzung rückgängig zu machen.',
    replacedWith: '{before} → {after} kbps · jetzt {file}',
    openTrash: 'Papierkorb öffnen',
    clearFinished: 'Liste leeren',
    confirmTitle: {
      one: '{count} Datei ersetzen?',
      other: '{count} Dateien ersetzen?',
    },
    confirmBody:
      'Jede Datei wird durch die gewählte Kopie ersetzt. Die alte Datei kommt in den Musik-Papierkorb, du kannst sie also wiederherstellen.',
    refused: {
      one: '{count} Datei wurde nicht gestartet: {reason}',
      other: '{count} Dateien wurden nicht gestartet: {reason}',
    },
    panelTitle: 'Bericht zu niedriger Bitrate',
    panelHint:
      'Dateien unter 256 kbps auflisten und durch bessere Kopien aus Soulseek ersetzen, jeweils nach deiner Freigabe.',
    open: 'Bericht öffnen',
    errors: {
      slskd_off: 'Soulseek (slskd) ist aus oder nicht eingerichtet.',
      slskd_unreachable: 'Soulseek (slskd) hat nicht geantwortet.',
      no_tags: 'Die Datei hat keinen Titel oder Künstler zum Suchen.',
      search_failed: 'Die Suche ist fehlgeschlagen.',
      search_again: 'Erneut suchen: Dieses Ergebnis ist nicht mehr bekannt.',
      missing: 'Die Datei ist nicht mehr in der Bibliothek.',
      already_running: 'Diese Datei wird bereits ersetzt.',
      trash_off: 'Der Musik-Papierkorb ist aus.',
      trash_refused:
        'Der Musik-Papierkorb kann diese Datei nicht aufnehmen (sie braucht Titel, Künstler und Album oder eine ID).',
      enqueue_failed: 'Der Peer hat den Download abgelehnt.',
      transfer_failed: 'Der Download kam nicht vollständig an.',
      tag_mismatch: 'Die heruntergeladene Datei ist ein anderer Song.',
      unreadable: 'Die heruntergeladene Datei ist kein lesbares Audio.',
      length_mismatch: 'Die heruntergeladene Datei hat eine andere Länge.',
      not_better: 'Die heruntergeladene Datei ist nicht besser als deine.',
      target_exists: 'Eine Datei mit dem neuen Namen existiert bereits.',
      write_failed: 'Die neue Kopie konnte nicht geschrieben werden.',
      cancelled: 'Aus der Warteschlange genommen.',
      dedupe_replacement_pending:
        'Eine andere Ersetzung dieser Datei ist noch nicht fertig.',
      dedupe_missing: 'Eine Datei der Ersetzung fehlt.',
      dedupe_invalid: 'Die Ersetzung ist ungültig.',
      failed: 'Etwas ist schiefgelaufen.',
    },
  },
  youtubeUpgrade: {
    title: 'YouTube-Downloads verbessern',
    subtitle:
      'Ersetze Songs von YouTube durch Kopien in echter Qualität von Soulseek.',
    backToUpgrade: 'Bibliothek verbessern',
    adminOnly: 'Nur Admins können das sehen',
    trueQualityTitle: 'Was YouTube wirklich liefert',
    trueQuality:
      'YouTube und YouTube Music liefern Audio mit etwa 128–160 kbps. Downtify speichert es in deinem gewählten Format, etwa MP3 320, aber die Angabe kann nicht zurückbringen, was die Quelle nicht hatte. Echte Kopien mit 320 kbps kommen von Soulseek.',
    howItWorks:
      'Downtify findet die Songs, die von YouTube kamen, und prüft den Klang älterer Songs ohne bekannte Quelle. Für jeden sucht es auf Soulseek (slskd). Besteht eine Kopie jede Prüfung, ersetzt es den Song von selbst, und die alte Datei kommt in den Musik-Papierkorb, wo du sie wiederherstellen kannst. Gibt es auf Soulseek keine sichere Kopie, bleibt der Song die YouTube-Kopie. Es arbeitet einen Song nach dem anderen ab, wartet, bis deine eigenen Downloads fertig sind, und macht zwischen den Songs Pausen, damit slskd nicht überlastet wird.',
    slskdOff:
      'Soulseek (slskd) ist nicht eingerichtet, daher lässt sich nichts verbessern. Schalte es unter Einstellungen → Audioquellen ein.',
    trashOff:
      'Der Musik-Papierkorb ist auf diesem Server aus. Das Verbessern braucht ihn, damit jede Ersetzung rückgängig gemacht werden kann.',
    analysisOff:
      'Dieser Server kann den Klang von Dateien nicht prüfen (ffmpeg fehlt), daher werden nur Songs verbessert, von denen Downtify weiß, dass sie von YouTube kamen.',
    start: 'Starten',
    stop: 'Stoppen',
    stopping:
      'Wird angehalten. Ein Song, der noch lädt, wartet auf den nächsten Lauf.',
    nightly: 'Jede Nacht weitermachen',
    nightlyHint:
      'Jede Nacht um 3:00 werden bis zu 200 der übrigen Songs bearbeitet.',
    running: 'Läuft…',
    idle: 'Läuft nicht',
    current: 'Gerade: {file}',
    waitingForDownloads: 'Wartet, bis deine Downloads fertig sind',
    queuePaused: 'Wartet: Deine Download-Warteschlange ist pausiert',
    openQueue: 'Warteschlange öffnen',
    analysing: 'Prüfe Songs ohne bekannte Quelle: {done} von {total}',
    confirmTitle: 'Verbessern starten?',
    confirmBody:
      'Songs werden ohne Nachfrage ersetzt, wenn eine Kopie jede Prüfung besteht. Jede alte Datei kommt in den Musik-Papierkorb, du kannst sie also wiederherstellen.',
    counts: {
      found: 'Gefunden',
      waiting: 'Wartend',
      upgraded: 'Verbessert',
      failed: 'Als YouTube-Kopie belassen',
      fine: 'Schon gut',
      missing: 'Nicht mehr in der Bibliothek',
    },
    empty: 'Noch nichts gefunden',
    emptyHint:
      'Drücke Starten: Downtify durchsucht zuerst die Bibliothek und beginnt dann mit dem Verbessern.',
    stopped: {
      unreachable:
        'Angehalten: Downtify hat slskd nicht erreicht. Prüfe, ob es läuft, und drücke dann Starten.',
      offline:
        'Angehalten: slskd ist nicht mit dem Soulseek-Netzwerk verbunden. Es verbindet sich von selbst neu; drücke später erneut Starten.',
      not_configured:
        'Angehalten: slskd ist nicht eingerichtet. Trage es unter Einstellungen → Audioquellen ein und drücke dann Starten.',
    },
    failedTitle: 'Als YouTube-Kopie belassen',
    failedHint:
      'Auf Soulseek gab es für diese Songs keine Kopie, die gut oder sicher genug war, daher bleiben sie YouTube-Kopien. Sie werden nicht von selbst erneut versucht: Drücke Erneut versuchen, wenn du noch einmal suchen willst. Nach Grund gruppiert, mit dem, was helfen kann.',
    tryAgain: 'Erneut versuchen',
    tryAgainAll: 'Alle erneut versuchen',
    noRetry:
      'Alle erneut versuchen überspringt diesen Grund: Ein weiterer Versuch allein hilft nicht.',
    retried: {
      one: '{count} Song wird beim nächsten Lauf erneut versucht.',
      other: '{count} Songs werden beim nächsten Lauf erneut versucht.',
    },
    songs: {
      one: '{count} Song',
      other: '{count} Songs',
    },
    showSongs: 'Songs zeigen',
    hideSongs: 'Songs ausblenden',
    upgradedTitle: 'Zuletzt verbessert',
    upgradedHint:
      'Die alten Dateien liegen im Musik-Papierkorb. Stelle eine dort wieder her, um ihre Verbesserung rückgängig zu machen.',
    nowFile: 'jetzt {file}',
    openTrash: 'Papierkorb öffnen',
    panelTitle: 'YouTube-Downloads verbessern',
    panelHint:
      'Songs von YouTube haben in Wahrheit etwa 128–160 kbps, auch wenn sie als MP3 320 gespeichert sind. Ersetze sie automatisch durch echte Kopien von Soulseek.',
    open: 'Öffnen',
    queueTitle: 'YouTube-Downloads werden verbessert',
    queueLeft: 'Noch {left} von {total}',
    queueNightly: 'YouTube-Downloads werden jede Nacht um 3:00 verbessert',
    reasons: {
      no_results: 'Niemand hat ihn geteilt',
      no_match: 'Keine Kopie passte zum Song',
      weak_match: 'Nur schwache Treffer',
      low_confidence: 'Übereinstimmung nicht nah genug',
      quality_filtered: 'Keine Kopie gut genug',
      not_better: 'Keine Kopie besser als deine',
      search_failed: 'Die Suche hat nicht funktioniert',
      no_tags: 'Kein Titel oder Interpret',
      transfer_failed: 'Der Download wurde nicht fertig',
      tag_mismatch: 'Falscher Song in der Kopie',
      length_mismatch: 'Andere Länge',
      unreadable: 'Kein lesbares Audio',
      copy_is_transcode: 'Auch die Kopie war von geringer Qualität',
      trash_off: 'Musik-Papierkorb aus',
      trash_refused: 'Der Musik-Papierkorb hat ihn abgelehnt',
      merge_refused: 'Playlists und Likes ließen sich nicht verschieben',
      target_exists: 'Der neue Name war vergeben',
      write_failed: 'Die Kopie ließ sich nicht schreiben',
      dedupe_missing: 'Eine Datei fehlte',
      dedupe_invalid: 'Die Ersetzung war ungültig',
      dedupe_replacement_pending: 'Eine andere Ersetzung lief',
      failed: 'Etwas ist schiefgelaufen',
    },
    hints: {
      no_results:
        'Niemand auf Soulseek hat diesen Song bei der Suche geteilt. Seltene Songs gibt es dort oft nicht, und ein späterer Versuch kann sie finden. Ein längeres Gesamtzeitlimit (Einstellungen → Audioquellen → Qualität und Abgleich feinabstimmen) gibt Suchen mehr Zeit.',
      no_match:
        'Es kamen Kopien zurück, aber keine passte nah genug zu Titel, Interpret und Länge. Prüfe die Tags des Songs in der Bibliothek; keine Einstellung ändert das. Kopien, die eine andere Version sind (Mix, Edit, Live, Remix…), werden absichtlich übersprungen, damit nie eine falsche Version deinen Song ersetzt.',
      weak_match:
        'Es wurden nur ungenau benannte Kopien gefunden (zum Beispiel ohne Künstler im Dateinamen), daher blieb der Song, wie er ist, statt eine falsche Version zu riskieren. Ein späterer Versuch findet vielleicht eine besser benannte Kopie.',
      low_confidence:
        'Eine ähnliche Kopie tauchte auf, passte aber nicht gut genug, um sicher zu sein (es könnte ein Remix oder eine Live-Version sein). Keine Einstellung ändert das; ein späterer Versuch findet vielleicht eine besser benannte Kopie.',
      quality_filtered:
        'Passende Kopien wurden gefunden, aber keine war eine verlustbehaftete Datei mit 256 kbps oder mehr außerhalb der Zu meidenden Formate (Einstellungen → Downloads und Dateien). Verlustfreie Kopien (FLAC) werden hier nicht verwendet.',
      not_better:
        'Keine gefundene Kopie war besser als die echte Qualität deines Songs. Andere Einstellungen helfen nicht.',
      search_failed:
        'slskd hat die Suche nicht ausgeführt oder die Zeit lief ab, oft während slskd sich noch mit Soulseek verbindet. Versuche es erneut; ein längeres Gesamtzeitlimit (Einstellungen → Audioquellen → Qualität und Abgleich feinabstimmen) kann helfen.',
      no_tags:
        'Der Song hat keinen Titel oder Interpreten, nach dem gesucht werden kann. Ergänze sie in der Datei und drücke dann Erneut versuchen bei dieser Gruppe. Andere Einstellungen helfen nicht.',
      transfer_failed:
        'Die andere Person hat den Download abgelehnt, oder er kam nicht vollständig an (Leute gehen offline, Warteschlangen sind lang). Versuche es später erneut; ein längeres Gesamtzeitlimit oder Zeitlimit in Warteschlange (Einstellungen → Audioquellen → Qualität und Abgleich feinabstimmen) kann helfen.',
      tag_mismatch:
        'Die Tags der heruntergeladenen Kopie nannten einen anderen Song, deshalb wurde sie nicht verwendet. Ein neuer Versuch wählt vielleicht eine andere Kopie.',
      length_mismatch:
        'Die heruntergeladene Kopie war anders lang als dein Song (oft eine andere Version), deshalb wurde sie nicht verwendet. Ein neuer Versuch wählt vielleicht eine andere Kopie.',
      unreadable:
        'Die heruntergeladene Kopie war kein lesbares Audio. Ein neuer Versuch wählt vielleicht eine andere Kopie.',
      copy_is_transcode:
        'Die Kopie gab 320 kbps an, aber ihr Klang zeigte, dass auch sie aus Audio geringer Qualität gemacht war, deshalb wurde sie nicht verwendet. Ein neuer Versuch findet vielleicht eine echte.',
      trash_off:
        'Der Musik-Papierkorb war aus. Schalte ihn auf dem Server ein und drücke dann Erneut versuchen.',
      trash_refused:
        'Der Musik-Papierkorb kann diesen Song nicht aufnehmen: Er braucht Titel, Interpret und Album oder eine ID. Korrigiere die Tags und drücke dann Erneut versuchen.',
      merge_refused:
        'Playlists, Likes und Bewertungen ließen sich nicht auf die neue Kopie verschieben, deshalb blieb deine Datei. Drücke Erneut versuchen; passiert es wieder, führe den Doktor aus.',
      target_exists:
        'Eine Datei mit dem Namen der neuen Kopie war schon da, deshalb blieb deine Datei. Verschiebe diese Datei und drücke dann Erneut versuchen.',
      write_failed:
        'Die neue Kopie ließ sich nicht schreiben (vielleicht ist die Festplatte voll oder der Ordner schreibgeschützt). Prüfe den Musikordner und drücke dann Erneut versuchen.',
      dedupe_missing:
        'Eine der Dateien war beim Ersetzen nicht mehr da. Drücke Erneut versuchen.',
      dedupe_invalid: 'Die Ersetzung war ungültig. Drücke Erneut versuchen.',
      dedupe_replacement_pending:
        'Eine andere Ersetzung dieses Songs war nicht fertig. Drücke Erneut versuchen, sobald sie es ist.',
      failed:
        'Etwas Unerwartetes ist schiefgelaufen. Drücke Erneut versuchen; das Server-Log enthält die Einzelheiten.',
    },
    errors: {
      slskd_off:
        'Soulseek (slskd) ist aus oder nicht eingerichtet. Schalte es unter Einstellungen → Audioquellen ein.',
      trash_off: 'Der Musik-Papierkorb ist auf diesem Server aus.',
      library_only:
        'Der Modus „Nur Bibliothek“ ist an, daher lässt sich nichts herunterladen.',
      not_ready: 'Downtify startet noch. Versuche es gleich noch einmal.',
      failed: 'Etwas ist schiefgelaufen.',
    },
  },
}
