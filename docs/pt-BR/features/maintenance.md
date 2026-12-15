---
icon: lucide/activity
---

# Manutenção

Alguns trabalhos passam por todas as músicas da sua biblioteca: procurar letras que faltam, procurar arquivos quebrados, medir o volume. Em uma biblioteca grande eles podem usar muita memória, e em um servidor pequeno vários ao mesmo tempo podem usá-la toda. A página **Manutenção** reúne esses trabalhos em um só lugar e faz com que **esperem a vez**, para que o Downtify fique dentro da memória que você der a ele.

Só administradores veem a página (veja [Usuários e login](users.md#admins-and-users)). Ela fica na barra lateral, logo depois de **Fila**. A entrada mostra um número enquanto há trabalhos em andamento ou esperando.

## O que a página mostra

- **Memória**: quanta memória o Downtify está usando, o **orçamento** abaixo do qual ele tenta ficar e o limite do contêiner, quando há um. Aparece um aviso quando a memória está enchendo.
- **Limite de contêiner recomendado**: quanta memória dar ao contêiner. **Por quê?** mostra para que serve cada parte desse número.
- **Em andamento agora**: cada trabalho grande que está rodando, com o progresso e, quando já há dados suficientes, mais ou menos quanto falta. **Detalhes** abre a tela própria do trabalho, onde você pode pausá-lo ou pará-lo.
- **Esperando na fila**: trabalhos prontos para começar que esperam a vez, em ordem. **Remover** tira um da fila.
- **Parados por uma reinicialização**: trabalhos que estavam rodando ou esperando quando o Downtify foi reiniciado. Onde a página pode iniciar o trabalho sozinha, **Começar de novo** faz isso, desde o início. Caso contrário, **Abrir** leva você à tela do trabalho.
- **Iniciar um trabalho**: os trabalhos que não precisam de escolhas (a verificação de saúde do Doutor, procurar músicas quebradas, procurar formatos para converter e a análise de volume). Trabalhos que precisam de escolhas, como a [melhoria da biblioteca](library-upgrade.md) e o [relatório de baixa taxa de bits](low-bitrate-report.md), abrem a própria tela.
- **Avaliações do Deezer**: dá estrelas às suas músicas no Navidrome conforme a popularidade no Deezer, com suas opções e o botão **Executar agora**. Antes ficava em **Configurações → Navidrome**; veja [Avaliações do Deezer](navidrome-ratings.md).
- **Recentes**: os últimos trabalhos que terminaram, pararam ou falharam.

A página se atualiza sozinha a cada poucos segundos, então está certa depois de recarregar ou em outro dispositivo. As telas desses trabalhos continuam onde estavam; agora elas avisam quando um trabalho espera a vez.

## Quais trabalhos esperam na fila

Estes trabalhos passam pela fila, de onde quer que você os inicie:

- a [melhoria da biblioteca](library-upgrade.md), sua análise e sua execução (letras, capas, tags etc.);
- do [Doutor](doctor.md): a verificação de saúde, procurar músicas quebradas, procurar formatos para converter e converter para MP3;
- a busca de [baixa taxa de bits](low-bitrate-report.md);
- a análise de volume ([Normalização de volume](playback-normalization.md));
- a verificação de capas de playlists e álbuns.

Se você iniciar um enquanto outro está ocupado, a tela mostra sua posição na fila e o trabalho começa sozinho quando chegar a vez. Nada se perde: a fila é salva e, depois de uma reinicialização, os trabalhos que esperavam aparecem em **Parados por uma reinicialização**. O Doutor faz uma verificação por vez: enquanto uma verificação do Doutor está rodando, iniciar outra é recusado com a mensagem «O Doutor está ocupado» em vez de esperar na fila; inicie de novo quando a atual terminar.

Estes **não** esperam e nunca são seguros:

- **Downloads e verificações de monitoramentos.** Um trabalho esperando memória nunca atrasa nem para um download.
- **Backups, avaliações por estrelas e a verificação do Wanted.** Eles usam mais a rede do que a memória, e um backup nunca deve esperar atrás de uma análise longa. As avaliações por estrelas e a verificação do Wanted aparecem em **Em andamento agora** enquanto rodam.
- **Trabalhos do Doutor que pausam a fila de downloads** (a análise do slskd e a limpeza). São curtos, e segurá-los deixaria seus downloads pausados.

## O orçamento de memória

O **orçamento** é a memória abaixo da qual o Downtify tenta ficar. Em **Memória**, na página, escolha:

- **Automático** (padrão): 85% do limite de memória do contêiner. Sem limite de contêiner, metade da memória da máquina; a página avisa que não achou limite e sugere definir um.
- **Definido à mão**: um número de GB, de 0,1 a 1024. Use quando o número automático não servir para a sua instalação. O número 0 significa automático.

O número mostrado como «usada» é a memória de que o contêiner realmente precisa, que é a que conta para ficar sem memória. Ele não inclui o cache que o seu sistema enche só de ler arquivos de música, e que é liberado quando a memória é necessária. Um painel que conta o cache, como o de um NAS, pode mostrar um número maior.

O Downtify olha a memória a cada poucos segundos e a classifica em três níveis:

| Nível    | Memória usada             | O que acontece                                                                                                        |
| -------- | ------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| Normal   | Menos de 70% do orçamento | Dois trabalhos grandes podem rodar ao mesmo tempo enquanto o uso estiver abaixo de 40% do orçamento; acima disso, um. |
| Cuidado  | De 70% a 85%              | Um trabalho grande por vez.                                                                                           |
| Retenção | Mais de 85%               | Nenhum trabalho grande começa. Eles esperam na fila.                                                                  |

Os níveis têm uma folga, para que os trabalhos não comecem e parem a cada poucos segundos perto de um limite. «Cuidado» só termina abaixo de 65%. «Retenção» só termina abaixo de 60% e nunca antes de 30 segundos depois de começar.

Na primeira vez que uma retenção começa com trabalhos esperando, uma mensagem de **Memória** vai para os seus canais de [notificações](notifications.md). Ela não se repete enquanto a retenção durar.

Cada trabalho desta página também avisa esses canais quando começa, quanto já andou e quando termina ou falha: os trabalhos do Doctor, a melhoria da biblioteca, a medição de volume, a busca de bitrate baixo e as notas em estrelas (você escolhe os momentos de cada tarefa). A fila de trabalhos tem sua própria mensagem de **Manutenção**: um trabalho espera a vez, um trabalho na fila não conseguiu começar ou um reinício parou trabalhos (enviada um minuto depois de iniciar, sem os que voltaram sozinhos).

::: info Ainda não no meio de um trabalho
Por enquanto o orçamento decide quando os trabalhos **começam**. Um trabalho que já está rodando não é pausado no meio; cada trabalho aprenderá a fazer isso quando for mudado para trabalhar em lotes pequenos. Até lá, deixe folga ao definir o limite do contêiner (veja abaixo).
:::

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
- A fila e os números de memória não atrasam downloads, busca nem o player.
- Se a memória nunca puder ser lida no seu sistema (por exemplo, o Downtify roda fora de um contêiner no Windows), a página diz que não consegue ler o uso de memória e os trabalhos apenas se revezam, um de cada vez.
