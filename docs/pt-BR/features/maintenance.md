---
icon: lucide/activity
---

# Manutenção

Alguns trabalhos passam por todas as músicas da sua biblioteca: procurar letras que faltam, procurar arquivos quebrados, medir o volume. Em uma biblioteca grande eles podem usar muita memória, e em um servidor pequeno vários ao mesmo tempo podem usá-la toda. A página **Manutenção** reúne esses trabalhos em um só lugar e faz com que **esperem a vez**, para que o Downtify fique dentro da memória que você der a ele.

Só administradores veem a página (veja [Usuários e login](users.md#admins-and-users)). Ela fica na barra lateral, logo depois de **Fila**. A entrada mostra um número enquanto há trabalhos em andamento ou esperando. O botão **Melhorar biblioteca** da **Biblioteca** abre a página direto na seção **Melhorar biblioteca**.

## O que a página mostra

- **Memória**: quanta memória o Downtify está usando, o **orçamento** abaixo do qual ele tenta ficar e o limite do contêiner, quando há um. Aparece um aviso quando a memória está enchendo.
- **Limite de contêiner recomendado**: quanta memória dar ao contêiner. **Por quê?** mostra para que serve cada parte desse número. Depois que o Downtify se mede, aparece um número **Medido**, calculado a partir do maior uso que ele já viu.
- **Memória por tarefa**: quanta memória o Downtify usa parado, baixando, com todas as vagas de download ocupadas, durante verificações de monitoramentos e durante cada tarefa (veja [Memória por tarefa](#memory-by-task)).
- **Fila**: as tarefas grandes, uma de cada vez.
  - **Modo foco**: faz os downloads normais esperarem enquanto as tarefas trabalham. Veja [Modo foco](#focus-mode).
  - **Em andamento agora**: cada trabalho grande que está rodando, com o progresso e, quando já há dados suficientes, mais ou menos quanto falta. **Detalhes** abre a tela própria do trabalho, onde você pode pausá-lo ou pará-lo. Para os trabalhos que têm uma seção nesta página (**Melhorar biblioteca**, **Melhorar downloads do YouTube**, **Relatório de bitrate baixo**, **Doutor**, **Volume**, **Avaliações do Deezer** e **Imagens de artistas**), é a seção deles mais abaixo.
  - **Próxima**, depois as tarefas numeradas: as que esperam a vez, em ordem. **↑** e **↓** sobem ou descem uma tarefa, e **✕** a tira da fila. A ordem é salva, então continua igual depois de uma reinicialização.
  - **Pausar a fila**: a tarefa em andamento termina e depois nada novo começa até você tocar em **Retomar a fila**. Isso é separado de pausar os downloads.
  - **Retida: pouca memória**: a memória está cheia demais para a próxima tarefa começar. A fila continua sozinha quando a memória permitir.
- **Paradas por uma reinicialização**: tarefas que não conseguiram continuar sozinhas depois que o Downtify reiniciou. Onde a página consegue iniciar a tarefa sozinha, **Começar de novo** faz isso, do início. Senão, **Abrir** leva você à tela da tarefa ou, se ela tiver uma, à seção dela nesta página.
- **Iniciar um trabalho**: os trabalhos que não precisam de escolhas (a verificação de saúde do Doutor, procurar músicas quebradas, procurar formatos para converter, a análise de volume, as avaliações do Deezer com as opções salvas e a melhoria de nitidez das imagens de artistas). Trabalhos que precisam de escolhas, como a [melhoria da biblioteca](library-upgrade.md) e o [relatório de baixa taxa de bits](low-bitrate-report.md), têm, em vez disso, suas próprias seções nesta página: **Melhorar biblioteca**, **Melhorar downloads do YouTube** e **Relatório de bitrate baixo**. Um trabalho que já está em execução ou esperando mostra **Em execução** ou **Na fila** em vez de um botão.
- **Avaliações do Deezer**: dá estrelas às suas músicas no Navidrome conforme a popularidade no Deezer, com suas opções e o botão **Executar agora**. Antes ficava em **Configurações → Navidrome**; veja [Avaliações do Deezer](navidrome-ratings.md).
- **Doutor**: as verificações e reparos do [Doutor](doctor.md): a verificação de saúde, os formatos para converter, as músicas com defeito e os álbuns incompletos. Antes ficava em **Configurações → Doutor**. O cabeçalho diz quantos problemas a última verificação encontrou.
- **Volume**: mede o volume de cada música para a [Normalização de volume](playback-normalization.md) e mostra até onde chegou. O botão que liga a normalização continua em **Configurações → Geral**.
- **Imagens de artistas**: quando a melhoria diária das [imagens de artistas](artist-images.md) rodou pela última vez, um botão **Melhorar agora** e se fotos e banners de artistas são baixados. **Editar em Configurações** leva você a esses dois botões.
- **Assistente de IA**: liga e desliga o [assistente de IA](doctor.md#ai-helper) do Doutor e lista as sugestões dele. O cabeçalho diz **Em andamento** enquanto ele está ligado.
- **Recentes**: as últimas tarefas que terminaram, foram paradas, falharam, foram puladas ou foram paradas por uma reinicialização. Uma tarefa é **pulada** quando uma tarefa de que ela precisava falhou ou foi parada antes, por exemplo **Converter para MP3** depois de **Procurar formatos para converter**. A linha dela diz por quê.

A página se atualiza sozinha a cada poucos segundos, então está certa depois de recarregar ou em outro dispositivo. As seções da página se recolhem: clique no título de uma seção para abri-la ou fechá-la, e a página lembra quais estão abertas. Uma seção fechada ainda mostra até onde o trabalho dela chegou ou quantas músicas encontrou. As telas dos outros trabalhos continuam onde estavam; agora elas avisam quando um trabalho espera a vez. Na barra lateral, **Manutenção** tem uma setinha que abre a lista das suas seções, então cada uma fica a um clique (a lista também fica aberta enquanto você está na página). Um ponto marca uma seção com um trabalho em execução ou na fila. No celular e no tablet, uma fileira de chips no topo da página faz o mesmo.

## Quais trabalhos esperam na fila

Toda tarefa que verifica ou muda sua biblioteca inteira passa pela fila, de onde quer que você a inicie:

- a [atualização da biblioteca](library-upgrade.md), a varredura e a execução (letras, capas, tags e assim por diante);
- [Melhorar downloads do YouTube](youtube-upgrade.md);
- [Verificar de novo músicas sem cópia no slskd](youtube-upgrade.md#rechecking);
- toda tarefa do [Doctor](doctor.md), como a verificação de saúde, a busca por músicas quebradas, a conversão para MP3, as verificações do slskd e do Navidrome e a junção de duplicadas;
- a busca por [bitrate baixo](low-bitrate-report.md) e a troca de músicas por cópias melhores;
- a varredura de volume ([Normalização de volume](playback-normalization.md));
- [Avaliações do Deezer](navidrome-ratings.md);
- a melhoria de nitidez das [imagens de artistas](artist-images.md).

Só uma roda por vez. Se você iniciar uma enquanto outra roda, ela vai para o fim da fila, e a tela diz **Na fila: roda depois de** e a tarefa da frente. Ela começa sozinha quando chega a vez. Uma correção de uma só música, como [Substituir áudio](replace-audio.md), é curta, então vai para o começo da fila. As execuções agendadas (a atualização noturna do YouTube, as avaliações repetidas e a melhoria diária das imagens de artistas) vão para o fim da fila na hora certa, mesmo com a fila pausada. Nunca entram duas vezes. Retomar um trabalho pausado também é iniciá-lo: retomar a análise de volume, ou uma atualização da biblioteca cuja última etapa falhou, espera a vez do mesmo jeito. Pedir de novo a análise de volume ou as classificações por estrelas enquanto uma espera altera a que está esperando: vale a sua escolha mais recente.

Nada se perde: a fila é salva. Depois de uma reinicialização, ela continua sozinha, na mesma ordem, e a tarefa que estava rodando começa de novo primeiro. Quando uma tarefa falha ou é parada, a fila segue. Só as tarefas que precisavam dela são puladas.

Estas **não** esperam e nunca são seguradas:

- **Downloads e verificações de acompanhamento.** Uma tarefa esperando a vez nunca deixa um download mais lento nem o para, e **Pausar a fila** não pausa os downloads. Para fazer os downloads esperarem, ligue o [Modo foco](#focus-mode).
- **Backups e a verificação do Wanted.** Usam mais a rede do que a memória, e um backup nunca deveria esperar atrás de uma varredura longa. Enquanto rodam, o painel Fila mostra eles à parte, em **Também em andamento, fora da fila**.

Os trabalhos iniciados pelo agendamento também esperam durante o [Horário de silêncio](download-settings.md#quiet-hours), se você tiver definido um. A fila mostra até quando. Os que você inicia rodam mesmo assim.

## Modo foco

O **Modo foco**, no topo do painel **Fila**, dá preferência às tarefas de manutenção: os downloads normais esperam até a fila ficar vazia. Use quando quiser terminar uma tarefa grande mais cedo. Ele fica desligado até você ligar e continua ligado depois de um reinício. Nunca começa uma tarefa sozinho, mas ligar o modo retoma uma fila pausada.

Enquanto está ligado:

- **O que espera:** os downloads normais, as verificações de acompanhamento, os episódios de podcast e as músicas pedidas pelo [Aurral](aurral.md). Os downloads já em andamento terminam primeiro. Nada se perde: as músicas em espera continuam na [fila de downloads](download-queue.md), na mesma ordem.
- **O que continua:** as tarefas da fila, uma de cada vez, como sempre.
- **Quem recebe as vagas extras:** só as tarefas que baixam músicas. São elas [Melhorar downloads do YouTube](youtube-upgrade.md), **Substituir** no [Relatório de bitrate baixo](low-bitrate-report.md) e [Substituir áudio](replace-audio.md). Elas podem usar todas as vagas de download, [Downloads simultâneos](download-settings.md#parallel-downloads) e [Vagas para manutenção](download-settings.md#slots-for-maintenance) juntos. As outras tarefas rodam na velocidade normal, sem downloads competindo.

O foco desliga sozinho cerca de 15 segundos depois que a última tarefa termina. Os downloads então recomeçam, e uma [notificação](notifications.md) avisa você. Se você ligar com a fila vazia, ele espera a sua primeira tarefa. Ele também termina quando:

- você desliga o botão ou toca em **Pausar a fila**;
- um administrador toca em **Desligar o foco e retomar** na página **Fila** dos downloads. Os downloads então recomeçam, mesmo que você os tivesse pausado antes;
- uma tarefa fica pausada por 10 minutos, para os downloads não esperarem por ela para sempre.

Se os downloads já estavam pausados quando você ligou o foco:

- **Você os pausou:** as tarefas ainda podem baixar enquanto o foco está ligado. Depois, os downloads continuam pausados, como estavam.
- **O Downtify os pausou** (o disco está quase cheio, o slskd está fora da rede Soulseek ou o Doctor está verificando o slskd): essa pausa continua valendo, então as tarefas que baixam também esperam.
- **Havia uma melhoria da biblioteca em andamento:** pausar os downloads também a pausou, e o foco não a retoma. Toque você mesmo em **Continuar** nela; senão, o foco termina depois de 10 minutos.

## O orçamento de memória

O **orçamento** é a memória abaixo da qual o Downtify tenta ficar. Em **Memória**, na página, escolha:

- **Automático** (padrão): 85% do limite de memória do contêiner. Sem limite de contêiner, metade da memória da máquina; a página avisa que não achou limite e sugere definir um.
- **Definido à mão**: um número de GB, de 0,1 a 1024. Use quando o número automático não servir para a sua instalação. O número 0 significa automático.

O número mostrado como «usada» é a memória de que o contêiner realmente precisa, que é a que conta para ficar sem memória. Ele não inclui o cache que o seu sistema enche só de ler arquivos de música, e que é liberado quando a memória é necessária. Um painel que conta o cache, como o de um NAS, pode mostrar um número maior. Ele inclui os programas que o Downtify inicia (ffmpeg, yt-dlp, Deno), mesmo sem limite de contêiner.

O Downtify olha a memória a cada poucos segundos e a classifica em três níveis. As tarefas grandes desta página, a [fila de downloads](download-queue.md) e as [verificações de monitoramentos](playlist-monitor.md) seguem todos esses níveis:

| Nível   | Memória usada              | Tarefas grandes               | Downloads e verificações de monitoramentos                                                                                                   |
| ------- | -------------------------- | ----------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| Normal  | Abaixo de 70% do orçamento | Rodam uma depois da outra.    | Como definido nas Configurações.                                                                                                             |
| Cuidado | De 70% a 85%               | Uma por vez.                  | Metade dos [downloads paralelos](download-settings.md#parallel-downloads) ao mesmo tempo, e uma verificação de monitoramento em vez de duas. |
| Espera  | Acima de 85%               | Nenhuma começa; elas esperam. | Nenhum download novo, verificação de monitoramento ou verificação de arquivos de hora em hora começa.                                        |

Nada que já está rodando é parado: um nível só segura o que começaria em seguida, e tudo continua sozinho quando a memória baixa de novo. A página Fila avisa quando está esperando memória ou baixando mais devagar; nenhum dos dois conta como pausa.

Um pico curto não é tomado por uma subida. Um nível só conta depois que a memória ficou na marca dele por uns 10 segundos (algumas leituras seguidas), então um pico de um ou dois segundos que uma leitura pega por acaso não muda nada. A exceção é 95% do orçamento: ali a espera começa na primeira leitura, porque esperar poderia ser tarde demais.

Os níveis têm uma folga, para que os trabalhos não comecem e parem a cada poucos segundos perto de um limite. «Cuidado» só termina abaixo de 65%. «Retenção» só termina abaixo de 60% e nunca antes de 30 segundos depois de começar.

Quando uma espera começa, uma mensagem **Memory nearly full** vai para os seus canais de [notificação](notifications.md). Ela diz quanta memória o Downtify usou, o que estava rodando (por exemplo “downloading (all 6 slots busy) and running Doctor”) e quanta memória dar ao Downtify: um limite de contêiner de tantos GB, ou um orçamento maior se você definiu à mão. Se isso for mais do que o computador tem, sugere menos downloads paralelos. O mesmo conselho para o mesmo trabalho chega no máximo uma vez por dia. Na primeira vez que uma espera começa com tarefas grandes aguardando, outra mensagem **Memória** avisa que elas estão esperando.

Cada trabalho desta página também avisa esses canais quando começa, quanto já andou e quando termina ou falha: os trabalhos do Doctor, a melhoria da biblioteca, a medição de volume, a busca de bitrate baixo e as notas em estrelas (você escolhe os momentos de cada tarefa). A fila de trabalhos tem sua própria mensagem de **Manutenção**: um trabalho espera a vez, um trabalho na fila não conseguiu começar ou um reinício parou trabalhos (enviada um minuto depois de iniciar, sem os que voltaram sozinhos).

::: info Ainda não no meio de um trabalho
Por enquanto o orçamento decide quando os trabalhos **começam**. Um trabalho que já está rodando não é pausado no meio; cada trabalho aprenderá a fazer isso quando for mudado para trabalhar em lotes pequenos. Até lá, deixe folga ao definir o limite do contêiner (veja abaixo).
:::

## Memória por tarefa

O Downtify anota a memória dele a cada poucos segundos e guarda por tipo de trabalho, nas últimas 20 vezes de cada um, mesmo depois de reiniciar:

| Linha                               | Quando conta                                                             |
| ----------------------------------- | ------------------------------------------------------------------------ |
| Parado (nada rodando)               | Nenhum download, verificação de monitoramento ou tarefa grande rodando.  |
| Baixando                            | Pelo menos um download rodando.                                          |
| Todas as vagas de download ocupadas | Tantos downloads rodando quanto **Downloads paralelos** permite.         |
| Verificações de monitoramentos      | Pelo menos um monitoramento sendo verificado.                            |
| Cada tarefa grande                  | Enquanto essa tarefa roda (Doutor, melhoria da biblioteca, volume etc.). |

Para cada linha, a tabela mostra a **média**, o **pico comum** (a média do maior valor de cada vez, e quanto fica acima do parado), o **maior** já visto e em quantas **vezes** se baseia. Uma linha que está acontecendo agora mostra também o pico atual. Cada número é toda a memória do Downtify enquanto aquele trabalho rodava, incluindo os programas que ele inicia, então o que rodava ao mesmo tempo também conta.

Para dimensionar o contêiner, dê ao Downtify pelo menos o **maior** número, com folga. O número **Medido** abaixo do limite recomendado faz isso por você: o maior uso visto, mantido abaixo do nível Cuidado (70%) do orçamento automático (85% do limite), arredondado para cima em GB inteiros. Uma vez só conta se for vista em pelo menos duas leituras, então a tabela começa a encher alguns segundos depois que o Downtify inicia.

## O limite de contêiner recomendado

A página soma quatro partes e arredonda o total para cima, em GB inteiros:

| Parte                          | Tamanho                                                                            |
| ------------------------------ | ---------------------------------------------------------------------------------- |
| O próprio Downtify             | Cerca de 340 MB                                                                    |
| Sua biblioteca                 | Cerca de 12 MB a cada 1.000 músicas                                                |
| Downloads ao mesmo tempo       | Cerca de 60 MB por [download em paralelo](download-settings.md#parallel-downloads) |
| Espaço para um trabalho grande | Cerca de 840 MB                                                                    |

As vagas para downloads de manutenção (Configurações → Downloads) contam aqui como downloads simultâneos. Os tamanhos vêm de medições do Downtify em uma biblioteca de 70.000 músicas; o tamanho dos downloads é uma estimativa, porque esse teste não fez downloads. Por exemplo, 70.000 músicas e 8 downloads em paralelo dão 340 + 840 + 480 + 840 = 2.500 MB, então a página recomenda **3 GB**. Use como um bom ponto de partida, não como uma promessa: bibliotecas reais têm tags mais longas, capas maiores e mais duplicatas do que a biblioteca de teste.

## Definir um limite de memória para o contêiner

Sem limite, o Downtify pode usar toda a memória do servidor, e tudo o mais nele sofre. Com um limite, o Downtify enxerga quanto espaço tem e mantém os trabalhos dentro dele.

### Docker Compose

Adicione `mem_limit` ao serviço `downtify` do seu `docker-compose.yml` ([Docker Compose](../getting-started/docker-compose.md)) e rode `docker compose up -d` para aplicar:

```yaml
services:
  downtify:
    image: ghcr.io/henriquesebastiao/downtify:latest
    mem_limit: 3g
```

Com `docker run` simples, adicione `--memory`:

```bash
docker run -d --memory 3g -p 8000:8000 ghcr.io/henriquesebastiao/downtify:latest
```

### ZimaOS e outras telas de NAS

Abra o menu do app Downtify e escolha **Configurações** (em algumas versões, **Editar** ou **Configurar**). Encontre o limite de memória, geralmente um controle deslizante ou um campo em MB ou GB perto da configuração de CPU, ajuste para o tamanho recomendado e salve. O app reinicia com o novo limite. Os nomes mudam entre versões e marcas de NAS; qualquer campo que defina um limite de memória para o contêiner faz o mesmo que `mem_limit`.

Depois da reinicialização, abra a página Manutenção: ela deve mostrar o limite ao lado do orçamento, e o orçamento em **Automático** deve ser 85% dele.

## Bom saber

- Um trabalho não roda mais rápido porque você deu mais memória a ele; o orçamento só decide quantos rodam ao mesmo tempo e quando um novo pode começar.
- Uma melhoria da biblioteca pausada continua ocupando a vez dela até você retomá-la ou pará-la, então os outros trabalhos grandes esperam atrás.
- A busca e o player nunca esperam memória. Downloads e verificações de monitoramentos só rodam em menor número, ou esperam, enquanto a memória está alta (veja os níveis acima).
- Se a memória nunca puder ser lida no seu sistema (por exemplo, o Downtify roda fora de um contêiner no Windows), a página diz que não consegue ler o uso de memória e os trabalhos apenas se revezam, um de cada vez.
