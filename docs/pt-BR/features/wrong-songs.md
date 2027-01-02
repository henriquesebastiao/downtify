---
icon: lucide/search-check
---

# Músicas erradas

Às vezes um download do YouTube é o áudio errado: uma **versão limpa** com os palavrões cobertos por um bipe, um videoclipe com uma introdução longa, um remix, uma gravação ao vivo ou um cover. **Músicas erradas** encontra essas músicas entre as baixadas do YouTube e lista para você ouvir. Nada é substituído até você dizer.

Só administradores podem usar (veja [Usuários e login](users.md#admins-and-users)).

## Verificar

Abra **Manutenção → Músicas erradas** e toque em **Verificar downloads do YouTube**. Na primeira vez, uma mensagem curta explica o que a verificação faz antes de começar. A verificação espera sua vez na fila da [Manutenção](maintenance.md). Novos downloads do YouTube são verificados quando terminam.

Uma música entra na lista quando:

- **Versão limpa**: a música é explícita, mas o envio do YouTube Music não é.
- **O título do vídeo indica outra versão**: o título do YouTube diz _live_, _remix_, _cover_, _karaoke_, _sped up_ etc., e o título da própria música não.
- **Duração diferente**: o arquivo tem mais de 10 segundos e mais de 5 % a mais ou a menos que a música.
- **Parece outra gravação**: [Ouvir mais a fundo](#listen-deeper) encontrou uma gravação diferente.
- **Talvez limpa** (em cinza): um envio comum do YouTube não informa se é explícito, então uma música explícita do YouTube comum só é marcada como _talvez_.

Para músicas baixadas antes desta verificação existir, a marca de explícita e a duração vêm do Deezer.

## Decidir

Cada música mostra a capa, um player e os motivos. Toque em **Está correta** para mantê-la: ela não aparece de novo, a menos que o arquivo mude. Toque em **Está errada** para movê-la para **Para substituir**. **Desfazer** devolve uma música para **Para revisar**. Marcar uma música como errada também impede o Downtify de escolher de novo esse mesmo envio do YouTube para ela.

## Ouvir mais a fundo

**Ouvir mais a fundo** tira a impressão digital de cada música da lista e pergunta ao AcoustID qual gravação ela é. Precisa de uma chave de aplicativo do AcoustID ([Identificar músicas pelo som](acoustid.md)). Uma gravação diferente adiciona **Parece outra gravação**. A mesma gravação é só uma observação: uma versão limpa tem a mesma impressão digital da música, então continua na lista.

## Substituir

Em **Para substituir**, toque em **Substituir agora**, ou deixe as músicas ali para depois. Cada música é tentada primeiro no Soulseek, como faz o [Melhorar downloads do YouTube](youtube-upgrade.md), quando o [slskd](slskd-navidrome.md) e a [lixeira de músicas](music-trash.md) estão ligados. Sem uma boa cópia no Soulseek, o Downtify procura outro envio do YouTube, nunca o que você marcou como errado, e troca o áudio como faz o [Substituir áudio](replace-audio.md). A nova cópia é verificada de novo: se ainda parecer errada, volta para **Para revisar**.

Uma música que não pôde ser substituída fica em **Para substituir** com o motivo, e **Tentar de novo** tenta só ela. Enquanto os downloads do YouTube estão pausados porque os cookies estão desconectados ([Cookies do YouTube](youtube-cookies.md)), a etapa do YouTube espera.
