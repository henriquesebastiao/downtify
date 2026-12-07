---
icon: lucide/file-text
---

# Exportar diagnóstico

**Configurações → Sobre → Exportar diagnóstico** baixa um arquivo de texto que ajuda outra pessoa a descobrir o que deu errado: o mantenedor e outros usuários numa issue do GitHub, ou um chat com IA (ChatGPT, Claude, Gemini, …) a quem você pedir ajuda. Só administradores veem.

## O que tem no arquivo

- **Sistema**: as versões do Downtify, yt-dlp, Python e ffmpeg, o sistema operacional, se roda no Docker, uso e limite de memória, espaço livre em disco, há quanto tempo o Downtify está rodando e quantas músicas a biblioteca tem.
- **Recursos**: quais integrações estão ligadas (slskd, Navidrome, Deemix, AcoustID, notificações, …).
- **Configurações**: tudo da página de Configurações e as configurações de notificações.
- **Ambiente**: as variáveis de ambiente que o Downtify lê (`DOWNTIFY_*`, `POSTGRES_*`, `DATABASE_DIR`, `DOWNLOAD_DIR`, …).
- **Linhas recentes do log**: cerca do último 1 MB do log, as mais novas embaixo.

O arquivo se chama `downtify-diagnostics-<date>-<time>.txt`. O banco de dados, o histórico de reprodução, as contas, o `cookies.txt`, os backups e as músicas nunca entram nele.

## O que é removido

Senhas, chaves de API, tokens, links de webhook do Discord e outros, tokens de bot, cookies, assinaturas de links assinados e endereços de e-mail viram `<removed>`, tanto nas configurações quanto nas linhas do log. Um segredo que nunca foi definido continua vazio, para dar para ver se estava preenchido. O Downtify confere de três jeitos: pelo nome de cada configuração, pela cara dos segredos (`api_key=…`, `user:password@` num link, um endereço de e-mail) e pelos valores secretos que você salvou, onde quer que apareçam.

Endereços de servidores, nomes de usuário, caminhos de pastas e nomes de músicas, artistas e playlists ficam de propósito: muitas vezes são eles que explicam o problema. O arquivo é texto puro, então você pode apagar o que quiser antes de publicar. Leia antes de publicar em qualquer lugar público.

## O arquivo de log

O Downtify também grava o log em `logs/downtify.log` na pasta de dados (`/data/logs` no Docker), até dois arquivos de 5 MB, apagando primeiro o mais antigo, então as linhas de antes de um reinício ou travamento continuam lá. Ele segue `DOWNTIFY_LOG_LEVEL`. Se não der para gravar na pasta, o Downtify continua registrando só no terminal, e o arquivo diz que ainda não há log.

## Como usar

- **Issue no GitHub**: arraste o arquivo para a caixa de texto da issue e conte o que você fez e o que aconteceu.
- **Chat com IA**: anexe o arquivo (ou cole o texto), descreva o problema e pergunte o que está causando.

Veja também [Solução de problemas](../troubleshooting.md).
