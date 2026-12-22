---
icon: lucide/sliders-horizontal
---

# Configurações de download

Abra **Configurações** na barra lateral (no celular: **Mais → Configurações**). A página é dividida em seções — Geral, Fontes de áudio, Downloads e arquivos, Tags e letras, Navidrome, Biblioteca e Sobre. As alterações ficam pendentes até você pressionar **Salvar alterações** na barra que aparece na parte de baixo; sair da página com alterações não salvas pergunta antes. As configurações são gravadas em disco e sobrevivem a reinícios do contêiner.

Para encontrar uma configuração, digite algumas palavras do nome dela — ou do que ela faz — em **Buscar nas configurações**, no topo da página, por exemplo *capa*, *Discord* ou *diagnóstico*. Os resultados mostram configurações, botões como **Exportar diagnóstico** e seções inteiras, cada um com a seção onde fica. Escolha um (ou pressione **Enter** para o primeiro) e a página abre essa seção, rola até ele e o destaca por um instante. Só são pesquisadas as seções que você pode abrir.

## Formato

| Formato | Extensão | Observações |
|--------|-----------|-------|
| MP3 | `.mp3` | Padrão. Compatibilidade universal. |
| FLAC | `.flac` | Sem perdas. A configuração de bitrate é ignorada. |
| M4A | `.m4a` | AAC em um contêiner MPEG-4. Bom para dispositivos Apple. |
| OGG | `.ogg` | Ogg Vorbis. Formato aberto, boa relação qualidade/tamanho. |
| OPUS | `.opus` | Melhor compressão em bitrates baixos. |
| Original | varies | Mantém o melhor fluxo de áudio disponível sem recodificá-lo. A extensão acompanha a fonte (por exemplo, `.opus` ou `.m4a`). |

## Bitrate

Disponível para formatos com perdas (MP3, M4A, OGG, OPUS). O FLAC ignora esta configuração.

| Opção | Kbps |
|--------|------|
| Baixo | 128 |
| Médio | 192 |
| Alto | 256 |
| Máximo | **320** (padrão) |

O áudio baixado é codificado no bitrate que você escolher, em todos os formatos com perdas. Se o áudio que o YouTube entrega já tem o codec de destino em um bitrate próximo disso (por exemplo, o fluxo AAC de ~128 kbps para **M4A @ 128**), ele é mantido como está em vez de recodificado, já que recodificar só perderia qualidade.

::: info Um bitrate maior não acrescenta qualidade
O áudio do YouTube chega a no máximo **128–160 kbps** (AAC ou Opus), e o Downtify sempre baixa o melhor fluxo disponível. Codificá-lo a 256 ou 320 kbps gera arquivos maiores que preservam essa fonte fielmente, mas não recuperam detalhes que a fonte nunca teve. Escolha um bitrate menor se o tamanho dos arquivos importa mais para você.
:::

## Qualidade do YouTube e manter o original

O que o YouTube realmente entrega e o que significa manter o original:

- **O que o YouTube baixa.** Com uma conta gratuita (com cookies ou sem), Opus a cerca de 130–160 kbps ou AAC a 128 kbps. O YouTube nunca serve MP3. O Premium acrescenta AAC 256.
- **Depois que o Downtify converte para “MP3 320”.** O arquivo diz 320, mas continua soando como o Opus de onde veio (algo como Mid ou Low nas faixas do slskd) ou um pouco pior, porque converter um formato com perdas em outro perde um pouco mais. O arquivo fica cerca de 2,5 vezes maior que o original (uma música de 4 minutos: cerca de 3,9 MB em Opus contra cerca de 9,6 MB em MP3 320).
- **Então.** Escolher uma taxa de bits de MP3 maior para downloads do YouTube deixa os arquivos maiores, não melhores.
- **Manter o original (Opus) em vez disso.** Confira se todos os apps, players e caixas de som que você usa tocam Opus. As caixas Sonos não tocam arquivos Opus de jeito nenhum. O Navidrome e os apps de player podem converter na hora ao transmitir, mas é outra conversão com perdas e pode causar falhas na reprodução.

**Manter o áudio original do YouTube** (Configurações → Downloads e arquivos → Áudio, desligado por padrão) liga isso: as músicas do YouTube mantêm o próprio Opus (ou M4A quando o Opus está em [Formatos a evitar](#formats-to-avoid)) sem conversão. O **Formato** acima passa a valer só para as outras fontes, e a **Taxa de bits** não vale para músicas do YouTube.

Ligar «manter o original» (ou mudar o **Formato**) e depois baixar de novo com **Baixar de novo se o arquivo existir** ligado e **Substituir só por áudio igual ou melhor** desligado pode deixar `Song.mp3` ao lado de `Song.opus`. Veja [Um formato diferente deixa o arquivo antigo para trás](#overwrite-existing-files).

## Formatos a evitar

Os downloads nunca trazem para a sua biblioteca um arquivo nesses formatos, seja qual for a fonte. O slskd deixa esses arquivos de fora ao escolher um, não importa o que diga sua [escada de qualidade](slskd-navidrome.md#the-quality-ladder), e uma fonte que entregue um mesmo assim (Deemix, ou um arquivo que o slskd já tinha) conta como não tendo encontrado nada, e a próxima fonte é tentada. Os downloads do YouTube e do SoundCloud são convertidos para o **Formato** acima, então nunca geram um. O próprio formato de download não pode ser evitado. Arquivos que já estão na biblioteca são convertidos em **Formatos a converter** do Doctor. A exceção é **Manter o áudio original do YouTube**: ligada, as músicas do YouTube não são convertidas, mas ela nunca mantém um formato a evitar.

## Verificar o áudio baixado

**Configurações → Downloads e arquivos → Verificar o áudio baixado** (ativado por padrão) decodifica uma vez cada música baixada do YouTube ou do SoundCloud, logo depois do download e antes de convertê-la para o **Formato** acima, então a verificação funciona com qualquer formato. Ela compara a duração que realmente decodifica com a que o cabeçalho do arquivo informa e com a que o YouTube (ou o SoundCloud) dá para o vídeo. De vez em quando o YouTube entrega um fluxo danificado — principalmente seu formato Opus Premium (774, que o yt-dlp escolhe quando seus cookies são de uma conta YouTube Premium): o cabeçalho diz 59 minutos enquanto só dois minutos e meio decodificam, ou a decodificação esbarra em milhares de erros. Convertido assim, esse fluxo viraria um arquivo de aparência limpa, mas cortado ou com falhas. Em vez disso, ele é apagado e o próximo melhor formato do mesmo vídeo é baixado, até mais três; enquanto isso, a fila mostra *Checking audio*. Se todos os formatos chegarem danificados, o download falha com uma mensagem dizendo isso, e nada é mantido.

Um download conta como danificado quando decodifica mais de 3 segundos ou 10 % (o que for maior) mais curto do que dizem o cabeçalho ou a duração do vídeo, ou quando a decodificação relata 50 erros ou mais; um download limpo não relata nenhum. A verificação leva um instante por música. Se o ffmpeg não conseguir fazê-la, o arquivo é mantido e o motivo vai para o log. **Substituir áudio** passa pela mesma verificação; arquivos do slskd e do Deemix não são decodificados. Desative a configuração para manter cada download como ele chega.

## Modelo de nome de arquivo

O modelo de nome de arquivo padrão é:

```
{artists} - {title}
```

O que produz nomes como `The Night Owls - Do I Still Recall.mp3`.

Tokens disponíveis:

| Token | Descrição |
|-------|-------------|
| `{title}` | Título da faixa |
| `{artists}` | Todos os artistas creditados, separados por vírgula (por exemplo, `Christina Aguilera, Lil' Kim, Mýa, P!nk`) |
| `{artist}` | Só o primeiro artista creditado (por exemplo, `Christina Aguilera`). Um nome com vírgula, como `Earth, Wind & Fire`, fica inteiro. |
| `{album}` | Nome do álbum |
| `{tracknumber}` | Posição da faixa no álbum, com zeros à esquerda até 2 dígitos (por exemplo, `01`, `12`). Vazio quando a fonte não tem número de faixa (por exemplo, um resultado de texto livre/busca do YouTube). |
| `{year}` | Ano de lançamento (por exemplo, `2025`). Vazio quando a fonte não tem data de lançamento (por exemplo, um resultado de texto livre/busca do YouTube). |

O modelo também pode incluir `/` para criar subpastas. Por exemplo, para organizar uma biblioteca como `Artista/Álbum (2025)/01 - Título.mp3` — útil ao baixar uma discografia completa, já que cada álbum cai na própria pasta junto com o ano de lançamento:

```
{artist}/{album} ({year})/{tracknumber} - {title}
```

Use `{artist}` em vez de `{artists}` numa pasta: com `{artists}`, uma música com convidados ganha uma pasta própria (`Christina Aguilera, Lil' Kim, Mýa, P!nk/`) em vez de ir para a do primeiro artista.

::: info
Isso é independente das opções **Organizar por artista** / **Organizar por álbum** — elas direcionam downloads de playlists/álbuns para pastas compartilhadas por artista ou por álbum em toda a sua biblioteca (veja [Organização de arquivos](file-organization.md)). `{tracknumber}` e `{year}` apenas permitem que um modelo como o acima monte esse mesmo layout manualmente, faixa por faixa, sem ativar essas opções.
:::

::: tip Coletâneas
O modelo vale para uma faixa de uma coletânea de vários artistas como para qualquer outra: `{artist}` é o primeiro artista da própria faixa, nunca "Various Artists". Veja [Vários artistas e coletâneas](file-organization.md#several-artists-and-compilations).
:::

## Downloads simultâneos

Controla quantas músicas são baixadas ao mesmo tempo. Escolha uma predefinição (1, 2, 3, 5, 8) ou digite qualquer valor personalizado de **1 a 30** no campo numérico ao lado delas.

| Valor | Comportamento |
|-------|-----------|
| **1** | Sequencial — uma música por vez (o mais seguro, menor uso de recursos) |
| **3** | Padrão. Bom equilíbrio entre velocidade e estabilidade. |
| **8** | Mais rápido para playlists grandes |
| **até 30** | Melhor para conexões muito rápidas; usa mais CPU e banda e aumenta a chance de o YouTube limitar você. |

O limite vale para todo download em lote — downloads de playlists/álbuns, o endpoint da fila em lote e [importações de biblioteca](library-import.md) por CSV — e para as consultas da sincronização das **[Pastas de músicas existentes](external-library.md)** (letras, capas, gênero). Ele também vale para as verificações do [Monitor de playlists](playlist-monitor.md): os downloads de um monitoramento esperam uma vaga livre como qualquer outro e aparecem como aguardando na fila, então adicionar muitos monitoramentos de uma vez, **Verificar agora** ou **Baixar tudo o que falta** nunca rodam mais downloads que este limite. Mudar este valor em Configurações tem efeito imediato, sem reiniciar; o servidor limita qualquer valor fora de `1–30`.

## Vagas para manutenção

Vagas de download só para as tarefas de manutenção: substituir músicas do [relatório de bitrate baixo](low-bitrate-report.md) e [Melhorar downloads do YouTube](youtube-upgrade.md). **Substituir áudio** na Biblioteca é um ajuste feito à mão, então continua usando as vagas normais. Escolha **Desligado (compartilhadas)**, o padrão, ou **de 1 a 8**.

- **Desligado**: essas tarefas compartilham as vagas de **Downloads simultâneos** com todos os outros downloads, como antes.
- **De 1 a 8**: elas ganham esse número de vagas próprias, além dos **Downloads simultâneos**. Os downloads normais nunca as usam, e as tarefas de manutenção nunca usam as normais, então uma melhoria longa não espera seus downloads e seus downloads nunca esperam por ela. Com 8 downloads simultâneos e 2 vagas para manutenção, até 10 músicas baixam ao mesmo tempo.

**Melhorar downloads do YouTube** passa a trabalhar em tantas músicas ao mesmo tempo quantas forem as vagas, e não espera mais seus próprios downloads terminarem (uma fila pausada continua segurando). As buscas e transferências do slskd dessas tarefas usam as mesmas vagas. O limite de contêiner recomendado na página [Manutenção](maintenance.md) conta essas vagas como downloads. Uma mudança vale sem reiniciar.

Enquanto o [Modo foco](maintenance.md#focus-mode) está ligado, essas tarefas e **Substituir áudio** usam todas as vagas juntas.

## Pausa entre downloads

Faz o Downtify esperar um número configurável de segundos ao terminar uma música antes de começar a próxima, em vez de disparar as requisições em sequência.

| Valor | Comportamento |
|-------|-----------|
| **0** | Padrão — desligado, sem espera. |
| **5 / 15 / 30 / 60** | Predefinições, ou digite qualquer valor personalizado de **0 a 300 segundos**. |

Vale para downloads de playlists, álbuns e lotes, [importações de biblioteca](library-import.md) por CSV e varreduras automáticas do Monitor de playlists. É ignorada em um download manual de uma única faixa (não há "próxima" música para esperar) e depois da *última* faixa de qualquer lote, para que a execução não termine com uma espera inútil.

Combinada com um valor menor de **Downloads simultâneos**, é a principal ferramenta para evitar o limite de requisições do YouTube ao baixar uma playlist grande ou uma biblioteca importada sem supervisão.

## Pausa entre consultas da sincronização

A mesma ideia, mas para as **[Pastas de músicas existentes](external-library.md)** em vez de downloads. A sincronização busca letras, capas ausentes e gênero em lotes de **[Downloads simultâneos](#parallel-downloads)** faixas por vez e depois espera este número de segundos antes do próximo lote. Padrão **0** (as consultas continuam rodando em paralelo, ainda limitadas por Downloads simultâneos). Use alguns segundos em uma coleção grande para que o LRCLIB, as fontes de capas e o iTunes não sejam acionados todos de uma vez.

## Horário de silêncio

Em **Configurações → Downloads e arquivos**, defina um horário diário em que o trabalho automático espera, por exemplo enquanto você assiste a filmes na mesma conexão. Vem **desativado**. **De** e **Até** usam o horário local do servidor, e o fim pode ser depois da meia-noite. Escolha o que espera:

- **Segurar as verificações agendadas**: nenhuma verificação agendada nova começa, e a que está em andamento não inicia outra música. Os monitoramentos continuam pendentes e seguem quando o horário de silêncio termina.
- **Segurar os trabalhos de manutenção agendados**: os trabalhos iniciados pelo agendamento esperam na fila da [Manutenção](maintenance.md). Um trabalho já em andamento continua.

O que você inicia nunca é retido: links colados, **Verificar agora**, trabalhos iniciados na página de Manutenção e a fila de downloads. O [modo foco](maintenance.md#focus-mode), que você liga à mão, vem antes do horário de silêncio. Playlists lidas pelo [companheiro do Spotify](spotify-companion.md) são verificadas quando ele as traz, também no horário de silêncio.

## Baixar capa

Controla se o Downtify incorpora a capa do álbum. Ligado por padrão. Desligue para pular totalmente a busca da capa — todas as outras tags (título, artista, álbum, ano, letra) continuam sendo incorporadas normalmente, mas os arquivos ficam menores e baixam um pouco mais rápido, já que a imagem da capa nunca é pedida nem gravada.

Desligar isto também pula a gravação do `cover.jpg` avulso que a opção *Organizar por álbum* (veja [Organização de arquivos](file-organization.md)) produz, e o [player](player.md) e a biblioteca não mostrarão capa nas faixas baixadas assim (aparece o ícone de nota musical no lugar).

Esse `cover.jpg` é compartilhado por todas as faixas da pasta do álbum. Excluir uma faixa pela página Biblioteca também o remove, mas só quando ela é a **última** faixa restante na pasta — enquanto houver outra faixa do mesmo álbum, a capa fica.

## Resolução da capa

Só importa quando **Baixar capa** (acima) está ligado. **Tamanho da capa** é o tamanho que a capa incorporada de cada download busca, em pixels (largura e altura). Escolha uma predefinição (600, 1000, 1200, 1400, 2000) ou digite qualquer valor de **300 a 3000**. O padrão é 1200.

Quando a capa que a fonte da faixa oferece é menor — a maior do Spotify tem 640 px, a do Deezer 1000 px —, o Downtify pede ao mesmo tempo ao Spotify, iTunes, YouTube Music e Deezer a capa da mesma música, cada um nesse tamanho, e incorpora a maior. Uma capa só conta quando o artista e o título batem com a faixa, então a capa de outra música nunca é usada.

As capas nunca são ampliadas. iTunes e YouTube Music reduzem a imagem original ao tamanho pedido e enviam o próprio original quando ele é menor — a maioria dos lançamentos tem 1400 px ou mais por lá. O Deezer oferece só quatro tamanhos fixos (56, 250, 500 e 1000 px); é usado o menor que alcança o tamanho. Quando nenhuma fonte o alcança, a maior capa encontrada é incorporada e o log registra isso.

**Tamanho mínimo da capa** (desligado por padrão) eleva essa meta: a capa precisa alcançar o maior dos dois valores, e os botões de **Tamanho da capa** abaixo do mínimo ficam acinzentados.

Para levar a esse tamanho as capas que já estão na sua biblioteca, rode **Melhorar biblioteca** com a categoria de capas; por padrão ela melhora capas com menos de 1200 px.

Mudar este valor nas Configurações vale na hora — não é preciso baixar de novo nada que já esteja no disco.

## Sobrescrever arquivos existentes

Ligado por padrão, como no comportamento histórico do Downtify: todo download passa pelo pipeline (busca do áudio, tags, capa, letra) e sobrescreve o que já estiver no caminho de saída calculado.

### O que "de novo" realmente significa

Ligado, um novo download é uma **execução totalmente nova**, não um reparo do arquivo existente. O Downtify não olha o que você já tem: ele pesquisa as suas [fontes de áudio](#audio-provider) na ordem configurada — então, se o slskd for o primeiro, o slskd é tentado primeiro, e não só como alternativa —, busca o áudio na fonte que responder e grava nele as tags, a capa e a letra de hoje.

Isso tem uma consequência que vale conhecer antes de baixar de novo uma biblioteca grande:

::: warning Um formato diferente deixa o arquivo antigo para trás
O novo arquivo é gravado no caminho que o [modelo de nome de arquivo](#output-filename-template) produz, com a extensão do **novo** áudio. O Downtify sobrescreve o arquivo antigo só quando os dois terminam com a mesma extensão.

Então, baixar de novo `Artista - Música.mp3` quando o slskd responde com um FLAC dá **os dois**: `Artista - Música.mp3` (o antigo, intocado) e `Artista - Música.flac`. Com [Deixar os arquivos do slskd onde estão](slskd-navidrome.md#leave-files-in-place) ligado — o padrão —, o arquivo do slskd nem é copiado para a sua pasta de downloads, então o antigo continua exatamente onde estava e o novo fica em `slskd/`.

Nada se perde, mas você ganha duplicatas. Para realmente substituir um arquivo, veja [Substituir áudio](replace-audio.md), que mantém o caminho, o formato e as tags.
:::

### A capa vem do Spotify ou do YouTube Music, não do arquivo

Qualquer arte que o áudio baixado traga — inclusive uma capa de alta resolução incorporada em um arquivo do slskd — é **descartada e substituída** durante a gravação das tags. O Downtify sempre incorpora a capa que busca para a faixa no Spotify ou no YouTube Music, na [resolução da capa](#cover-art-resolution) que você configurou (600 px por padrão). O mesmo vale para título, artistas, álbum e o resto das tags: as tags da própria fonte não são mantidas.

Se o que você quer é uma capa maior em arquivos que já tem, baixar de novo é o caminho longo. [Melhorar biblioteca](library-upgrade.md) faz exatamente isso — compara a capa incorporada de cada arquivo com a do Spotify, do iTunes e do YouTube Music, grava a maior, completa letras e tags ausentes e nunca toca no áudio.

Desligue para nunca baixar uma música que já está no disco. Isso importa mais ao baixar uma playlist, importar uma [biblioteca por CSV](library-import.md) ou deixar o [Monitor de playlists](playlist-monitor.md) sincronizar playlists que compartilham faixas entre si ou com músicas que já estão na sua biblioteca — com a opção ligada, cada uma dessas duplicatas é baixada de novo.

Desligada, o Downtify procura a música **em qualquer lugar da pasta de downloads**, não só onde o novo download iria:

- a raiz da biblioteca (downloads de faixas avulsas),
- a pasta de qualquer playlist (downloads de playlists, importações por CSV, Monitor de playlists),
- uma pasta de artista/álbum, ou o layout plano de antes de você ligar ou desligar *Organizar por artista/álbum*.

Uma música conta como já baixada quando um arquivo de áudio (`.mp3`, `.flac`, `.m4a`, `.ogg`, `.opus`) tem o nome que o [modelo de nome de arquivo](#output-filename-template) produz para ela, comparado sem diferenciar maiúsculas de minúsculas. Um arquivo `.lrc` de letra sozinho não conta. Se o modelo contém pastas (por exemplo `{artists}/{title}`), essas pastas também precisam coincidir, para que a música de outro artista com o mesmo título não seja confundida com esta. Como os arquivos não carregam o ID da faixa do Spotify/YouTube, a correspondência é pelo nome: um arquivo que você renomeou, ou salvo com outro modelo de nome de arquivo, não será reconhecido.

Quando uma música é pulada:

- Nada é buscado: nem áudio, nem capa, nem letra, nem nova gravação de tags. Para faixas do Spotify, a verificação roda antes até da busca no YouTube Music, então músicas já baixadas não custam nenhuma requisição de busca.
- A fila mostra a música como concluída, e os [arquivos M3U](m3u-export.md) das playlists apontam para o arquivo existente onde quer que ele esteja (por exemplo `../Artista - Título.mp3`), então a playlist continua tocando por inteiro.
- Se a mesma música entra na fila duas vezes ao mesmo tempo (listada duas vezes em uma playlist, ou em duas playlists baixadas em paralelo), só uma cópia é baixada. A outra espera por ela e depois é pulada.

## Faixas longas

**Configurações → Downloads e arquivos → Duração máxima** limita a duração das faixas para downloads *e* streams (padrão **10 minutos**, `0` aceita tudo). Músicas mais longas são recusadas antes de qualquer coisa ser buscada, com o erro de fila *"faixas acima de … não são baixadas"* — mixes e uploads de uma hora nunca são o que uma faixa da biblioteca deveria ser. O mesmo limite protege o streaming: uma faixa mais longa é recusada com `400` (quem conhece a duração a passa em `duration`, e o arquivo em cache é verificado de qualquer forma), então uploads longos também nunca se acumulam no cache de streaming. Arquivos já baixados e episódios de podcast (que costumam ser mais longos) não são afetados.

## Provedor de áudio

O provedor de áudio padrão é o **YouTube Music**. O Downtify usa o [`ytmusicapi`](https://ytmusicapi.readthedocs.io/) para buscar a melhor correspondência comparando a duração da faixa. Quando o YouTube Music não tem uma correspondência aceitável, ou só uma com duração muito diferente (provavelmente outra gravação), o Downtify recorre automaticamente à busca no YouTube comum — veja [Como funciona](../how-it-works.md#fallback-to-standard-youtube).

**Configurações → Fontes de áudio** também pode usar só o **YouTube** comum, ou o **slskd** (Soulseek), como uma lista ordenada de alternativas — veja [slskd e Navidrome](slskd-navidrome.md#audio-sources-and-fallback-order).

### Forçar uma fonte de áudio específica

Se o Downtify escolher o vídeo errado do YouTube Music (por exemplo, um cover em vez do original), você pode substituí-lo por faixa:

**Opção A — cole direto uma URL do YouTube Music**

Cole `https://music.youtube.com/watch?v=…` (ou uma URL comum `youtube.com/watch?v=…`) na barra de busca e clique em baixar. O Downtify busca o áudio exatamente desse vídeo.

::: info
Ao baixar por URL do YouTube, os metadados (título, artista, capa) vêm do YouTube e não do Spotify. Para tags limpas, use a Opção B.
:::

**Opção B — forçar o áudio de uma faixa que falhou**

1. Na **Fila de downloads**, clique em **Forçar fonte de áudio** sob uma faixa que falhou.
2. Cole uma URL do YouTube ou do YouTube Music no campo que aparece.
3. Pressione **Enter** ou clique em **Aplicar**.

O Downtify baixa a faixa de novo usando exatamente esse vídeo, mantendo todos os metadados do Spotify (título, artista, álbum, capa, letra).

## Metadados incorporados

O Downtify incorpora as tags a seguir em todo arquivo baixado, qualquer que seja o formato:

| Tag | Fonte |
|-----|--------|
| Título | Embed do Spotify |
| Artista(s) | Embed do Spotify |
| Álbum | Embed do Spotify — em um download de faixa avulsa, o álbum que a página pública da faixa no Spotify indica (o embed da faixa em si não traz nenhum) |
| Ano | Embed do Spotify (busca no nível da faixa) |
| Capa do álbum | Embed do Spotify (capa no nível da faixa) para faixas resolvidas pelo Spotify; miniatura do YouTube Music ou capa do Deezer nos demais casos. Opcional — veja [Baixar capa](#download-cover-art) e [Resolução da capa](#cover-art-resolution) |
| Letra | lrclib (se ativado) |
| ISRC | Deezer, só quando há certeza. Opcional — **Gravar códigos ISRC** (veja abaixo) |

O **ISRC** é o código que uma gravadora dá a uma gravação, como `USCM51600061`. Com **Configurações → Tags e letras → Gravar códigos ISRC** ativado (padrão), cada novo download é buscado no Deezer: um download do Deezer usa o código da própria faixa; qualquer outro é buscado por artista, título e duração, e o código só é gravado quando todos os resultados concordam. Uma música que o Deezer não identifica com certeza fica sem código em vez de receber um errado. O Monitoramento de artistas e a verificação de duplicatas comparam primeiro por esse código, então a mesma gravação é reconhecida mesmo quando dois catálogos a chamam de forma diferente. Os arquivos que já estão na sua biblioteca não mudam, e o Navidrome não identifica músicas pelo ISRC, então gravá-lo não muda nada lá.
