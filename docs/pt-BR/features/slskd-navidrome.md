---
icon: lucide/share-2
---

# slskd e Navidrome

Duas integrações opcionais para bibliotecas auto-hospedadas:

- **[slskd](https://github.com/slskd/slskd)** — baixe faixas da rede Soulseek pelo seu próprio servidor slskd, como uma fonte de áudio extra ao lado do YouTube Music e do YouTube.
- **[Navidrome](https://www.navidrome.org/)** — espelhe as playlists que você baixa no Navidrome, para que apareçam em qualquer cliente Subsonic.

Ambas vêm desligadas por padrão e são configuradas em **Configurações**.

## Fontes de áudio e ordem de alternativas

**Configurações → Fontes de áudio** é uma lista ordenada. Toque em uma fonte para adicioná-la ou removê-la; com mais de uma selecionada, use as setas para reordená-las. Cada faixa tenta as fontes nessa ordem e para na primeira que fornece áudio:

| Fonte | O que faz |
|--------|-------------|
| **YouTube Music** | O padrão. Pesquisa no YouTube Music, recorrendo ao YouTube comum quando não há correspondência aceitável — veja [Como funciona](../how-it-works.md#fallback-to-standard-youtube). |
| **YouTube** | Pesquisa só no YouTube comum. |
| **SoundCloud** | Desligada por padrão. Pesquisa no SoundCloud e baixa a faixa exata de um link do SoundCloud colado — [SoundCloud](soundcloud.md). |
| **slskd** | Pesquisa no Soulseek pelo slskd e baixa o arquivo que melhor corresponder. |

Ativar o slskd o coloca em primeiro na lista. Se o slskd acabar sendo a única fonte, o YouTube Music e o YouTube ainda são tentados depois dele, então uma faixa que o slskd não encontra ainda é baixada. A fila de downloads mostra qual fonte atendeu cada faixa.

## slskd

### Configuração

1. Execute o slskd e crie uma chave de API para o Downtify (veja a documentação do slskd).
2. Monte a pasta de downloads do slskd no contêiner do Downtify — a mesma pasta do host em que o slskd grava. Veja [Docker Compose → Com slskd](../getting-started/docker-compose.md#with-slskd-soulseek).
3. Em **Configurações → slskd (Soulseek)**, ative o slskd e preencha:
    - **URL do slskd** — por exemplo `http://slskd:5030` quando os dois contêineres compartilham uma rede Docker.
    - **Chave de API**.
    - **Pasta de downloads** — o caminho *dentro do contêiner do Downtify* em que essa pasta está montada (padrão `/slskd`), não o caminho do host.

Salvar é recusado com uma mensagem de erro se o slskd estiver ativado sem URL ou chave de API.

### Testando a conexão

Pressione **Testar conexão** sob os campos para verificá-los antes de salvar — ele usa o que está digitado no formulário, salvo ou não, e não altera nada. Ele informa:

| Resultado | O que significa |
|--------|---------------|
| **Conectado ao slskd 0.21.4.** | O endereço está certo e a chave de API foi aceita |
| **O slskd está conectado ao Soulseek.** / **não está conectado** | Se o próprio slskd está conectado à rede Soulseek. Se não estiver, as buscas não acham nada até que esteja — um aviso, já que as configurações em si estão certas |
| **O Downtify consegue ler `/slskd`.** / **não consegue ler** | Se a pasta de downloads acima existe dentro *deste* contêiner e é legível. A causa usual de um aviso é uma pasta que não está montada — veja [Configuração](#setup) |
| **O slskd recusou a chave de API.** | O servidor respondeu, mas não a esta chave |
| **Não foi possível alcançar … / não respondeu a tempo.** | Endereço ou porta errados, o servidor está fora do ar ou não é alcançável a partir do contêiner do Downtify |
| **Não parece ser o slskd.** | Algo respondeu, mas não o slskd — muitas vezes uma porta errada, ou um caminho base faltando no endereço |
| **O certificado HTTPS não é confiável.** | Use `http://` na sua própria rede, ou um certificado de uma autoridade confiável; o Downtify não ignora a verificação de certificados |

Editar qualquer campo limpa o último resultado, já que ele não descreve mais o que está no formulário. O botão fica desativado até o endereço e a chave estarem preenchidos.

### Como uma faixa é associada

O Downtify pesquisa no slskd com o título e o artista da faixa e classifica os resultados pela proximidade do nome do arquivo e da duração com a faixa. Quais dos arquivos correspondentes ele pode escolher, e em que ordem, é definido pela [escada de qualidade](#the-quality-ladder). Em cada etapa ele tenta até **Tentativas de candidatos** arquivos (5 por padrão), um após o outro. Quando uma transferência termina, o Downtify confere as tags e a duração do arquivo com a faixa antes de mantê-lo. Um arquivo cujo nome ou pasta indica outra versão da música — um mix, edit, dub, VIP, mashup, demo, session ou versão acústica como `(Josh Harris Mix)` ou `(Radio Edit)` — é ignorado, a menos que o próprio título, álbum ou artista da faixa tenha essa palavra; `(Original Mix)`, `(Album Version)`, remasterizações e pastas de edição como `Hot Fuss (Deluxe Version)` são mantidos.

Se nada aceitável aparecer, a transferência não terminar dentro do limite de tempo da sua etapa, ou ficar na fila do outro usuário sem avançar por mais que o **Tempo limite na fila**, o Downtify passa para a próxima fonte de áudio.

Quando várias pessoas compartilham arquivos igualmente bons de uma música, a que tem o envio mais rápido é consultada primeiro.

### Álbuns inteiros de uma vez

Quando o slskd é a sua primeira fonte de áudio e um [artista monitorado](playlist-monitor.md) tem um lançamento com três ou mais músicas para baixar, o Downtify busca o álbum inteiro no Soulseek uma única vez. Ele escolhe a pasta que tem a maior parte (pelo menos metade das músicas que faltam, nas faixas da busca normal) e pega as músicas de lá. Isso exige bem menos buscas, e o álbum vem de uma pessoa em vez de uma dúzia.

Cada arquivo continua sendo verificado como qualquer outro. Uma música que essa pasta não tem, ou que não chega, vem de outro arquivo encontrado ou é buscada separadamente.

### A escada de qualidade

**Configurações → Downloads e arquivos → Qualidade do slskd** define quais arquivos do Soulseek o slskd pode escolher. Os arquivos são separados em faixas conforme o som. Cada número significa “soa como um MP3 com este bitrate”, e os outros formatos são convertidos por uma tabela embutida, então tudo é editado em termos de MP3. O grupo aparece sempre e vale assim que o slskd é ativado.

| Faixa | Soa como MP3 | Exemplos |
|-------|--------------|----------|
| **Sem perda** | — | FLAC, WAV, AIFF, APE, WavPack e ALAC (um `.m4a` acima de 500 kbps) |
| **Alta** | 300 kbps ou mais | MP3 320, AAC 320 |
| **Média** | 240–299 kbps | MP3 256, AAC 256, MP3 V0 (média de cerca de 245) |
| **Baixa** | 180–239 kbps | MP3 192–224, AAC 192 |
| **Fraca** | 96–179 kbps | MP3 96–160 |
| **Lixo** | abaixo de 96 kbps | Tudo que for menor |
| **Desconhecida** | sem bitrate informado | Arquivos cujo usuário não compartilha o bitrate |

Um arquivo de bitrate variável (VBR) passa o bitrate mínimo de uma faixa com 85 % dele, por isso o MP3 V0 conta como Média. MP3, M4A/AAC e OGG Vorbis contam 1:1; o Opus conta 1,6 vez (Opus 160 soa como MP3 256). Clique em **Editar por formato** para ver e alterar o bitrate mínimo de cada faixa nos kbps próprios de cada formato; uma célula em branco segue a lista de faixas.

A lista vai da melhor faixa para a pior:

- Marque uma faixa para aceitá-la. Uma faixa desmarcada nunca é usada. **Sem perda**, **Lixo** e **Desconhecida** vêm desligadas por padrão.
- Duas linhas dividem a lista, e você move cada uma com as setas. Acima de **Buscar mais a fundo antes de descer desta linha** fica a **Busca normal**: a faixa marcada mais alta é o alvo e a mais baixa acima da linha é o mínimo.
- Entre as duas linhas fica o **Último recurso**. Ele só é tentado depois que a busca normal não achou nada e, se **Buscar mais a fundo** estiver ligado, depois de buscar mais a fundo: a busca roda de novo com mais formas de escrever, e cada uma dessas buscas dura mais e aceita mais respostas.
- Em **YouTube (próxima fonte)** a música passa para a próxima fonte da [ordem das fontes](#audio-sources-and-fallback-order). As faixas abaixo desta linha são a **Reserva**: só rodam quando as fontes seguintes também não encontram a música. Um download do YouTube que falha depois de uma correspondência não volta ao slskd.
- Se o slskd for a única fonte, as faixas de reserva simplesmente vêm depois do último recurso.

A lista **Formatos** tem MP3, M4A, OGG, Opus e os formatos sem perda. Marque os que você aceita e defina a ordem com as setas (pelo menos um fica marcado): dentro de cada faixa, os formatos são tentados nessa ordem. Por padrão a faixa vem primeiro, então todos os formatos da melhor faixa são tentados antes da faixa seguinte. **Ponto de partida** preenche a escada inteira: **Com perda (recomendado)** ou **Sem perda primeiro** (Sem perda marcada, FLAC primeiro); mostra **Personalizado** assim que você muda algo. **Tentar o maior bitrate primeiro** escolhe o maior bitrate dentro de uma faixa e formato, em vez do nome de arquivo mais próximo.

A escada padrão é: Alta e Média, depois a linha **Buscar mais a fundo**, depois Baixa, depois a linha **YouTube**, depois Fraca, com os formatos MP3, M4A, OGG e Opus nessa ordem. A música é procurada em Alta e Média. Se não achar, o slskd busca mais a fundo e aceita Baixa. Depois a música vai para o YouTube, e Fraca só é usada se o YouTube também não a encontrar.

Cada etapa tem seu próprio limite de tempo, para que uma busca normal lenta não gaste o tempo das etapas seguintes:

| Etapa | Limite de tempo |
|-------|-----------------|
| **Busca normal** | 10 minutos por padrão, a partir do momento em que a música ganha uma vaga de download |
| **Buscar mais a fundo + último recurso** | 5 minutos por padrão |
| **Faixas de reserva** | 3 minutos por padrão; usa os resultados já encontrados, sem nova busca |

**Tempo limite na fila** e **Tentativas de candidatos** ficam no mesmo grupo. Um usuário que já manteve a música na fila numa etapa anterior é ignorado nas seguintes.

::: info Onde o YouTube fica nas faixas
A lista de faixas marca **O melhor do YouTube ≈ aqui**, entre Média e Baixa.

- **O que o YouTube baixa:** Opus a cerca de 130–160 kbps, que soa mais ou menos entre Média e Baixa.
- **Depois de converter para “MP3 320”:** continua soando Média/Baixa ou um pouco pior, e ocupa mais espaço.
- **Então:** um arquivo do Soulseek em Baixa ou abaixo não soa melhor que o do YouTube. O motivo para aceitá-lo é que é muito mais provável que seja a música certa. Coloque a linha do YouTube onde essa troca deixa de valer a pena para você.
:::

::: warning “Formatos a evitar” vale além disso
[Formatos a evitar](download-settings.md#formats-to-avoid) em **Configurações → Downloads e arquivos** vale para todos os downloads, inclusive os do slskd, além da lista de formatos. Um formato marcado na escada mas listado lá nunca é escolhido, e a linha dele mostra **Está em Formatos a evitar — o slskd vai ignorá-lo**. Se todos os formatos marcados forem evitados, o slskd nunca consegue escolher um arquivo. Olhe lá primeiro quando uma música que deveria estar no Soulseek não for encontrada. Caixas de som Sonos não tocam arquivos Opus de jeito nenhum; se você usa, evite o Opus lá. Um arquivo `.ogg` que se revela conter Opus também é descartado quando o Opus é evitado.
:::

Quando o slskd achou a música, mas só em faixas que você não marcou, o painel [Por que o slskd não foi usado](download-queue.md#why-slskd-wasnt-used) diz qual faixa ele viu (por exemplo `found only Poor`), para você saber qual marca mudar.

**Ao atualizar.** Suas configurações antigas (prioridade de formatos, bitrates mínimos, prioridade estrita de formatos, **Permitir só os formatos listados** e a regra para arquivos sem bitrate) são convertidas na atualização, então o slskd aceita os mesmos arquivos de antes. Um bitrate máximo que você tinha definido decide se **Sem perda** fica desligado. O que muda é a ordem de tentativa: a melhor faixa de qualidade vem primeiro. Se você tinha a **Prioridade estrita de formatos** ligada, todas as faixas do primeiro formato continuam sendo tentadas antes do formato seguinte (a lista mostra um aviso) até você escolher um **Ponto de partida**. Uma instalação nova começa com a escada padrão.

### Quando o slskd está fora da rede Soulseek

A página web do slskd pode estar no ar enquanto o slskd está desconectado da rede Soulseek: o servidor do Soulseek caiu, ou o slskd foi desconectado e não consegue entrar de novo. O slskd então recusa toda busca, e cada música seria baixada da próxima fonte (YouTube Music, YouTube…) — numa fila longa ou num lote de novos [monitoramentos de artistas](playlist-monitor.md), milhares de músicas.

Antes de buscar, o Downtify pergunta ao slskd se ele está conectado ao Soulseek. Se não estiver, a música vai direto para a próxima fonte, e o painel [Por que o slskd não foi usado](download-queue.md#why-slskd-wasnt-used) a conta como **O slskd estava fora da rede Soulseek**.

**Pausar os downloads quando o slskd cair** (Configurações → Fontes de áudio → slskd, `25` por padrão) interrompe essa sequência. Depois dessa quantidade de músicas seguidas que o slskd não conseguiu buscar (fora da rede, inacessível ou recusando buscas), o Downtify [pausa a fila de downloads](download-queue.md#pausing-and-resuming) e avisa os canais de [notificação](notifications.md). Músicas que o slskd buscou mas não encontrou não contam, e qualquer música que o slskd busque recomeça a contagem.

Enquanto a fila está pausada assim, o Downtify pergunta ao slskd a cada minuto e retoma a fila quando o slskd voltar a se conectar, com uma segunda mensagem. Se você mesmo apertar **Retomar downloads** (ou **Pausar downloads**), assume o controle: o Downtify para de esperar pelo slskd. Depois de reiniciar, a fila continua pausada até você retomá-la. `0` desativa.

### Limitar as buscas

O servidor do Soulseek pode bloquear por cerca de 30 minutos uma conta que busca demais. Uma música pode precisar de oito buscas ou mais, então muitos [artistas monitorados](playlist-monitor.md) novos de uma vez podem passar muito do que o servidor aceita.

**Buscas a cada 220 segundos** (Configurações → Fontes de áudio → slskd, `34` por padrão) é quantas buscas o Downtify inicia nesse tempo, somando todos os downloads, monitoramentos e tarefas de manutenção. Uma música acima do limite mostra **waiting to search** até chegar a sua vez; ela não vai para a próxima fonte, e a espera não conta no limite de tempo dela. Lotes grandes demoram mais assim. `0` desativa o limite. Buscas feitas no próprio slskd, ou por outro programa que o usa, não são contadas: diminua o número se houver alguma.

### Deixar os arquivos no lugar

Com **Deixar os arquivos do slskd no lugar** ligado (o padrão), o arquivo baixado fica na pasta do slskd: o Downtify grava nele ali mesmo os metadados, a capa e a letra e o registra na biblioteca com um caminho `slskd/…`. A Biblioteca, o player e os arquivos M3U usam esse caminho, e ele é servido por `/media/slskd/…`.

Desligue para copiar o arquivo ao lado dos seus outros downloads, seguindo o seu modelo de nome de arquivo e as configurações de [organização de arquivos](file-organization.md).
A transferência em si continua na pasta do slskd; [Armazenamento e uso](storage-usage.md#the-library-not-its-working-copies) conta essas cópias à parte da biblioteca, como *cópias de trabalho do slskd*, para você ver quanto espaço elas ocupam.

::: info
Os arquivos do slskd mantêm o formato original — não são transcodificados para o formato escolhido em Configurações.
:::

## Navidrome

### Configuração

1. Garanta que a pasta de música do Navidrome inclua a pasta de downloads do Downtify (e a pasta do slskd, se você deixar os arquivos do slskd no lugar). O Navidrome só consegue adicionar faixas a uma playlist depois de varrê-las.
2. Em **Configurações → Navidrome**, ative o Navidrome e informe a URL, o usuário e a senha dele.
3. Opcionalmente, adicione um usuário e uma senha de **admin**. O Downtify então pede ao Navidrome que varra a biblioteca antes de associar faixas novas, em vez de esperar a varredura agendada do próprio Navidrome.

### Testando a conexão

Pressione **Testar conexão** sob os campos para verificá-los antes de salvar — ele usa o que está digitado no formulário, salvo ou não, e não altera nada. Ele informa:

| Resultado | O que significa |
|--------|---------------|
| **Conectado ao navidrome 0.53.3.** | O endereço está certo e o usuário e a senha foram aceitos |
| **Esta conta pode iniciar varreduras da biblioteca.** | A conta usada para varreduras é admin. É o usuário admin que você preencheu, ou o normal quando você o deixou vazio |
| **Esta conta não pode iniciar varreduras da biblioteca.** | O Navidrome só deixa admins iniciarem uma varredura, e não avisa quando o Downtify tenta — as músicas novas simplesmente aparecem tarde. Preencha um usuário e uma senha de admin |
| **A conta de admin não é admin.** | O login de admin informado funciona, mas pertence a um usuário comum |
| **O Navidrome recusou o usuário ou a senha de admin.** | O login da conta de varredura está errado; o login principal é informado separadamente |
| **O Navidrome esconde onde estão os arquivos.** | O Navidrome responde com um caminho inventado (artista do álbum / álbum / número - título) a menos que *Report Real Path* esteja ativado para o player do Downtify, então as músicas só podem ser associadas pelo título e algumas ficam fora das playlists sem aviso. No Navidrome, abra **Players**, edite o que tem o nome de cliente do Downtify (`Downtify` por padrão) e ative **Report Real Path**. A verificação olha as primeiras músicas da biblioteca, então uma biblioteca vazia a pula |
| **O Navidrome recusou o usuário ou a senha.** | O servidor respondeu, mas não a este login |
| **Não foi possível alcançar … / não respondeu a tempo.** | Endereço ou porta errados, o servidor está fora do ar ou não é alcançável a partir do contêiner do Downtify |
| **Não parece ser o Navidrome.** | Algo respondeu, mas não a API Subsonic — muitas vezes uma porta errada, ou uma URL base faltando no endereço |
| **O certificado HTTPS não é confiável.** | Use `http://` na sua própria rede, ou um certificado de uma autoridade confiável; o Downtify não ignora a verificação de certificados |

Os direitos de varredura só são consultados — o teste nunca inicia uma varredura. Editar qualquer campo limpa o último resultado, e o botão fica desativado até o endereço, o usuário e a senha estarem preenchidos.

::: info Nada é enviado de volta à página
A resposta traz só o que foi encontrado — uma versão, um caminho, um status — nunca a sua senha nem a requisição que o Downtify fez.
:::

### Sincronização de playlists

O espelhamento é configurado por admins (Configurações → Navidrome); contas comuns não podem criar espelhos, embora os downloads delas sejam espelhados como os de qualquer outra pessoa quando a integração está ligada.

Com **Criar playlists no Navidrome** ligado, o Downtify cria (ou atualiza) uma playlist do Navidrome com o mesmo nome depois de:

- um download de playlist do Spotify terminar,
- uma varredura do [Monitor de playlists](playlist-monitor.md) adicionar faixas,
- faixas serem excluídas da Biblioteca, ou os [caminhos da biblioteca serem corrigidos](library-catalog.md#fix-library-paths).

As faixas são associadas às músicas do Navidrome primeiro pelo caminho, depois pelas tags. **Tornar públicas as playlists do Navidrome** controla a visibilidade da playlist no Navidrome.

::: warning Arquivos cujas tags não correspondem à playlist são excluídos
Quando uma playlist é atualizada (depois de exclusões, **Corrigir caminhos da biblioteca** ou **Baixar o que falta** numa playlist já completa), um arquivo da biblioteca registrado para uma faixa do Spotify é **excluído do disco** se o título/artista embutido claramente não corresponder àquela faixa — o Downtify o trata como um download errado. Tenha isso em mente se você edita tags à mão.
:::

### Quando uma música falta em uma playlist do Navidrome

Administradores podem abrir **Detalhes da música** pelo menu de uma música na Biblioteca. Ele mostra o que o Downtify salvou sobre o arquivo: onde ele está no servidor, as tags, a faixa do Spotify, qual fonte o baixou, em quantos monitoramentos está e o ID de música do Navidrome salvo. **Verificar no Navidrome agora** faz as mesmas buscas que a sincronização de playlists e lista as músicas oferecidas pelo Navidrome, com as verificações que cada uma passou (caminho, título, artista, duração) e como a correspondência foi feita, ou por que não houve. Se o Navidrome não encontrou nada, talvez ainda não tenha varrido a pasta; se todas as músicas falharem na verificação de caminho, veja *O Navidrome esconde onde estão os arquivos* acima.

### Capa da playlist

Nada a configurar: com [Salvar a capa da playlist](playlist-cover-art.md) ligado, o Navidrome pega o `.jpg` que o Downtify grava ao lado do M3U da playlist como uma **imagem auxiliar (sidecar)** — a forma dele de resolver a arte de playlists — desde que a pasta de música dele cubra esse arquivo. O Downtify não faz nenhuma chamada de API para isso.

## Downloads de playlists

A página **Biblioteca** lista as playlists do Spotify que você baixou pelo Downtify em **Downloads de playlists**. Expanda para ver, para cada playlist, quantas faixas estão na sua biblioteca em relação à lista atual de faixas do Spotify. A partir dali você pode:

- **Baixar o que falta** — enfileira só as faixas que ainda não estão na sua biblioteca.
- **Tocar** as faixas já baixadas.
- Expandir uma playlist para ver e baixar faixas ausentes individualmente.
- **Excluir** a playlist — veja abaixo.

### Excluindo uma playlist

Excluir uma playlist (por este painel, ou com **Excluir playlist** ao lado do filtro de playlists da Biblioteca) remove do disco toda faixa registrada nela — **inclusive faixas que outras playlists também contêm** — além do arquivo M3U e da [capa](playlist-cover-art.md) salva ao lado, e deixa de acompanhá-la. As outras playlists que compartilhavam essas faixas têm o M3U e a playlist do Navidrome reescritos em segundo plano.
