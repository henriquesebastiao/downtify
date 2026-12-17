---
icon: lucide/youtube
---

# Melhorar downloads do YouTube

O YouTube e o YouTube Music entregam áudio de cerca de **128–160 kbps**. O Downtify o salva no formato que você escolheu, como MP3 320, mas o rótulo não devolve o que a fonte não tinha: o arquivo diz 320 kbps, o som continua em cerca de 128. Cópias reais de 320 kbps vêm do Soulseek (slskd).

**Melhorar downloads do YouTube** encontra essas músicas e substitui cada uma por uma cópia real do Soulseek, **automaticamente**: não há nada para revisar. Cada arquivo substituído vai para a [lixeira de músicas](music-trash.md), então você pode desfazer. Quando o Soulseek não tem uma cópia boa ou segura o bastante, a música simplesmente fica como a cópia do YouTube, e a página diz por quê.

Só administradores podem usar (veja [Usuários e login](users.md#admins-and-users)). Precisa do [slskd](slskd-navidrome.md) e da [lixeira de músicas](music-trash.md).

## Como abrir

Abra em **Manutenção → Melhorar downloads do YouTube**.

Abrir a seção não lê nem grava nada. Nada é substituído até você clicar em **Iniciar** (ou ligar **Continuar toda noite**).

## O que ele encontra

- **Músicas que o Downtify baixou do YouTube ou do YouTube Music.** O Downtify lembra de onde veio cada download.
- **Músicas com perdas mais antigas sem fonte conhecida** (baixadas antes de o Downtify registrar isso). Cada uma é verificada **uma vez**, ouvindo onde suas frequências altas param e como ela foi feita: uma conversão do YouTube, ou um corte perto de 16 kHz, entrega uma origem de baixa qualidade, diga o rótulo o que disser. Isso exige o FFmpeg no servidor; sem ele, só são melhoradas as músicas com fonte do YouTube conhecida.

Músicas do Soulseek, do Deemix ou de uma pasta de música ficam como estão, assim como arquivos sem perdas (FLAC). Uma música cujo som já é bom aparece em **Já estão boas** e não é verificada de novo.

## Como uma música é melhorada

Para cada música, o Downtify procura no Soulseek do mesmo jeito que o [Relatório de bitrate baixo](low-bitrate-report.md) e só aceita uma cópia **melhor que a qualidade real da música** (cerca de 128 kbps nas músicas do YouTube): primeiro um MP3 de 320 kbps, depois 256 kbps ou mais, depois outros formatos com perdas de 256 kbps ou mais. Cópias sem perdas não são usadas, e um formato em **Formatos a evitar** ([Configurações de download](download-settings.md)) nunca.

Quando a correspondência é clara, o Downtify baixa a cópia e a verifica: áudio legível, a música certa, mais ou menos a mesma duração, realmente melhor que a sua música, e **o próprio som dela não pode entregá-la como baixa qualidade também**. Uma cópia aprovada substitui a música exatamente como **Substituir** no Relatório de bitrate baixo: mesmas tags, capa e letras, cada playlist, curtida e nota passa para ela, e o arquivo antigo vai para a lixeira de músicas do administrador que clicou em **Iniciar**.

Uma cópia cujo som não pode ser julgado nem para um lado nem para o outro também é usada: ela já passou em todas as outras verificações. Quando só há correspondências imprecisas (por exemplo, um nome de arquivo sem artista, que poderia ser outra versão), nada é baixado e a música fica como a cópia do YouTube, em **Só correspondências fracas**.

O Downtify pega leve com o slskd: uma música por vez, meio minuto entre duas músicas e nenhuma melhoria enquanto seus próprios downloads estão em andamento ou esperando na [fila de downloads](download-queue.md). Uma fila de downloads pausada também o segura, mesmo vazia: a página então diz **Aguardando: sua fila de downloads está pausada**, com um botão para a fila. Com as [Vagas para manutenção](download-settings.md#slots-for-maintenance) ligadas, trabalha nessa quantidade de músicas ao mesmo tempo em vagas próprias e para de esperar seus downloads (uma fila pausada continua segurando).

No [Modo foco](maintenance.md#focus-mode), seus próprios downloads esperam e a melhoria recebe todas as vagas de download. Primeiro ela termina a música em que está. Ela nunca trabalha em mais músicas ao mesmo tempo do que o slskd aceita: 8 para cada tipo de vaga ([Downloads simultâneos](download-settings.md#parallel-downloads) e [Vagas para manutenção](download-settings.md#slots-for-maintenance)), ou seja, 16 no máximo.

## Como executar

- **Iniciar** começa uma execução em segundo plano. Você pode sair da página; a execução continua e volta sozinha depois de um reinício.
- **Parar** para na hora: a música que ainda está baixando é cancelada e espera a próxima execução (uma cópia já baixada ainda é colocada no lugar).
- **Continuar toda noite** trabalha em até 200 das músicas que faltam, toda noite às 3:00 (horário do servidor). Vem desligado.

Enquanto uma execução acontece, a página mostra a música em andamento (ou **Esperando seus downloads terminarem**) e, na primeira vez, quantas músicas sem fonte conhecida já foram verificadas. Os contadores mostram quantas músicas foram **Encontradas** e quantas estão **Aguardando**, **Melhoradas** e **Mantidas como cópia do YouTube**.

A página **Fila** também mostra a execução: **Melhorando downloads do YouTube**, quantas músicas faltam, a música em andamento e um link para esta página. Quando não está rodando mas **Continuar toda noite** está ligado, uma linha discreta diz que ela roda toda noite às 3:00.

Se o slskd parar de responder, ou cair da rede Soulseek, a execução para e avisa; a música em andamento é tentada de novo na próxima vez. Nada roda no [Modo somente biblioteca](library-only.md).

## Músicas mantidas como cópia do YouTube

**Mantidas como cópia do YouTube** agrupa por motivo as músicas para as quais o Soulseek não tinha uma cópia boa ou segura. Elas ficam exatamente como estavam. Cada motivo diz o que pode ajudar, e **Mostrar músicas** as lista (as primeiras 1.000 de cada motivo). Nos motivos que significam que nenhuma cópia foi encontrada ou aceita, a linha de cada música diz quando ela foi tentada e com quais configurações, e **Configurações diferentes das atuais** marca as músicas tentadas com configurações que mudaram desde então. Essas músicas nunca são tentadas de novo sozinhas, nem na próxima execução, nem à noite, nem quando as configurações mudam: toque em **Tentar de novo** em um grupo, ou em **Tentar todas de novo**, ou inicie uma [nova verificação](#rechecking), quando quiser procurar outra vez.

| Motivo                                     | O que pode ajudar                                                                                                                                                                         |
| ------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Ninguém compartilhava**                  | Tentar de novo mais tarde; um tempo limite maior na **Busca normal** dá mais tempo às buscas                                                                                                        |
| **Nenhuma cópia correspondia**             | Conferir as tags da música; nenhuma configuração muda isso; outras versões (mix, edit, ao vivo, remix…) são ignoradas de propósito, para que uma versão errada nunca substitua sua música |
| **Só correspondências fracas**             | Tentar de novo mais tarde: pode aparecer uma cópia com nome melhor                                                                                                                        |
| **Correspondência não próxima o bastante** | Tentar de novo mais tarde; nenhuma configuração muda isso                                                                                                                                 |
| **Nenhuma cópia boa o bastante**           | Menos **Formatos a evitar**                                                                                                                                                               |
| **Nenhuma cópia melhor que a sua**         | Nada: **Tentar todas de novo** pula este                                                                                                                                                  |
| **A busca não funcionou**                  | Tentar de novo; um tempo limite maior na **Busca normal**                                                                                                                                           |
| **Sem título ou artista**                  | Adicioná-los ao arquivo; **Tentar todas de novo** pula este                                                                                                                               |
| **O download não terminou**                | Tentar de novo mais tarde; um tempo limite maior na **Busca normal** ou **Tempo limite na fila**                                                                                                    |
| **A cópia também era de baixa qualidade**  | Tentar de novo: outra cópia pode ser real                                                                                                                                                 |

O tempo limite da **Busca normal** e o **Tempo limite na fila** ficam em **Configurações → Downloads e arquivos → Qualidade do slskd**; **Formatos a evitar**, em **Configurações → Downloads e arquivos**. Nos outros motivos (música ou duração errada na cópia, a lixeira de músicas recusando a música, um arquivo que não pôde ser gravado), a página diz o que fazer.

## Verificar de novo

Quando o Soulseek não tinha uma cópia boa o bastante, o Downtify guarda **quando** procurou e **com quais configurações** julgou: os formatos permitidos (MP3, M4A, OGG e Opus, menos **Formatos a evitar**), as tolerâncias de duração e o mínimo fixo de 256 kbps desta tarefa. **Mostrar músicas** mostra isso na linha de cada música. As músicas tentadas antes de o Downtify salvar as configurações mostram só a data.

**Verificar de novo músicas sem cópia no slskd** procura de novo no Soulseek essas músicas, com as suas configurações atuais. Cobre os motivos que significam que nenhuma cópia foi encontrada ou aceita: **Ninguém compartilhava**, **Nenhuma cópia correspondia**, **Só correspondências fracas**, **Correspondência não próxima o bastante**, **Nenhuma cópia boa o bastante**, **Nenhuma cópia melhor que a sua**, **A cópia também era de baixa qualidade**, **Música errada na cópia**, **Duração diferente** e **Áudio ilegível**. Buscas e downloads que falharam, tags ausentes e erros de gravação continuam com **Tentar de novo**.

- Escolha **Todas**, **Tentadas antes de uma data** (o início desse dia, onde você está) ou **Tentadas com configurações diferentes das atuais**. O botão diz quantas músicas são, por exemplo **Verificar 12 músicas de novo**. As músicas tentadas antes de o Downtify salvar as configurações não entram na terceira escolha; a página diz quantas são.
- Nada é verificado de novo até você apertar o botão: nem depois de mudar as configurações, nem à noite, nem depois de uma atualização.
- Uma nova verificação é uma tarefa da fila de [Manutenção](maintenance.md): espera a sua vez como as outras, e só uma espera por vez (uma nova escolha substitui a que está esperando). Ela precisa do slskd e da lixeira de músicas, como **Iniciar**. **Parar** funciona como em uma execução.
- Ela tenta só as músicas que a sua escolha pegou quando você apertou o botão. Nunca pega músicas em espera e nunca procura músicas novas. Depois de uma reinicialização, continua com as músicas que sobraram; depois de **Parar**, o resto fica como estava até você verificar de novo.
- Uma cópia melhor substitui a música como em uma execução normal: o arquivo antigo vai para a [lixeira de músicas](music-trash.md). O que conta aqui: **Formatos a evitar** e as tolerâncias de duração. Esta tarefa sempre exige pelo menos 256 kbps, seja qual for o bitrate mínimo do seu slskd.

## Desfazer uma melhoria

**Melhoradas recentemente** lista as últimas músicas substituídas. Abra a **Lixeira** (**Abrir a lixeira**) e restaure o arquivo antigo; ele volta ao lado da cópia nova. Apague a cópia nova da Biblioteca se não a quiser.

## API

| Método | Caminho                                | Descrição                                                                               |
| ------ | -------------------------------------- | --------------------------------------------------------------------------------------- |
| `GET`  | `/api/library/youtube-upgrade`         | Contadores, motivos, se há uma execução, o interruptor noturno                          |
| `GET`  | `/api/library/youtube-upgrade/files`   | As músicas em um estado (`?status=failed`, `upgraded`, … e `&reason=`)                  |
| `POST` | `/api/library/youtube-upgrade/start`   | Iniciar uma execução (`409` quando o slskd ou a lixeira de músicas está desligado)      |
| `POST` | `/api/library/youtube-upgrade/stop`    | Parar na hora (a música baixando espera)                                                |
| `POST` | `/api/library/youtube-upgrade/retry`   | Tentar de novo músicas que falharam (`{"reasons": [...]}` para alguns motivos)          |
| `GET`  | `/api/library/youtube-upgrade/recheck` | Quantas músicas uma nova verificação tentaria (`?which=all`, `before` ou `different`)   |
| `POST` | `/api/library/youtube-upgrade/recheck` | Iniciar uma nova verificação (`{"which": "all"}`; `409` se nenhuma música corresponder) |
| `PUT`  | `/api/library/youtube-upgrade/nightly` | Ligar ou desligar **Continuar toda noite** (`{"on": true}`)                             |
