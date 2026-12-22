# Novidades

Cada versão começa com um resumo em português simples. É este texto que aparece
na janela "Atualização encontrada" e na página de download.

O formato segue o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e os números
das versões seguem o [Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [3.25.0] — 2026-12-22

- **Google Drive de primeira.** Às vezes um documento que tinha acabado de ser criado não ia para o Google Drive na primeira tentativa e só chegava depois de clicar em **Tentar enviar novamente**. Isso acontecia por tropeços rápidos: a autorização do Google sendo renovada bem na hora, a pasta do dia nova demais para o Google encontrar, a internet piscando ou o antivírus ainda olhando o arquivo. Agora o programa espera um instantinho e tenta de novo sozinho, sem parar os outros documentos e sem criar nada repetido.
- **Ícone novo.** O programa ganhou um ícone feito do zero, simples e com as cores do próprio programa: uma fichinha de receita com um coração. Ele fica nítido em todos os tamanhos e aparece na barra de tarefas, nas janelas, no instalador e no site. Com o programa aberto, ele acompanha o modo claro, o escuro e o de alto contraste.
- **Uma setinha só.** Todas as setas do programa (nos botões, na data, nas listas de escolha, nos links e nos menus) agora são o mesmo desenho, do mesmo tamanho. O que abre alguma coisa logo abaixo sempre tem a setinha para baixo.
- **Menus do próprio programa.** Em **Modelos de documento**, **Mais opções** e **+ Adicionar** abrem menus com letras boas de ler e as cores do programa, inclusive no modo escuro. Dá para usar as setas do teclado, Enter e Esc.
- **Visual mais calmo.** Os cartões ganharam uma borda suave embaixo, a lista de assuntos do **Como usar** ficou mais espaçosa, as abas do editor de modelos ficaram alinhadas e a barra de rolagem só aparece quando há mais para ver.
- **Cores sempre à vista.** Em **Aparência**, os quadradinhos de **Cor das letras** ficavam em branco quando o **Modelo Padrão** estava aberto. Agora aparecem sempre.
- **Minhas variáveis inteira em qualquer tela.** Com letras grandes ou numa janela pequena, o botão **Duplicar** aparecia pela metade e a lista de opções quase sumia. Agora os botões ficam inteiros, as opções sempre têm espaço e o resto da janela rola.
- **Mais leve e mais rápido.** O programa usa cerca de 40% menos memória, e os menus e o editor de modelos abrem mais depressa.
- **Peças internas atualizadas.** As peças de outros autores que vêm dentro do programa foram conferidas e quase todas estão na versão mais nova.
- O **Modelo Padrão** continua exatamente igual, e seus ajustes, códigos, histórico, cópias de segurança, modelos e variáveis continuam funcionando como antes.

## [3.24.0] — 2026-12-20

- **Vídeos longos lidos num instante.** Quando o programa precisa ouvir um vídeo comprido, separar as falas que importam agora leva menos de um segundo. Antes, num vídeo de uns 25 minutos, essa parte podia levar quase um minuto.
- **Nenhum botão cortado.** Com letras grandes ou numa tela pequena, os botões ficam sempre inteiros: **Buscar receitas**, **Criar documentos**, **Colar** (nos códigos de acesso), **Baixar as peças agora** e os botões de palavras do editor de modelos. Os textos ao lado, a saudação, os títulos das Configurações, as opções de tamanho das letras e as opções do editor de modelos passam para a linha de baixo em vez de ficarem pela metade.
- **Mais espaço para a receita aberta.** Numa tela pequena, enquanto você confere uma receita, o resumo da busca sai da frente (ele volta quando você clica em **Lista**) e o quadro de andamento fica numa linha só, com o botão **Pausar**. Assim, os botões **Buscar de novo**, **Abrir vídeo no YouTube** e **Digitar ou colar ingredientes** aparecem inteiros.
- **Esc fecha mais janelas.** A **Descrição completa do vídeo** e a **Prévia do documento** agora fecham com a tecla Esc, como as outras janelas.
- **Instaladores que dá para conferir.** Além da lista de conferência de cada versão, cada instalador agora vem com um registro assinado pelo próprio GitHub, mostrando que ele foi montado a partir do código público do programa.
- O **Modelo Padrão** continua exatamente igual, e seus ajustes, códigos, histórico, cópias de segurança, modelos e variáveis continuam funcionando como antes.

## [3.23.0] — 2026-12-20

- **A lista procurada sempre na mesma ordem.** Quando a descrição não tem os ingredientes, o programa procura no **comentário do próprio canal**, depois nas **legendas em português** e, só por último, **ouve o vídeo**. Ele para no primeiro lugar em que encontra a lista: se as legendas já trazem tudo, o áudio nem é baixado. Legendas em inglês, espanhol ou traduzidas automaticamente são deixadas de lado.
- **Você sabe de onde veio a lista.** Na revisão, o título em cima do texto mostra a origem: *Descrição do vídeo*, *Descrição e comentário do canal*, *Legendas do vídeo* ou *O que foi falado no vídeo*. Seja de onde vier, a lista recebe os mesmos cuidados (partes como *Massa:* e *Recheio:*, e os nomes sem medidas para *{ingredientes_linha}*).
- **Menos espera, menos gasto.** O comentário do canal é lido sozinho, sem mandar a descrição de novo, e cada etapa só acontece quando a anterior não achou nada.
- **Google Drive bem mais rápido.** No envio direto, até três documentos sobem ao mesmo tempo, e a pasta do dia é procurada uma vez só. Num teste com 8 documentos, o envio ficou cerca de quatro vezes mais rápido. O rodapé mostra o andamento (*"Enviando para o Google Drive (3 de 8)…"*), a pasta abre uma vez só e **Tentar enviar novamente** manda só o que faltou.
- **Sem cópias repetidas no Drive.** Um documento igual nunca vira *"Receita (2)"*. Se você criar de novo o documento de um vídeo, o envio anterior daquele mesmo vídeo vai para a lixeira do Google Drive (dá para recuperar por 30 dias). Arquivos que não foram enviados pelo programa nunca são mexidos.
- **Mais cores nos modelos.** A cor das letras agora é escolhida em quadradinhos, com o nome de cada cor (*Vinho*, *Azul-petróleo*, *Verde-floresta*, *Caramelo*…), todas fáceis de ler no papel branco. **Outra cor…** deixa escolher qualquer cor, e o programa avisa com calma se ela ficar clarinha demais.
- **Linha fina e parte duplicada.** **Linha fina depois desta parte** coloca um traço discreto embaixo de uma parte, no Word e no Google Docs. **Duplicar parte** faz uma cópia da parte logo abaixo, com a mesma aparência.
- **Palavras novas.** *Dia da semana* (`{dia_semana}`), *Mês* (`{mes}`), *Ano* (`{ano}`) e *Quantos ingredientes* (`{total_ingredientes}`), nos modelos e em **Minhas variáveis**.
- **Minhas variáveis mais práticas.** **Se ficar em branco, escrever** guarda um texto para quando a opção sai vazia, **Testar** mostra o que as próximas três receitas vão receber e **Duplicar** faz uma cópia da variável.
- **Mais espaço para os ingredientes.** Numa tela pequena (1024×768) ou com letras maiores, a receita em revisão ocupa a largura toda, a caixa dos ingredientes sempre mostra pelo menos cinco linhas e o botão **Entender o problema** nunca fica cortado.
- O **Modelo Padrão** continua exatamente igual, e os seus modelos e cópias de segurança antigos abrem como antes.

## [3.22.0] — 2026-12-20

- **Tudo com o mesmo jeitinho.** Botões, links, cantos arredondados e espaçamentos agora seguem o mesmo padrão em todas as janelas. Os links que levam a outra página ficaram todos iguais, com a setinha no fim, e o esquema do guia de boas-vindas ganhou cartões arredondados com números.
- **Botão vermelho só para o que não tem volta.** Quando uma pergunta envolve apagar algo, o botão dessa escolha agora aparece em vermelho, para não ser confundido com o botão de seguir em frente.
- **Avisos mais limpos.** Os avisos pequenos no canto de baixo não deixam mais uma faixa sobrando na tela quando somem.
- **Destaque suave no "Como funciona".** O contorno que mostra cada parte do editor de modelos agora tem cantos arredondados, como o resto do programa.
- **Letras grandes sem nada cortado.** Com letras maiores ou numa tela pequena, os botões do topo mostram só o ícone quando falta espaço, os textos das **Estatísticas** quebram a linha em vez de sumir, e o botão **Fechar** do "Como funciona" nunca fica pela metade.
- **Código guardado, mensagem certa.** Ao abrir as Configurações, um código de acesso já guardado não mostra mais "Conferindo…" sem conferir nada: o programa avisa que o código está guardado e oferece o botão **Testar**. No guia de boas-vindas, um código que já passou no teste continua marcado como funcionando.
- **Alto contraste mais legível.** Os textos de botões desativados ficaram mais fáceis de ler no modo de alto contraste, e todas as cores do programa passam por uma conferência automática de leitura.

## [3.21.0] — 2026-12-20

- **Palavras do dia a dia.** As "chaves" viraram **códigos de acesso**, e termos como *token*, *backup* e *upload* deram lugar a palavras que todo mundo usa. Quando um passo precisa falar de um botão em outro site, o programa mostra o nome exatamente como aparece por lá, como **Create API Key**, para você achar sem esforço.
- **Resolver ali mesmo.** As explicações de problema agora trazem o botão que resolve, sem precisar procurar nada nas Configurações. O Google Drive se desconectou? **Reconectar Google Drive agora** abre a página do Google e, depois que você entra, manda só os documentos que faltaram. Código recusado ou faltando? **Corrigir código agora** abre um espaço pequeno para colar o código novo, e a busca continua sozinha. A pasta dos documentos sumiu (um pen drive desconectado, por exemplo)? **Escolher pasta agora**. Documento aberto no Word? Feche e clique em **Tentar novamente**.
- **Códigos de acesso sem mistério.** No guia de boas-vindas, cada código ganhou uma página nova: o que ele é, o selo **100% gratuito** (sem cartão de crédito), passos numerados com o nome exato de cada botão no site, e um botão grande para abrir a página certa. Volte, clique em **Colar** e pronto: o programa confere sozinho e mostra **"Tudo certo! Código funcionando ✓"** em verde. Se vier um pedacinho a mais junto, ele fica só com o código; se você colar o código do outro serviço sem querer, ele avisa com calma.
- **Ajuda pertinho de onde você está.** Um **?** discreto ao lado dos títulos da lista, dos ingredientes, de **Minhas variáveis**, das **Estatísticas** e das Configurações explica aquela parte em poucas linhas, com um atalho para o tópico certo do **Como usar**.
- **"Como usar" renovado.** Os tópicos agora ficam numa lista ao lado, cada um com um resumo curto e passos em tópicos, e os nomes dos botões em destaque. Tem tudo o que o programa faz hoje: a lista no comentário do canal, a pausa do YouTube, *{ingredientes_linha}*, as suas variáveis, o envio direto ao Google Drive, reconectar com um clique e as cópias de segurança.
- **Site com primeiros passos.** A página do programa ganhou os **Primeiros passos** numerados e deixa claro que tudo é gratuito, sem anúncios e sem cartão de crédito.

## [3.20.1] — 2026-12-19

- **Ainda mais gentil com o YouTube.** Quando o YouTube pedia uma pausa, até duas receitas que já estavam esperando a vez ainda tentavam entrar logo depois. Agora, assim que a pausa chega, ninguém mais insiste naquela busca.
- **"Copiar detalhes" mais completo e mais discreto.** O motivo vindo dos comentários do canal (por exemplo, quando o vídeo não aceita comentários) não se perdia mais no caminho, e o texto copiado agora também deixa de fora o endereço da sua internet.
- **{ingredientes_linha} dentro das suas variáveis.** Se você usa *{ingredientes_linha}* dentro de uma das **Minhas variáveis**, o programa agora também pede à inteligência artificial os nomes sem as medidas, como já fazia quando a palavra estava direto no modelo.
- **A peça que ouve os vídeos nunca fica parada.** Se o relógio do computador já esteve adiantado algum dia, a peça que ouve os vídeos podia ficar meses sem se atualizar. Não fica mais.
- **Word mais tranquilo no Windows.** Ao salvar em PDF ou imprimir pelo Word, o programa agora solta o Word por completo antes de terminar, o que evita um fechamento inesperado raro.
- **Barra de título escura desde o primeiro instante.** Com o tema escuro, uma janela que demora para montar também aparece com a barra de cima já escura.
- **Por dentro, mais arrumado.** Partes que não eram mais usadas saíram, a conferência de tipos agora cobre também o que só roda no Windows e no Mac, e os textos de ajuda e o site foram revisados para mostrar tudo o que o programa faz hoje.

## [3.20.0] — 2026-12-19

- **Menos vezes o aviso "O YouTube bloqueou".** Investigamos a fundo e o aviso aparecia mais do que devia: um vídeo com restrição de idade, um vídeo que não entregou o áudio numa tentativa ou até um aviso sem importância eram confundidos com um bloqueio. Agora o programa só fala em pausa do YouTube quando o YouTube realmente pediu uma, e só quando a receita ficou mesmo sem lista. Se as legendas já trouxeram os ingredientes, não há aviso nenhum.
- **Com calma, um vídeo de cada vez.** As legendas e o áudio dos vídeos agora são pedidos ao YouTube um de cada vez, com uma pausa curtinha entre eles, mesmo numa lista grande. Assim o YouTube tem bem menos motivo para pedir uma pausa. Se ele pedir mesmo assim, o programa não insiste nos outros vídeos daquela busca.
- **Uma segunda chance quando faz sentido.** Quando o YouTube não entrega o áudio de primeira, o programa espera uns segundos e tenta mais uma vez. E, quando o YouTube muda alguma coisa por dentro, a peça que ouve os vídeos procura uma versão nova na hora, em vez de esperar dias.
- **A lista no comentário do canal.** Muita gente que grava receitas, principalmente vídeos curtos, escreve os ingredientes num comentário fixado em vez de na descrição. Agora, quando a descrição não tem a lista, o programa olha primeiro os comentários do próprio canal, antes das legendas e de ouvir o vídeo. Os comentários das outras pessoas são deixados de lado. O cartão avisa quando a lista veio de lá, para você conferir. Dá para desligar em **Configurações → Inteligência artificial**.
- **Sem janelas pulando no meio da busca.** Se o YouTube pedir uma pausa, o resumo mostra uma linha só, com o botão **O que aconteceu?**, mesmo que várias receitas tenham sido afetadas.
- **O que fazer, direto na receita.** Uma receita que ficou sem lista agora mostra três botões embaixo do aviso: **Tentar ouvir de novo**, **Abrir vídeo no YouTube** e **Digitar ou colar ingredientes**. Escreva ou cole a lista, clique em **Conferi e aprovo**, e o documento sai normalmente, no computador e no Google Drive.
- **Explicação mais clara e "Copiar detalhes".** A janela que explica a pausa do YouTube agora sugere esperar uns 30 minutos, desligar a VPN ou reiniciar o roteador do Wi-Fi. O botão **Copiar detalhes** copia o motivo exato para você mandar a quem ajuda, sem chaves, sem nomes de pastas e sem nada pessoal.
- **Barra de título escura no Windows.** Com o tema escuro, a barra de cima das janelas agora também fica escura, em vez de branca.

## [3.19.0] — 2026-12-10

- **Janelas que abrem na hora.** Clicar em **Configurações** e esperar quase um segundo sem nada acontecer? Não mais. O programa agora monta só a página que você está vendo, e as outras aparecem prontas quando você clica nelas. A janela de **Modelos** também abre bem mais rápido, principalmente quando ocupa a tela toda.
- **Nada mais pula na tela.** Todas as janelas agora são montadas fora da sua vista e só aparecem prontas, de uma vez, no tamanho certo. Vale também para a janela principal quando o programa abre, para as perguntas e avisos e para **Modelos** aberto na tela inteira: você não vê mais as partes se ajeitando.
- **"Como funciona" direto no lugar.** As explicações passo a passo do editor de modelos não piscam mais no canto da janela antes de ir para o lugar certo. Os avisos pequenos, na parte de baixo, também não.
- **Aumentar e diminuir com calma.** Ao colocar uma janela na tela inteira ou voltar ao tamanho normal, e ao abrir ou fechar uma receita, tudo muda de uma vez só.
- **Janelas no centro.** As janelas menores agora abrem sempre no meio da janela de onde vieram, sem sair da tela.

## [3.18.2] — 2026-12-10

- **Ingredientes alinhados em todas as partes.** Numa receita com partes, como *Massa* e *Recheio*, o Google Docs empurrava os marcadores da segunda parte para a direita. Agora cada ingrediente leva a sua própria marcação de alinhamento no documento, para todas as partes ficarem na mesma margem, tanto no Google Docs quanto no Word. Vale também para as listas numeradas. Um documento antigo ganha o alinhamento novo quando você clica em **Atualizar documento**.
- **Nenhum ingrediente fica para trás por causa de um link.** Se a descrição do vídeo tivesse um ingrediente com um link de loja na mesma linha, como *"2 xícaras de farinha"* seguido do link, essa linha podia ser pulada. Agora ela sempre é lida.
- **Sem aviso enganado sobre o Word.** Se a lista tivesse dois espaços seguidos ou um caractere invisível, o programa podia dizer *"Você mudou a lista no Word"* sem você ter mudado nada. Não diz mais.
- **Listas grandes ficam prontas mais cedo.** As inteligências artificiais agora dividem melhor o trabalho: quando uma está com fila, a outra, que está livre, escreve os nomes dos ingredientes em linha. Num teste com 8 receitas de verdade, a espera caiu de cerca de 2 minutos e meio para menos de 1 minuto e meio.
- **Chave nova, leitura nova.** Se a leitura do dia acabou e você colocou outra chave da Groq, o programa começa a usar a chave nova na hora. E, quando uma inteligência artificial chega ao limite do dia, as receitas que estavam esperando por ela passam logo para outra.
- **Textos ainda mais limpos.** Mais alguns tipos de espaços e marcas invisíveis, comuns nas descrições dos vídeos, agora também são retirados.

## [3.18.1] — 2026-12-05

- **Buscas mais rápidas, sem pausas toda hora.** A inteligência artificial que lê as receitas atende só uma certa quantidade de texto por minuto no plano gratuito. Antes, as receitas eram lidas todas juntas, gastavam essa quantidade em poucos segundos, e o aviso *"O serviço pediu uma pausa"* aparecia de novo e de novo. Agora cada receita espera a sua vez com calma (o cartão mostra *"Esperando a vez"*), o programa manda menos texto que não importa (links e hashtags da descrição ficam de fora), e uma lista de 8 receitas fica pronta em cerca de 40 segundos a 1 minuto, sem as pausas repetidas.
- **Quando acaba a leitura do dia, outra inteligência artificial continua.** O plano gratuito também tem um limite por dia para cada inteligência artificial. Quando uma delas chega ao limite, a outra continua a leitura na hora, em vez de deixar a receita esperando vários minutos.
- **Documentos limpinhos no Google Docs.** Às vezes os ingredientes vinham com caracteres invisíveis (espaços diferentes, marcas escondidas, acentos guardados em dois pedaços), e no Google Docs o cursor pulava ou as palavras ficavam estranhas. Agora o programa tira tudo o que não aparece, tanto ao ler a receita quanto ao criar o documento, e até listas salvas antes desta versão saem certinhas. Letras, acentos, frações como ½, pontuação, quebras de linha e emojis dos seus modelos continuam exatamente como estão.

## [3.18.0] — 2026-12-04

- **Site novo, mais bonito e mais fácil de ler.** A página do programa foi toda refeita: logo no começo, o botão certo para baixar no seu computador; depois, os três passos do dia a dia, os destaques do programa, os cartões de download para Windows, Mac e Linux e um resumo de como os seus dados ficam com você. Funciona bem no computador, no tablet e no celular, no modo claro e no escuro. Os avisos sobre o "O Windows protegeu o computador" e sobre o antivírus continuam lá, explicados com calma.
- **Mais firme por dentro.** O programa passou por uma grande arrumação: partes que não eram mais usadas foram retiradas, partes repetidas viraram uma só, e todo o código das janelas agora é conferido automaticamente a cada mudança. Para você, nada muda no jeito de usar: é só menos chance de algo dar errado.
- **Janelas ainda mais tranquilas.** Se uma janela for fechada bem no meio de uma mudança, o programa continua desenhando a tela normalmente, sem travar nada.
- **Explicações mais certinhas.** A página de privacidade agora diz com mais precisão quando as peças para ouvir os vídeos são atualizadas: no máximo a cada 3 dias, e só durante uma busca que precise delas.

## [3.17.0] — 2026-12-04

- **Ingredientes numa linha, só com os nomes.** A palavra mágica *{ingredientes_linha}* agora traz só o que vai na receita, sem as medidas: em vez de *"250 g de farinha de trigo, 150 ml de leite, 25 g de açúcar"*, fica *"farinha de trigo, leite, açúcar"*. Receitas em partes continuam separadas (*massa: farinha de trigo, leite; recheio: frango, requeijão*). A lista normal de ingredientes não muda e continua com todas as medidas. Quem escreve os nomes é uma inteligência artificial rápida, uma vez só por receita; se a internet falhar, o programa tira as medidas sozinho, e o documento sai do mesmo jeito. Dá para desligar em **Configurações → Inteligência artificial → Tirar medidas da lista de ingredientes em linha**, e a prévia dos modelos mostra na hora como fica.
- **Janelas que já abrem prontas.** **Modelos**, **Minhas variáveis** e **Configurações** agora aparecem de uma vez, já montadas, em vez de ir se ajeitando pedacinho por pedacinho na frente de você.
- **Trocar de parte sem tremer.** No editor de modelos, escolher outra parte na lista muda só o que precisa: a lista não é refeita a cada clique, e o resto da janela fica parado no lugar. No Windows, as mudanças de uma vez (trocar de parte, abrir outro modelo, mudar entre claro e escuro) aparecem numa pintura só.
- **Mais leve no dia a dia.** Salvar as Configurações sem mexer na aparência ficou instantâneo, trocar entre claro e escuro ficou mais rápido, e o programa não grava de novo no disco um dia que não mudou.
- **Mais segurança.** O programa usa uma versão nova da peça que mostra as imagens e as miniaturas, com várias correções de segurança. E o lugar onde o programa é publicado ficou mais protegido: as versões publicadas não podem ser trocadas nem apagadas, e cada instalador continua sendo montado e conferido automaticamente.

## [3.16.0] — 2026-12-04

- **Envio direto sem cópias repetidas.** No modo **Enviar direto pela internet**, os documentos vão só pela internet para o seu Google Drive. A pasta do Google Drive deste computador não é mais usada: as cópias ficam na pasta **Receitas**, em Documentos. Assim, nenhuma receita aparece duas vezes, e fazer o documento de novo não cria mais um *"Receita (2)"*: ele toma o lugar do anterior, que fica guardado à parte. Em **Configurações → Google Drive**, o quadro explica certinho para onde vão os documentos em cada modo.
- **Minhas variáveis com caixas que crescem.** Cada opção agora tem uma caixa de várias linhas, que quebra as palavras sozinha e cresce de 2 até 6 linhas conforme você escreve. **Enter** pula de linha dentro da opção, **Tab** vai para a próxima caixa e **Ctrl+Enter** acrescenta outra opção.
- **Os modelos levam as suas variáveis junto.** Um modelo salvo, enviado para alguém ou recebido leva as variáveis que usa, com as opções. Num computador novo, elas aparecem sozinhas. As suas nunca são trocadas: se o modelo recebido tiver outras palavras numa variável com o mesmo nome, o programa pergunta se você quer **Ficar com as minhas** ou **Usar as do modelo**.
- **Modelo Padrão novo.** O documento agora começa com o link e o canal, o nome da receita e *Como fazer…*, seguido de uma frase de abertura que muda de receita para receita (*"Para a receita de bolo de cenoura, você vai seguir direitinho o passo a passo, usando os seguintes ingredientes:"*) e dos ingredientes numa linha. Depois vêm a lista com marcadores, o modo de preparo, a divulgação e, no final, *"Receita escrita por"* com o seu nome, a data e a referência. As palavras dessa frase ficam em **Minhas variáveis**, para você mudar como quiser.
- **A data da receita.** *{data}* sempre mostra o dia escolhido na lista, mesmo quando você adianta as receitas de amanhã. Em **Estatísticas**, escolha **Contar pela: Data da receita** ou **Data em que criei**, e veja quantas receitas foram preparadas antes do dia delas.
- **Receitas em partes.** Quando a receita tem partes, como *Massa* e *Recheio*, cada parte fica separada, com o seu título e na ordem do vídeo. A lista e os ingredientes numa linha mostram as partes (*massa: 3 ovos, 2 xícaras de farinha; recheio: …*).
- **Nada pula ao passar o mouse.** No editor de modelos e em **Minhas variáveis**, a dica e o exemplo têm um espaço fixo: passar o mouse pelos botões não empurra mais o resto da janela.
- **Janelas mais leves.** Aumentar, diminuir e trocar de tela ficou mais rápido e sem rastros na tela: o programa só redesenha o que realmente mudou.

## [3.15.0] — 2026-12-04

- **Ingredientes numa linha.** Uma palavra mágica nova, *{ingredientes_linha}*, coloca os ingredientes numa frase só, separados por vírgula (*3 ovos, 2 xícaras de farinha, 1 colher de fermento*), para usar no meio de um texto. Ela nunca leva o aviso CONFERIR LISTA. Fica entre as palavras mágicas do editor de modelos e de *Minhas variáveis*.
- **Tentar enviar novamente.** Se algum documento não for para o Google Drive, o quadro de resumo e a própria receita mostram **Tentar enviar novamente**. Só os documentos que faltaram vão de novo: nada é buscado outra vez e nenhum arquivo novo é criado no computador. Também fica em **Mais opções**.
- **Minhas variáveis, mais fácil.** A janela abre maior, sem nada cortado, e pode ser aumentada. Cada opção tem a sua própria caixa (**+ Adicionar opção** e **Tirar**), as palavras mágicas e as suas outras variáveis ficam ao lado para colocar com um clique, e um exemplo mostra na hora como a opção fica.
- **Modelos com mais calma.** Um selo no alto mostra **Salvando…** e depois **Alterações salvas ✓**. Dá para dar um nome seu a cada parte (dois cliques nela ou **Renomear parte…**), sem mudar o documento. A janela pode ser maximizada e abre de novo do tamanho em que você deixou.
- **Mais opções, bem mais legível.** O botão **Mais opções** abre um painel organizado em grupos (esta receita, a lista do dia, documentos e Google Drive, dias e receitas, ajuda), com letras bem escuras, espaço entre as linhas e destaque sob o mouse, no modo claro, no escuro e no alto contraste.
- **Botões apagados sem manchas.** Enquanto o programa trabalha, os botões que esperam ficam simplesmente mais claros, sem aquele desenho cinza "em relevo" do Windows.
- **Configurações arrumadas.** Os textos agora quebram a linha no lugar certo (nada some na beirada), cada grupo tem um título com uma linha separando do próximo, e a Rotina ficou dividida em *Como trabalhar*, *Avisos* e *Cópia de segurança*. A janela abre maior e pode ser aumentada.
- **Listas mais limpas.** A leitura dos ingredientes agora deixa de fora emojis, comentários e marcas que vêm junto na mesma linha da descrição, sem repetir nem mudar quantidades.

## [3.14.1] — 2026-12-04

- **Menos alarmes do antivírus no Windows.** O programa e o instalador foram revisados para não parecer, aos olhos do antivírus, com aquilo que eles não são:
  - a parte que dá a partida no programa agora é feita aqui mesmo, a partir do código aberto, e não é mais a peça pronta que milhares de outros programas usam;
  - na atualização, a janela de instalação aparece normalmente, já pronta: é só clicar em **Instalar**, e o programa abre de novo sozinho;
  - para salvar em PDF e imprimir, o programa conversa direto com o Word, sem abrir nenhum outro programa por trás;
  - as peças para ouvir os vídeos só são baixadas ou atualizadas durante uma busca que você começou, nunca sozinhas ao abrir o programa, e ficam numa pasta própria deste computador.
- **Variáveis dentro de variáveis.** Uma opção de *Minhas variáveis* agora pode usar as suas outras variáveis, como *"Olá! {saudacao} Hoje tem {receita}."*. Até quatro níveis, sem risco: se duas variáveis usarem uma à outra, aquele pedacinho fica em branco e a janela de *Minhas variáveis* avisa com calma.

## [3.14.0] — 2026-12-04

- **Abrir a pasta quando os documentos ficarem prontos.** Uma opção nova em **Configurações → Rotina**: assim que os documentos novos ficam prontos, o programa abre a pasta das receitas. Com o Google Drive, ela abre no navegador; sem ele (ou sem internet), abre a pasta aqui no computador. Quando muitos documentos ficam prontos juntos, ou você aprova várias receitas seguidas, a pasta abre uma vez só. A opção começa desligada; na primeira vez que os documentos ficarem prontos, o programa pergunta uma vez: **Sim, sempre**, **Sim, só desta vez** ou **Não, obrigado**.
- **Buscar receitas sem tropeço.** Um link de playlist que ficou na caixa não impede mais o botão **Buscar receitas**: as receitas da lista são buscadas normalmente, e o link continua lá para você conferir.
- **Letras pequenas nos modelos.** Marcas como *{minusculas}* escritas sem acento não aparecem mais como "errinho" no editor de modelos, e não dá para criar uma variável com esse nome (ele já serve para mudar as letras).
- **A janela de impressão na frente.** No Windows, a janela de impressão do Word aparece na frente, e não escondida atrás do programa.
- **Sem travar com o Google Drive desligado.** **Abrir a de antes** e a pasta das receitas procuram os arquivos sem prender a tela, mesmo quando o Google Drive demora para responder.
- **Passou da meia-noite.** Conferimos de novo: se você escolheu outro dia (amanhã, por exemplo, para adiantar as receitas), o programa nunca muda o dia sozinho. Só quem está em *Hoje* passa para o dia novo.

## [3.13.0] — 2026-12-04

- **Imprimir do seu jeito.** No Windows, **Imprimir** abre a janela de impressão do próprio Word, onde você escolhe a impressora e quantas cópias; no Mac e no Linux, o programa mostra uma janelinha com as suas impressoras e o número de cópias.
- **A prévia mostra as palavras de verdade.** Numa receita que já virou documento, a prévia mostra exatamente as opções das suas variáveis que foram para aquele documento. Nas outras, ela avisa que é só um exemplo.
- **Palavras mágicas dentro das suas variáveis.** Uma opção como *"Hoje tem {receita}!"* agora sai com o nome da receita, e não mais com *{receita}* escrito no documento. Vale também para *{canal}*, *{autor}*, *{data}*, *{link}* e as outras.
- **Nomes conferidos no modelo.** No editor de modelos, as suas variáveis ficam coloridas como as palavras mágicas. Um nome que não é variável (um errinho de digitação, por exemplo) fica marcado, e o aviso embaixo sugere o nome certo: *"Você quis dizer {intro}?"*.
- **Renomear uma variável com o modelo aberto.** O nome novo aparece na hora no modelo aberto e fica guardado. Antes, o nome antigo podia voltar, e aquela linha sumia dos documentos.
- **Uma escolha para todas as repetidas.** Quando várias receitas da lista já viraram documento antes, o aviso pergunta uma vez só: **Tirar da lista**, **Fazer todas de novo hoje** ou decidir uma por uma. Também fica em **⋯ → Receitas que você já fez…**.
- **Receita esperando em outro dia.** Se o link colado já está na lista de outro dia, ainda sem documento, dá para **Trazer para hoje**: ela vem com o que já foi encontrado, sem buscar de novo, e sai da lista daquele dia. Ou **Deixar nas duas listas**.
- **Links que antes se perdiam.** Links de e-mail "embrulhados" (do Gmail, do Outlook e do próprio YouTube) agora funcionam. Um link de playlist, de canal ou de trecho fica na caixa com um aviso calmo, em vez de sumir.
- **Cópia de segurança arrumada.** As suas receitas prontas já ficam no Google Drive, então a cópia guarda o que só existe aqui no programa: modelos, variáveis e configurações, com uma lista leve dos dias para *"Você já fez esta receita"* e as Estatísticas funcionarem num computador novo. Ela fica numa pasta separada, **_Backup Esquematizador**, dentro do Google Drive (ou aqui no computador, se você não usa o Drive). A pasta das suas receitas fica limpinha, e as cópias que estavam junto dos documentos vão para o lugar novo sozinhas. Em **Configurações → Rotina** aparece *"Última cópia: 04/12 ✓"*, com **Fazer uma cópia agora** e **Abrir pasta das cópias**. Se a cópia da semana não der certo, o programa avisa uma vez só, sem ficar lembrando a cada abertura.
- **Passou da meia-noite, de verdade.** Com o programa aberto de um dia para o outro, o dia novo começa mesmo com uma receita selecionada. Só uma correção ainda não salva segura o dia.
- **Mais firme no dia a dia.** As chaves não se perdem se o Windows demorar para abrir a sua conta um dia; um documento que não pôde ser criado não gasta uma opção das suas variáveis; o PDF pelo LibreOffice funciona mesmo com o LibreOffice aberto; e, ao trazer uma cópia de volta, o aviso só pede as chaves quando elas estão faltando.
- **Mais leve.** O programa abre um pouco mais rápido e usa menos memória, e trazer de volta uma cópia de muitos anos não pesa no computador.

## [3.12.0] — 2026-12-03

- **Minhas variáveis.** Agora você pode criar palavras suas para os modelos, como *{intro}* ou *{despedida}*. Com várias opções, o programa escolhe uma para cada receita (sem repetir em seguida, totalmente ao acaso ou em ordem, você escolhe); com uma opção só, ela aparece sempre igual, como uma assinatura. Elas ficam em **Minhas variáveis…**, ao lado das palavras mágicas, e o botão **Sortear outro exemplo** mostra na prévia como pode ficar. Os seus modelos de antes e o Modelo Padrão continuam exatamente iguais.
- **"Você já fez esta receita".** Se um vídeo já virou documento num outro dia, o cartão avisa a data. Dá para **Abrir a de antes** (no computador, no Google Drive ou na pasta dela) ou **Fazer de novo hoje**. O documento de antes nunca é trocado nem apagado.
- **Aprovar todas as prontas.** Em **⋯ → Aprovar todas as prontas…**, o programa mostra quais receitas tiveram a lista encontrada direitinho e pergunta uma vez só. As que precisam de uma olhadinha continuam esperando por você.
- **Desfazer a aprovação.** Clicou em **Conferi e aprovo** sem querer? É só tocar em **Desfazer** no aviso, enquanto o documento ainda não foi criado.
- **Cópia de segurança toda semana.** O programa guarda uma cópia dos seus dias, modelos, variáveis e configurações (as chaves não vão junto) na pasta do Google Drive, junto dos documentos ou na pasta que você escolher, e fica com as 4 mais novas. Num computador novo, **Trazer minhas coisas de volta** (no guia de boas-vindas ou em **Configurações → Rotina**) traz tudo sem apagar nada.
- **Imprimir.** Um botão **Imprimir** ao lado de **Abrir documento**.
- **Terminei!** Se a busca acabar enquanto você está em outro programa, o ícone do Esquematizador pisca na barra de tarefas (ou pula no Dock, no Mac).
- **Quanto falta.** Enquanto busca, o quadro mostra uma estimativa calma: *"faltam uns 2 minutos"*.
- **A janela do seu jeito.** O programa abre no tamanho e no lugar em que você deixou, sempre inteiro na tela.
- **Passou da meia-noite?** Com o programa aberto de um dia para o outro, as receitas novas vão para o dia certo, e um aviso conta que as de ontem continuam guardadas em ontem.
- **Procurar mais rápido.** A busca de receitas antigas e as Estatísticas continuam rápidas mesmo depois de anos de uso, e a caixa de busca dá uma dica: *Ex.: frango, chocolate*.
- **Mais firme no dia a dia.** As chaves ficam guardadas de um jeito que só a sua conta do Windows consegue ler; um PDF que demora demais não deixa o Word aberto escondido; cancelar a instalação de uma atualização só volta para a versão de antes, com calma; quando o serviço pede uma pausa, as receitas esperam sem atropelar umas às outras; e o programa explica o que fazer quando o Mac ou o Linux não deixam atualizar naquela pasta.

## [3.11.0] — 2026-12-01

- **Atualizar sem susto com o antivírus.** A atualização agora usa o jeito de sempre do Windows: o programa baixa a versão nova, confere se ela chegou perfeita e abre o instalador, numa janelinha de instalação que fecha o programa, atualiza e abre de novo. Nada de comandos escondidos, que alguns antivírus estranhavam. Se algo der errado no meio, a versão de antes volta e explica o que aconteceu.
- **Um Modelo Padrão novo.** Os documentos agora saem com letra Calibri, títulos em azul-escuro (*Como fazer…*, *Ingredientes da receita de…*, *Modo de preparo*), os ingredientes numa lista com marcadores e, no final, *"Receita escrita por"* com o seu nome. Os modelos que você criou continuam exatamente como estão, e os documentos que já existem não mudam.
- **Partes novas combinando.** Ao adicionar uma parte num modelo, ela já vem com a mesma letra do resto do modelo.
- **Guias em dia.** O guia Como usar, o passo a passo dos modelos, o manual e o site agora dizem certinho que o seu nome fica em **Configurações → Aparência**, como funciona o Modelo Padrão e como a atualização acontece.
- **Salvar em PDF mais discreto.** O programa pede o PDF ao Word de um jeito mais simples e transparente, que os antivírus não estranham.

## [3.10.0] — 2026-12-01

- **Rolar a lista ficou leve no Windows.** A lista de receitas e os guias não parecem mais estar se desenhando aos pouquinhos: cada volta da rodinha do mouse anda três linhas, como nos outros programas, e a tela é desenhada de uma vez só, também com zoom de 125% e 150%.
- **Sem tremidas.** O quadro de resumo, as páginas das Configurações e os passos do guia de boas-vindas agora aparecem direto, sem deslizar (era isso que fazia a tela tremer no Windows). O guia de boas-vindas também passa de um passo para o outro na hora.
- **O ícone do programa em todas as janelas.** A janela principal e todas as outras janelas mostram o ícone das receitas na barra de título e na barra de tarefas do Windows.
- **Quando o serviço pede uma pausa, o programa espera.** Antes, as receitas que pegavam esse momento eram puladas. Agora o cartão mostra *"O serviço pediu uma pausa: aguardando para continuar esta receita…"*, o programa espera o tempo pedido e tenta de novo até dar certo. Dá para pausar ou fechar a qualquer momento. Só se a espera passar de uns nove minutos a receita fica para você tentar depois.
- **Limpar lista volta para o começo na hora.** Às vezes a tela ficava parada numa lista vazia. Agora ela volta sempre para a tela de boas-vindas, e **Desfazer** traz as receitas de volta.

## [3.9.1] — 2026-12-01

- **Um nome só.** O seu nome agora fica num lugar só, em **Configurações → Aparência** (e no guia de boas-vindas). Ele vai no final de cada receita, como quem a escreveu, e o primeiro nome aparece na saudação da tela inicial.
- **O nome é obrigatório.** Como ele assina todas as receitas, o programa não deixa salvar com o nome em branco e explica o porquê. Se o nome estiver faltando, o programa pede antes de criar os documentos, e nenhuma receita sai sem autora.
- Pequenos ajustes nos textos do manual e do site.

## [3.9.0] — 2026-12-01

- **Mais suave em tudo.** As janelas aparecem com um leve esmaecer, o cartão da receita se destaca quando o mouse passa por cima, o quadro de resumo se abre devagarinho e as páginas das Configurações e do guia de boas-vindas deslizam para o lugar. Tudo continua rápido, e **Menos animação** deixa tudo parado.
- **Enquanto o programa trabalha.** A rodinha de *Buscando receitas* ficou mais leve, e a barra mostra um brilho andando até a primeira receita ficar pronta.
- **Letras nítidas com zoom no Windows.** Em telas com 125% ou 150% de zoom, o programa fica nítido, sem aquele aspecto borrado.
- **Documento aberto no Word.** Se você pedir **Atualizar documento** com o arquivo aberto no Word, o programa explica com calma o que fazer (fechar o documento e tentar de novo). Nada se perde.
- **Mais firme no dia a dia.** Quando o antivírus ou o Google Drive seguram um arquivo por um instante, o programa espera e tenta de novo; downloads tentam outra vez sozinhos se a internet piscar; depois de uma pergunta, a janela certa volta para a frente; e as Estatísticas abrem sem travar a tela.
- **Arrumado por dentro.** O programa foi revisado de ponta a ponta e reorganizado para ficar mais fácil de cuidar e melhorar. Por fora, tudo continua no mesmo lugar.

## [3.8.0] — 2026-12-01

- **Do seu jeito.** Conte como gostaria de ser chamada (no guia de boas-vindas ou em **Configurações → Aparência**) e a tela inicial cumprimenta você pelo nome: *"Boa noite, Ana!"*.
- **Ouvir os vídeos: uma pergunta, uma vez só.** A primeira vez que um vídeo vier sem a lista, o programa pergunta se pode usar a transcrição automática. Se você disser que sim, ele ouve na hora esses vídeos e nunca mais pergunta.
- **Abrir pasta das receitas.** Um botão leva direto aos documentos: no Google Drive, pelo navegador, quando você usa o Drive, ou na pasta do computador.
- **Tudo arredondado e combinando.** Caixinhas de marcar, opções, listas de escolha, barras de rolagem e abas ficaram redondinhas e mais fáceis de ver, no modo claro e no escuro. A opção escolhida agora aparece com uma bolinha bem visível.
- **Novo guia: mudar o dia.** Como organizar hoje as receitas de amanhã, no guia Como usar, no manual e no site.
- **Créditos:** *Criado com 💜 pela Elly*.

## [3.7.0] — 2026-11-30

- **Ouvir os vídeos voltou a funcionar no Windows.** As peças que ouvem os vídeos não instalavam no Windows e davam sempre "chegaram com defeito". Agora elas são conferidas do jeito certo, testadas antes de usar e, se alguma estragar, o programa baixa de novo sozinho.
- **Janela leve enquanto trabalha.** Com muitas receitas sendo buscadas (e vídeos sendo ouvidos), a janela continua rápida: rolar, clicar, pausar e abrir menus não travam mais.
- **Modelos mais fáceis de mexer.** A janela de modelos foi reorganizada e cabe em telas pequenas: as partes do documento ficam numa lista grande, com **Subir** e **Descer**, e o texto, a aparência e a prévia ficam em abas.
- **Passo a passo dos modelos.** *"Como montar e editar seus modelos"* mostra, em cinco passos, como escolher ou duplicar um modelo, mudar as partes, colocar as informações automáticas, trocar letras e cores e conferir no Word. Fica no botão **Como funciona?** e o guia de boas-vindas tem um atalho para ele.
- **Arrumações por toda parte.** A rodinha do mouse rola certinho em todas as janelas, as Estatísticas cabem na tela, o teste da pasta do Google Drive não trava a janela e cliques repetidos não fazem a mesma coisa duas vezes.

## [3.6.0] — 2026-11-30

- **Quanto tempo você economizou.** No fim de cada busca, o quadro de resumo mostra uma estimativa cuidadosa, por exemplo: *"Você economizou cerca de 18 minutos nesta lista."*
- **Estatísticas.** No menu **⋯ → Estatísticas**: quantas receitas você organizou (lidas na descrição ou ouvindo o vídeo), o tempo economizado, os canais que mais aparecem e as palavras mais comuns nas receitas. Escolha *Esta semana*, *Este mês*, *Este ano* ou *Todo o período*. Clique numa barra para ver aquelas receitas. Tudo fica só no seu computador, e as receitas de antes desta versão também contam.
- **Créditos.** Uma página nova em **Configurações → Créditos** com a versão, o aviso sobre a inteligência artificial, a privacidade e a licença.

## [3.5.0] — 2026-11-30

- **Copiou links? O programa avisa.** Ao abrir o programa ou voltar para ele, se houver receitas novas na área de transferência, ele pergunta se você quer colocá-las na lista. Nunca começa a busca sozinho e nunca pergunta duas vezes sobre o mesmo texto.
- **Google Drive mais fácil.** O programa encontra a pasta do Google Drive no computador sozinho, mostra se está tudo certo e tem o botão **Testar envio**. Os envios tentam de novo quando o Drive está ocupado, e os erros são explicados em português simples.
- **Leitura mais rápida e mais certeira.** As descrições escritas voltam a ser conferidas pela leitura mais rápida, e a fala dos vídeos continua com uma conferência caprichada, com um ingrediente por linha.
- **Mensagens mais honestas.** Quando o YouTube bloqueia a leitura dos vídeos por um tempo, o programa diz isso, em vez de dizer que o vídeo não tem legendas.
- **A inteligência artificial nunca inventa receitas.** Uma explicação clara aparece em Configurações, no guia e na janela Sobre: ela só lê os vídeos que você colou e organiza os ingredientes.
- **Mais bonito e mais suave.** Avisos que deslizam, cartões que entram e saem com delicadeza, e uma tela inicial que explica os três passos.

## [3.4.0] — 2026-11-30

- **Vídeos sem a lista na descrição.** O programa procura nas legendas e também pode ouvir o vídeo, escrever o que foi falado, comparar as duas coisas e conferir a lista com uma segunda leitura. Você acompanha tudo no cartão ("Ouvindo o vídeo…", "Conferindo a lista…").
- **Segunda leitura mais caprichada.** Uma inteligência artificial diferente confere a primeira lista com outro olhar, seguindo uma lista de conferência mais rigorosa.
- **Letras maiúsculas e minúsculas no modelo.** Escolha para cada parte do documento: como veio, TUDO MAIÚSCULO, tudo minúsculo ou primeira letra maiúscula. Também dá para mudar só um pedaço, como o nome da receita.
- **Atualizar documento com mais cuidado.** Se você mudou a lista no Word, o programa mostra as duas versões lado a lado e só troca se você quiser. O modo de preparo nunca é mexido.
- **Ordem dos ingredientes bem misturada,** feita pelo próprio programa depois de conferir a lista.
- **Atualizações mais seguras no Windows.** Se a instalação da versão nova não der certo, o programa volta a abrir sozinho na versão de antes e explica o que aconteceu.
- **Tentar de novo só as que deram erro,** e no dia seguinte, quando o limite de uso acabou.
- **Procurar receitas (Ctrl+F),** salvar em PDF (⋯ → Mais opções), criar o documento de uma receita só, modelos prontos, Desfazer e Refazer nos modelos e letras maiores na hora com Ctrl+ e Ctrl−.

## [3.2.0] — 2026-11-30

- **Instaladores de verdade.** No Windows, baixe um arquivo, dê dois cliques e pronto: o programa ganha atalho na Área de Trabalho e no menu Iniciar. No Mac e no Linux também há um arquivo só, pronto para abrir.
- **Monte o seu modelo de documento.** Em **Configurações → Documentos → Abrir modelos…** você escolhe a letra, o tamanho, negrito, cores suaves, alinhamento e listas de cada parte do documento, e muda a ordem das partes como quiser.
- **Palavras mágicas.** Clique em *Nome da receita*, *Canal*, *Link do vídeo*, *Ingredientes* e outras para colocar a informação certa no texto, sem digitar nada estranho.
- **Prévia na hora.** Cada mudança aparece na mesma hora numa receita de exemplo. O botão **Ver no Word** abre uma amostra de verdade.
- **Vários modelos.** Duplique, renomeie e exclua modelos à vontade. O **Modelo Padrão** continua igualzinho e nunca se perde.
- **Nada muda sem você querer.** Se você já tinha mexido no modelo, ele vira *Meu modelo* e os documentos continuam saindo exatamente iguais.
- **Atualizar documento** agora funciona com qualquer modelo, mesmo sem o título "Ingredientes".

## [3.1.0] — 2026-11-30

- **Tela nova, mais calma e bonita.** Um quadro grande para colar o e-mail, um botão principal e mais nada no caminho.
- **Receitas em cartões.** Cada receita mostra a miniatura do vídeo, o canal e uma etiqueta: *Pronta*, *Dê uma olhadinha* ou *Precisa de você*, com o motivo escrito logo abaixo.
- **Modo escuro automático.** O programa acompanha o modo claro ou escuro do computador.
- **Avisos que não interrompem.** Confirmações aparecem no cantinho da tela e somem sozinhas. Tirou uma receita ou limpou a lista sem querer? É só clicar em *Desfazer*.
- **Resumo no final.** Quando a busca termina, um quadro mostra quantas receitas estão prontas e quantas precisam de você.
- **Erros explicados.** Se algo der errado, o programa conta o que aconteceu, por que isso costuma acontecer e o que tentar agora, com um botão para tentar de novo.
- **Atualização automática.** Quando houver uma versão nova, o programa avisa e se atualiza com um clique, sem mexer nos seus ajustes, chaves e histórico.
- **Configurações mais simples**, com letras maiores e uma aba só para as chaves.

## [3.0.0] — 2026-11-30

- Seus ajustes agora ficam num só lugar, cuidados pelo próprio programa.
- Novo passo no guia de boas-vindas para o seu nome e a frase de divulgação.
- A busca pode ser pausada a qualquer momento, e fechar o programa no meio da busca não perde nada.
- Dados danificados são recuperados com cuidado, sem esconder o resto do dia.

[3.25.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.25.0
[3.24.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.24.0
[3.23.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.23.0
[3.22.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.22.0
[3.21.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.21.0
[3.20.1]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.20.1
[3.20.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.20.0
[3.19.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.19.0
[3.18.2]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.18.2
[3.18.1]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.18.1
[3.18.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.18.0
[3.17.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.17.0
[3.16.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.16.0
[3.15.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.15.0
[3.14.1]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.14.1
[3.14.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.14.0
[3.13.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.13.0
[3.12.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.12.0
[3.11.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.11.0
[3.10.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.10.0
[3.9.1]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.9.1
[3.9.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.9.0
[3.8.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.8.0
[3.7.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.7.0
[3.6.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.6.0
[3.5.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.5.0
[3.4.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.4.0
[3.2.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.2.0
[3.1.0]: https://github.com/lkotlarenko/esquematizador/releases/tag/v3.1.0
[3.0.0]: https://github.com/lkotlarenko/esquematizador/blob/main/CHANGELOG.md
