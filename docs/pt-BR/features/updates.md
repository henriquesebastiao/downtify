---
icon: lucide/download
---

# Avisos de atualização

O Downtify consulta a própria [página de Releases no GitHub](https://github.com/henriquesebastiao/downtify/releases) uma vez por hora. Quando há uma versão mais nova, um aviso aparece no fim da barra lateral em todas as páginas — no celular, um ponto na aba **Mais** e uma linha no topo da sua folha — e em **Configurações → Sobre**:

> ✦ Atualização 3.0.1 disponível

Clique nele para abrir essa versão no GitHub.

## Novidades após uma atualização

Na primeira vez que o app web abre depois que o Downtify foi atualizado, uma janela **Novidades do Downtify 3.12.0** lista os destaques da versão, com um botão **Changelog completo** que abre a versão no GitHub e uma linha discreta para dar uma estrela ao repositório. **Entendi** (ou fechar a janela) a esconde até a próxima atualização. **Configurações → Sobre → Novidades** a abre de novo.

- Fica guardado por navegador: cada navegador (e cada pessoa conectada nele) a vê uma vez por atualização. Um navegador que nunca abriu o Downtify — uma instalação nova — não a vê.
- Os destaques vêm junto com o app, então a janela funciona sem internet; só os dois links vão para o GitHub. Uma versão sem destaques escritos mostra apenas o link para o changelog.
- Ela espera o login e não abre por cima do aviso para trocar a senha padrão.

## Como funciona

- Uma tarefa em segundo plano no backend (`downtify/core/update_check.py`) busca a versão mais recente na API do GitHub uma vez logo na inicialização e depois a cada hora. É do tipo "dispara e esquece": nada na interface espera por ela.
- A interface web lê o resultado em cache de `GET /api/check_update` (veja a [Referência da API](../api-reference.md)) uma vez por hora e mostra o aviso quando encontra uma versão mais nova.
- As versões são comparadas numericamente (`2.10.0` < `2.9.0` é falso, ao contrário de uma comparação simples de texto), e um prefixo `v` opcional na tag da release é ignorado.

## Se o GitHub estiver inacessível

Uma verificação que falha (host offline, limite de requisições do GitHub) é registrada no log e simplesmente repetida na próxima passagem horária — o resultado anterior, se houver, continua valendo até lá. A verificação nunca bloqueia nada do que o Downtify faz; não há erro visível para o usuário.

## Nada é baixado automaticamente

Isso apenas *avisa* que existe uma nova versão — o Downtify não se atualiza sozinho (só o yt-dlp consegue, veja abaixo). Para atualizar de fato, baixe a nova imagem e recrie o contêiner:

```bash
docker compose pull
docker compose up -d
```

## Atualizações do yt-dlp

O YouTube muda suas páginas a cada poucas semanas, e aí um [yt-dlp](https://github.com/yt-dlp/yt-dlp) antigo falha em todo download do YouTube até ser atualizado. Cada versão do Downtify traz o yt-dlp da sua época, então uma correção normalmente espera a próxima versão. **Configurações → Fontes de áudio → YouTube → yt-dlp** pode atualizá-lo nesse meio-tempo. Vem ligado; se você desligar, isso fica guardado.

Com **Atualizar o yt-dlp sozinho** ligado, uma vez por dia (e em até duas horas quando os downloads do YouTube continuam falhando) o Downtify:

1. pergunta ao [PyPI](https://pypi.org/project/yt-dlp/) pela versão mais nova do yt-dlp;
2. baixa o wheel dela e confere com o checksum SHA-256 que o PyPI publica;
3. descompacta só o pacote `yt_dlp` em `<data>/yt-dlp/<version>/` (nada é instalado na imagem e nenhum código de instalação roda);
4. testa num processo separado: ele precisa ler os formatos de áudio de um vídeo do YouTube, do jeito que um download começa (com seus cookies, se você enviou algum);
5. só o mantém se o teste passar, e o carrega na próxima vez que o Downtify iniciar.

Com **Reiniciar quando estiver tranquilo** ligado (o padrão), o Downtify depois reinicia sozinho assim que nada estiver baixando e nenhuma tarefa longa (Doctor, upgrade da biblioteca, avaliações, backup…) estiver rodando. Ele reinicia dentro do mesmo contêiner, como numa troca de porta em **Configurações → Servidor**. **Reiniciar agora** faz isso na hora.

Se algo der errado:

- Uma versão que falha no teste enquanto a que está em uso passa nunca é usada.
- Se as duas falharem, o YouTube pode estar inacessível ou querer cookies novos: nada muda e a próxima verificação tenta de novo.
- Uma cópia salva que não carrega quando o Downtify inicia é deixada de lado, e a versão anterior (ou a embutida) é usada no lugar.
- **Voltar para …** volta à versão anterior, e aquela versão mais nova não é instalada de novo. **Usar a versão embutida** volta ao yt-dlp que veio com a imagem e desliga a atualização. As duas valem a partir do próximo reinício.

Só a versão atual e a anterior ficam no disco. Uma atualização do Downtify traz um novo yt-dlp embutido; uma cópia salva mais antiga que ele não é usada.

### Quando os downloads do YouTube continuam falhando

Com a atualização ligada ou não, o Downtify acompanha os downloads do YouTube. Quando dez falham seguidos, em pelo menos três músicas diferentes, por motivos que não são de uma música só (removida, privada, bloqueada na região, com restrição de idade) nem da rede, o cartão **yt-dlp** mostra isso e a [notificação](notifications.md) **yt-dlp** avisa, com o yt-dlp em uso e o último erro. Com a atualização desligada, ela também avisa quando sai um yt-dlp mais novo. O primeiro download do YouTube que volta a funcionar envia "funcionando de novo".

Quando a maioria dessas falhas é a verificação de robôs do YouTube ("Sign in to confirm you're not a bot"), a mensagem chega como a notificação **Cookies do YouTube** e pede [cookies](youtube-cookies.md) novos.

### Reparo automático

Quando os downloads do YouTube continuam falhando, o Downtify não só avisa. Em poucos minutos ele tenta uma correção após a outra e para na primeira que passa no teste:

1. limpar o cache do yt-dlp (dados antigos do player ou do solucionador);
2. usar os clientes de player do próprio yt-dlp em vez da lista do Downtify, ou o contrário. Não precisa reiniciar, e **Usar os clientes do Downtify** desfaz;
3. a versão mais nova do yt-dlp, se for mais nova que a em uso;
4. a **versão nightly** mais nova: o yt-dlp publica ali as correções para o YouTube dias antes de uma versão estável. Assim que uma versão estável mais nova passa no teste, a verificação diária volta para ela;
5. um **Deno** mais novo, o programa com que o yt-dlp resolve as verificações JavaScript do YouTube, quando o yt-dlp pede um ou o teste mostra que elas não podem ser resolvidas. Ele vem do pacote `deno` do PyPI, é conferido pela soma de verificação e fica em `<data>/deno/`.

Os passos 1 e 2 rodam também com a atualização desligada; os passos 3 a 5 precisam de **Atualizar o yt-dlp sozinho**. **Reparar agora** no cartão do yt-dlp executa os mesmos passos na hora, e o cartão mostra o último reparo. A notificação **yt-dlp** diz o que resolveu ou o que foi tentado.

Cada yt-dlp novo também traz o solucionador exato (`yt-dlp-ejs`) que pede, e cada teste usa as configurações dos downloads reais (clientes de player, cookies, Deno), então uma versão que passa no teste também baixa.

Quando a correção é um yt-dlp novo enquanto o YouTube falha, o Downtify não espera a fila esvaziar: os downloads em andamento têm cinco minutos, depois ele reinicia e a fila continua de onde parou. Tarefas longas (Doctor, melhoria da biblioteca, backup…) ainda seguram o reinício.
