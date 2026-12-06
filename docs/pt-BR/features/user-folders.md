---
icon: lucide/folders
---

# Uma pasta para cada usuário

Por padrão, toda música vai direto para a pasta de música (`/downloads`), não importa quem pediu. Com **Configurações → Biblioteca → Pasta separada para cada usuário** ligado, os downloads de cada conta passam a ser salvos numa pasta só dela, **dentro** da pasta de música:

```
/downloads/
├── alice/
│   └── Daft Punk/Discovery/Daft Punk - One More Time.mp3
├── bob/
│   └── Daft Punk/Discovery/Daft Punk - One More Time.mp3
└── Daft Punk/...            ← as músicas de antes ficam onde estão
```

Assim outro app consegue ler a música de cada pessoa separadamente: uma biblioteca do [Navidrome](https://www.navidrome.org/) por pessoa apontando para `/music/alice`, um celular sincronizando uma pasta, um servidor de mídia com um compartilhamento por membro da família. Não há nada novo para mapear no Docker: as pastas são criadas dentro do volume que você já monta em `/downloads`.

A opção vem desligada tanto em servidores novos quanto nos atualizados, então nada muda de lugar até um administrador ligá-la.

## Como as pastas são nomeadas

- Uma conta ganha sua pasta na primeira vez que baixa algo com a opção ligada, com o nome de usuário dela (`alice`).
- O nome fica daí em diante: renomear a conta não move as músicas, então um servidor de mídia apontado para a pasta continua encontrando tudo.
- Quando já existe uma pasta com esse nome e com conteúdo (a pasta de um artista de antes, por exemplo), o id da conta é acrescentado: `queen-3`. Uma pasta vazia é aproveitada, então você pode criar as pastas à mão antes de apontar outro app para elas.
- Os administradores veem a pasta de cada conta em **Configurações → Usuários**, ao lado do último login.

## O que vai para onde

- Tudo o que uma conta pede cai na pasta dela: buscas, links, álbuns, playlists e as músicas que as watches do [Monitor de playlists](playlist-monitor.md) dela trazem.
- O layout de sempre vale **dentro** da pasta: organizar por artista e álbum, pastas de playlist e o modelo de nome de arquivo funcionam como antes (`alice/Road Trip/…` para uma pasta de playlist).
- Downloads que ninguém pediu (uma watch sem dono, o próprio servidor) continuam indo para a própria pasta de música.
- Uma música que outra pessoa já tem não é baixada de novo: ela é vinculada à pasta da conta, junto com o `.lrc` e o `cover.jpg` do álbum. É um hard link quando o disco permite, então não ocupa espaço extra; senão, é uma cópia.
- Músicas do Soulseek são copiadas para a pasta mesmo com **Manter arquivos na pasta do slskd** ligado. O Deemix mantém a pasta dele.
- As playlists M3U ficam onde estavam: em `Playlists/` ou na pasta da própria playlist.

::: tip Combine com Cada usuário tem a própria biblioteca
**Cada usuário tem a própria biblioteca** (mesma seção) faz o próprio Downtify mostrar a cada pessoa só as músicas dela. Com as duas ligadas, um usuário vê o que está na pasta dele, mais as músicas das playlists que ele pode abrir. Sem ela, todo mundo continua navegando a biblioteca inteira, e as cópias de cada pasta aparecem uma vez por pasta.
:::

## Apagando músicas

Uma música na pasta de uma conta é só dessa conta. O dono dela (ou um administrador) pode apagá-la; apagar não mexe nas cópias que os outros têm nas pastas deles. Cópias em pastas diferentes também não aparecem como [duplicatas](storage-usage.md).

## Músicas de antes

Ligar a opção não move nada: as músicas que já estão na biblioteca ficam onde estão e mantêm seus donos. Só os novos downloads vão para as pastas. Para dar a alguém as músicas mais antigas, mova os arquivos para a pasta dessa pessoa à mão e depois aperte **Configurações → Biblioteca → Corrigir caminhos** para as playlists acompanharem (veja [Corrigir caminhos da biblioteca](library-catalog.md#fix-library-paths)).

Desligar de novo faz os novos downloads voltarem para a pasta de música; as pastas e o que há nelas ficam.
