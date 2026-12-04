---
icon: lucide/youtube
---

# Melhorar downloads do YouTube

O YouTube e o YouTube Music entregam áudio de cerca de **128–160 kbps**. O Downtify o salva no formato que você escolheu, como MP3 320, mas o rótulo não devolve o que a fonte não tinha: o arquivo diz 320 kbps, o som continua em cerca de 128. Cópias reais de 320 kbps vêm do Soulseek (slskd).

**Melhorar downloads do YouTube** encontra essas músicas e substitui cada uma por uma cópia real do Soulseek, **automaticamente**. Todo arquivo substituído vai para a [lixeira de músicas](music-trash.md), então dá para desfazer. Quando uma música não pode ser melhorada, a página diz por quê e o que pode ajudar.

Só administradores podem usar (veja [Usuários e login](users.md#admins-and-users)). Precisa do [slskd](slskd-navidrome.md) e da [lixeira de músicas](music-trash.md).

## Como abrir

Na **Biblioteca**, abra **Melhorar biblioteca** e clique em **Abrir** em **Melhorar downloads do YouTube**.

Abrir a página não lê nem grava nada. Nada é substituído até você clicar em **Iniciar** (ou ligar **Continuar toda noite**).

## O que ele encontra

- **Músicas que o Downtify baixou do YouTube ou do YouTube Music.** O Downtify lembra de onde veio cada download.
- **Músicas com perdas mais antigas sem fonte conhecida** (baixadas antes de o Downtify registrar isso). Cada uma é verificada **uma vez**, ouvindo onde suas frequências altas param e como ela foi feita: uma conversão do YouTube, ou um corte perto de 16 kHz, entrega uma origem de baixa qualidade, diga o rótulo o que disser. Isso exige o FFmpeg no servidor; sem ele, só são melhoradas as músicas com fonte do YouTube conhecida.

Músicas do Soulseek, do Deemix ou de uma pasta de música ficam como estão, assim como arquivos sem perdas (FLAC). Uma música cujo som já é bom aparece em **Já estão boas** e não é verificada de novo.

## Como uma música é melhorada

Para cada música, o Downtify procura no Soulseek do mesmo jeito que o [Relatório de bitrate baixo](low-bitrate-report.md) e só aceita uma cópia **melhor que a qualidade real da música** (cerca de 128 kbps nas músicas do YouTube): primeiro um MP3 de 320 kbps, depois 256 kbps ou mais, depois outros formatos com perdas de 256 kbps ou mais. Cópias sem perdas não são usadas, e um formato em **Formatos a evitar** ([Configurações de download](download-settings.md)) nunca.

Quando a correspondência é clara, o Downtify baixa a cópia e a verifica: áudio legível, a música certa, mais ou menos a mesma duração, realmente melhor que a sua música, e **o próprio som dela não pode entregá-la como baixa qualidade também**. Uma cópia aprovada substitui a música exatamente como **Substituir** no Relatório de bitrate baixo: mesmas tags, capa e letras, cada playlist, curtida e nota passa para ela, e o arquivo antigo vai para a lixeira de músicas do administrador que clicou em **Iniciar**.

Quando o Downtify não tem certeza (uma correspondência que pode ser outra versão, ou uma cópia cujo som não dá para verificar com certeza), a música espera em **Para revisar**.

As músicas são feitas uma de cada vez, com uma pausa curta entre elas, para que os downloads mantenham suas vagas.

## Como executar

- **Iniciar** começa uma execução em segundo plano. Você pode sair da página; a execução continua e volta sozinha depois de um reinício.
- **Parar** para depois da música em andamento.
- **Continuar toda noite** trabalha em até 200 das músicas que faltam, toda noite às 3:00 (horário do servidor). Vem desligado.

Durante uma execução, a página mostra a música em andamento e, na primeira vez, quantas músicas sem fonte conhecida já foram verificadas. Os contadores mostram quantas músicas foram **Encontradas**, e quantas estão **Aguardando**, **Melhoradas**, **Não melhoradas** e **Para revisar**.

Se o slskd parar de responder, ou cair da rede Soulseek, a execução para e avisa; a música em andamento é tentada de novo na próxima vez. Nada roda no [Modo somente biblioteca](library-only.md).

## Quando uma música não pode ser melhorada

**Não melhoradas** agrupa as músicas por motivo. Cada motivo diz o que pode ajudar, muitas vezes uma configuração do slskd, e **Mostrar músicas** as lista. Uma música que falhou não é tentada de novo a cada execução: clique em **Tentar de novo** em um grupo, ou em **Tentar todas de novo**. Salvar as configurações do slskd também faz essas músicas serem tentadas de novo na próxima execução; nada começa sozinho.

| Motivo                                     | O que pode ajudar                                                                      |
| ------------------------------------------ | -------------------------------------------------------------------------------------- |
| **Ninguém compartilhava**                  | Tentar de novo mais tarde; um **Tempo limite total** maior dá mais tempo às buscas     |
| **Nenhuma cópia correspondia**             | Conferir as tags da música; nenhuma configuração muda isso                             |
| **Correspondência não próxima o bastante** | Tentar de novo mais tarde; nenhuma configuração muda isso                              |
| **Nenhuma cópia boa o bastante**           | Menos **Formatos a evitar**                                                            |
| **Nenhuma cópia melhor que a sua**         | Nada: **Tentar todas de novo** pula este                                               |
| **A busca não funcionou**                  | Tentar de novo; um **Tempo limite total** maior                                        |
| **Sem título ou artista**                  | Adicioná-los ao arquivo; **Tentar todas de novo** pula este                            |
| **O download não terminou**                | Tentar de novo mais tarde; um **Tempo limite total** ou **Tempo limite na fila** maior |
| **A cópia também era de baixa qualidade**  | Tentar de novo: outra cópia pode ser real                                              |
| **Você recusou a cópia**                   | **Tentar de novo** no grupo; **Tentar todas de novo** pula este                        |

**Tempo limite total** e **Tempo limite na fila** ficam em **Configurações → Fontes de áudio → Ajuste fino de qualidade e correspondência**; **Formatos a evitar**, em **Configurações → Downloads e arquivos**. Nos outros motivos (música ou duração errada na cópia, a lixeira de músicas recusando a música, um arquivo que não pôde ser gravado), a página diz o que fazer.

## Para revisar

Cada música em **Para revisar** mostra por que o Downtify não teve certeza e a cópia encontrada: qualidade, tamanho, o usuário que a compartilha e o quanto ela corresponde. **Aceitar** baixa a cópia se preciso, verifica e substitui a música (uma cópia cujo som mostra baixa qualidade ainda é recusada). **Recusar** mantém seu arquivo como está, e a música vai para **Não melhoradas** como **Você recusou a cópia**.

## Desfazer uma melhoria

**Melhoradas recentemente** lista as últimas músicas substituídas. Abra a **Lixeira** (**Abrir a lixeira**) e restaure o arquivo antigo; ele volta ao lado da cópia nova. Apague a cópia nova da Biblioteca se não a quiser.

## API

| Método | Caminho                                      | Descrição                                                                          |
| ------ | -------------------------------------------- | ---------------------------------------------------------------------------------- |
| `GET`  | `/api/library/youtube-upgrade`               | Contadores, motivos, se há uma execução, o interruptor noturno                     |
| `GET`  | `/api/library/youtube-upgrade/files`         | As músicas em um estado (`?status=failed`, `review`, …)                            |
| `POST` | `/api/library/youtube-upgrade/start`         | Iniciar uma execução (`409` quando o slskd ou a lixeira de músicas está desligado) |
| `POST` | `/api/library/youtube-upgrade/stop`          | Parar depois da música em andamento                                                |
| `POST` | `/api/library/youtube-upgrade/retry`         | Tentar de novo músicas que falharam (`{"reasons": [...]}` para alguns motivos)     |
| `POST` | `/api/library/youtube-upgrade/review/accept` | Aceitar a cópia de uma música (`{"file": ...}`)                                    |
| `POST` | `/api/library/youtube-upgrade/review/reject` | Recusar a cópia de uma música (`{"file": ...}`)                                    |
| `PUT`  | `/api/library/youtube-upgrade/nightly`       | Ligar ou desligar **Continuar toda noite** (`{"on": true}`)                        |
