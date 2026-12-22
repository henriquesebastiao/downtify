---
icon: lucide/audio-waveform
---

# Soa parecido

O [AudioMuse-AI](https://github.com/NeptuneHub/AudioMuse-AI) é um servidor gratuito que você mesmo hospeda. Ele ouve cada música do seu servidor Navidrome, Jellyfin ou outro e descobre quais soam parecidas, não importa o que digam as tags de gênero. Conecte-o ao Downtify e o menu de cada música ganha **Soa parecido**: um mix das músicas da sua biblioteca mais próximas dela, para tocar ou salvar como playlist.

Ele só escolhe entre as músicas que você já tem. Para encontrar músicas que você ainda não tem, use [Similares](similar.md).

## Conectar o AudioMuse-AI

O AudioMuse-AI já precisa estar rodando e ter terminado a primeira análise da sua biblioteca.

1. Como administrador, abra **Configurações → Apps → AudioMuse-AI** no Downtify e ative **Usar o AudioMuse-AI**.
2. Em **URL do AudioMuse-AI**, informe o endereço em que o servidor do Downtify o alcança, como `http://audiomuse:8000`.
3. Em **Token de API**, informe o da configuração do AudioMuse-AI. Deixe vazio se o login estiver desativado lá.
4. Toque em **Testar conexão** e depois salve.

## Criar um mix

Abra o menu de uma música e escolha **Soa parecido**. O mix começa com essa música, seguida das outras, as mais próximas primeiro. Escolha **25**, **50** ou **100** músicas e toque o mix ou use **Salvar como playlist**. Um mix salvo é uma playlist comum: edite como quiser, ela não muda sozinha.

## Bom saber

- Qualquer pessoa conectada pode criar mixes, com as músicas que a conta dela pode ver.
- O AudioMuse-AI só conhece uma música nova depois da próxima análise. Até lá, o Downtify avisa que a música ainda não foi analisada.
- O Downtify encontra as músicas indicadas pelo AudioMuse-AI por artista e título. As que não estão na biblioteca do Downtify ficam de fora, então um mix pode ser menor do que o pedido.
- O Downtify envia o título e o artista de uma música ao seu próprio AudioMuse-AI e a mais nenhum lugar. Ele não inicia nem muda nada lá.

## API

Veja [`GET /api/library/sounds-like`](../api-reference.md#get-apilibrarysounds-like) na referência da API.
