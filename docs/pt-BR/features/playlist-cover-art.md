---
icon: lucide/image
---

# Capa das playlists

O Downtify pode salvar a capa da própria playlist ao lado do seu [arquivo M3U](m3u-export.md), para que servidores de mídia e gerenciadores de arquivos mostrem a arte real da playlist em vez de um ícone genérico.

Ativado por padrão. Desative em **Configurações → Downloads e arquivos → Salvar a capa da playlist**.

## Onde o arquivo vai

A capa é gravada com o **mesmo nome e na mesma pasta do M3U da playlist**, com a extensão `.jpg`:

```
<downloads>/<nome-da-playlist>/<nome-da-playlist>.m3u
<downloads>/<nome-da-playlist>/<nome-da-playlist>.jpg
```

Com *Organizar por artista* ou *Organizar por álbum* ativado, as faixas ficam espalhadas por pastas de artistas e o M3U vai para um diretório central `Playlists/` (veja [Organização de arquivos](file-organization.md)) — a capa vai junto:

```
<downloads>/Playlists/<nome-da-playlist>.m3u
<downloads>/Playlists/<nome-da-playlist>.jpg
```

::: info Precisa do M3U
Com **Gerar playlists M3U** desativado, nenhuma capa é salva também: o Downtify posiciona a imagem pelo caminho do M3U, então sem ele não há onde colocá-la. A configuração fica oculta enquanto a gravação de M3U está desativada.
:::

## Fontes e resolução

| Fonte | Resolução |
|--------|-----------|
| **Spotify** | O maior tamanho que o Spotify tem: 1280×1280 para as próprias playlists e mixes do Spotify ("Disney Hits", "Chill Mix", "This Is …"), mesmo que a página só indique 640 ou 320. As outras playlists recebem a maior imagem que a página oferece |
| **YouTube Music** | Sempre solicitada em 1200×1200, independentemente da [Resolução da capa](download-settings.md#cover-art-resolution), que afeta apenas as capas por faixa |
| **Deezer** | 1200×1200, embora o Deezer indique no máximo 1000 |

Os dois serviços entregam JPEG para essas URLs mesmo quando a arte original era PNG, então o arquivo é sempre salvo como `.jpg`. Quando o tamanho maior não existe para uma imagem, é usado o maior indicado.

## Quando é baixada

**Antes das faixas**, nos dois casos — a pasta já se parece com a playlist enquanto se enche, e um servidor de mídia que escaneie no meio do download encontra a arte em vez de uma pasta vazia:

- **Um download manual de playlist** — uma vez, assim que o nome da playlist é resolvido, antes de a primeira faixa começar.
- **[Monitor de playlists](playlist-monitor.md)** — uma vez por varredura que tenha algo para baixar, antes da primeira faixa dessa varredura. Uma varredura que não encontra nada novo não busca de novo.

Uma imagem salva nunca é trocada por uma cópia menor da mesma imagem, por exemplo quando o tamanho maior não respondeu em uma verificação. Uma imagem nova no serviço substitui a antiga, seja qual for o tamanho.

Falhar em resolver ou baixar a capa (um erro de rede, uma playlist sem arte) é registrado em log e ignorado — nunca atrasa nem faz falhar o próprio download.

## Melhorar imagens antigas

Imagens salvas por um Downtify mais antigo podem ser menores do que o serviço tem agora: 300 ou 320 pixels onde existe 1280. A imagem de uma playlist monitorada se atualiza sozinha na próxima verificação. Para fazer todas de uma vez, use **Verificar capas** ou **Melhorar capas**. Os mesmos botões estão em três lugares: em **Configurações → Downloads e arquivos**, abaixo de **Salvar a capa da playlist**; na seção **Capas pequenas de playlists e álbuns** do [Doutor](doctor.md); e na lista **Iniciar uma tarefa** da página [Manutenção](maintenance.md), que sempre melhora.

- **Verificar capas** lista cada imagem que pode ser maior, com o tamanho atual e o novo, e não muda nada. **Melhorar N capas**, abaixo da lista, faz isso depois.
- **Melhorar capas** procura e substitui de uma vez.

Ela olha cada playlist monitorada com uma imagem salva e cada pasta de álbum da pasta de downloads que tem um `cover.jpg`. O `cover.jpg` de um álbum é substituído pela maior capa dentro das suas músicas quando ela é maior; assim, depois que [Melhorar biblioteca](library-upgrade.md) der às músicas capas de 1200 pixels, a imagem da pasta acompanha. Os downloads e a melhoria da biblioteca também fazem isso sozinhos a partir de agora. Pastas de uma [pasta de música existente](external-library.md) não são tocadas. A verificação espera a vez com as outras tarefas grandes, e **Parar** a encerra entre duas imagens.

## Na interface do Downtify

Uma playlist que tem arte própria (baixada com uma playlist do Spotify ou do YouTube) a mostra em todo lugar onde a Biblioteca lista playlists — a grade, a página da playlist, a barra lateral e o player. Playlists sem uma, e playlists que você cria na Biblioteca, mostram um mosaico de até quatro capas de faixas distintas: duas lado a lado, três como um bloco alto à esquerda e dois empilhados à direita, quatro em uma grade 2×2. A mesma colagem é gravada como `<nome-da-playlist>.jpg` ao lado do M3U de uma playlist manual, para que o Navidrome também a veja, e é refeita sempre que você adiciona ou remove músicas.

## Navidrome

Nada a configurar: o Navidrome resolve a arte das playlists a partir de uma **imagem auxiliar** — um arquivo com o nome da playlist, na mesma pasta — que é exatamente o que o Downtify grava. Desde que a pasta de música do Navidrome inclua a sua pasta de downloads, a arte aparece na próxima varredura dele. Nenhuma chamada de API do Downtify está envolvida. Veja [slskd e Navidrome](slskd-navidrome.md#navidrome).

## Limpeza

Excluir uma playlist pela página da Biblioteca remove a capa junto com o M3U e as faixas — veja [Excluindo uma playlist](slskd-navidrome.md#deleting-a-playlist).
