"""The text of "Como usar" (F1): each step as (title, text), shown one by one in the guide window.

Kept apart from the windows (``ui/dialogs.py``) so it is easy to read and update with each release.
"""

from receitas.texts import AI_NOTICE

GUIDE = [
    (
        'Cole o e-mail',
        'Abra o e-mail que chegou com os links das receitas. Selecione todo o texto e copie (Ctrl+C).\n\n'
        'No programa, clique em "Colar do e-mail" — ou clique no quadro grande e aperte Ctrl+V.\n\n'
        'Pode colar o e-mail inteiro, com saudação e tudo: o programa encontra os vídeos sozinho e ignora os links '
        'repetidos. O texto entre parênteses depois de cada link vira o nome da receita.\n\n'
        'Um link de playlist, de canal ou de um trecho (clip) não leva ao vídeo da receita: ele fica na caixa com um '
        'aviso, para você abrir no YouTube, clicar no vídeo e copiar o link dele.',
    ),
    (
        'Busque as receitas',
        'Clique no botão grande, "Buscar receitas". Um quadro mostra o andamento e quanto falta (por exemplo, '
        '"faltam uns 2 minutos"), e as receitas aparecem na lista conforme ficam prontas. Você já pode olhar as '
        'primeiras enquanto as outras chegam.\n\n'
        'Foi fazer outra coisa? Quando terminar, o ícone do programa pisca na barra de tarefas.\n\n'
        'Precisa parar? Clique em Pausar. Para continuar depois, é só clicar de novo no botão grande.',
    ),
    (
        'Entenda as etiquetas',
        'Cada receita ganha uma etiqueta colorida, com uma frase explicando o motivo logo abaixo:\n\n'
        '• Pronta (verde): a lista foi encontrada direitinho.\n'
        '• Dê uma olhadinha (amarela): está quase tudo certo, mas vale conferir algum detalhe.\n'
        '• Precisa de você (rosa): faltou alguma coisa. Clique na receita para ver o que fazer.',
    ),
    (
        'Confira lado a lado',
        'Clique numa receita para abrir o quadro de conferência. À esquerda fica a descrição do vídeo, com as linhas '
        'usadas pintadas de verde. À direita ficam os ingredientes, que você pode corrigir à vontade (um por linha).\n\n'
        'Na dúvida, clique em "Abrir vídeo". Quando estiver tudo certo, clique em "Conferi e aprovo": o programa já pula '
        'para a próxima receita que precisa de você. Foi sem querer? Clique em "Desfazer" no aviso.\n\n'
        'Muitas receitas prontas? Em "Mais opções", "Aprovar todas as prontas…" mostra quais são e aprova todas de uma vez.\n\n'
        'Se aparecer "Você já fez esta receita", dá para abrir o documento daquele dia ou fazer de novo hoje. '
        'O documento de antes nunca é trocado. Com várias, o aviso pergunta uma vez só: tirar da lista ou fazer '
        'todas de novo (também em Mais opções → "Receitas que você já fez…").\n\n'
        'Se a receita está esperando na lista de outro dia, ainda sem documento, "Trazer para hoje" traz o que já '
        'foi encontrado, sem buscar de novo.\n\n'
        'Ficou sem lista? Embaixo do aviso aparecem três botões: "Tentar ouvir de novo", "Abrir vídeo no YouTube" e '
        '"Digitar ou colar ingredientes". Escreva ou cole a lista, um ingrediente por linha, e clique em "Conferi e '
        'aprovo": o documento sai do mesmo jeito.',
    ),
    (
        'Crie os documentos',
        'Quando terminar de conferir, clique em "Criar documentos", no canto de baixo. Os arquivos do Word ficam na sua '
        'pasta de receitas, separados por dia.\n\n'
        'Quer que a pasta das receitas abra sozinha quando os documentos ficarem prontos? Na primeira vez o programa '
        'pergunta, e depois dá para mudar em Configurações → Rotina.\n\n'
        'Dê dois cliques numa receita para abrir o documento e terminar de escrever o modo de preparo. '
        'Para imprimir, clique em "Imprimir" e escolha a impressora e quantas cópias. Se o envio ao Google Drive '
        'falhar, "Tentar enviar novamente" manda de novo só os documentos que faltaram.\n\n'
        'Se o aviso CONFERIR LISTA aparecer no documento, é só um lembrete: corrija a lista no programa e clique em '
        '"Atualizar documento". Somente os ingredientes mudam no Word, e uma cópia de segurança é guardada antes.',
    ),
    (
        'A inteligência artificial',
        AI_NOTICE + '\n\n'
        'Por isso toda lista mostra de onde veio cada ingrediente (as linhas pintadas de verde), e a conferência final é '
        'sempre sua.',
    ),
    (
        'Mudar o dia',
        'Cada dia tem a sua lista de receitas e a sua pasta de documentos.\n\n'
        'Para organizar hoje as receitas de amanhã (ou terminar as de ontem), clique na data embaixo do título '
        '"Receitas de hoje" e escolha o dia no calendário. Os dias que já têm receitas aparecem marcados.\n\n'
        'Se o programa ficar aberto depois da meia-noite, ele passa sozinho para o dia novo e avisa (só espera se '
        'houver uma correção por salvar); as receitas de ontem continuam guardadas em ontem. Se você escolheu '
        'outro dia, ele nunca muda o dia sozinho.\n\n'
        'Tudo o que você buscar e criar fica guardado naquele dia. Para voltar, clique em "Voltar para hoje", '
        'ao lado da data.',
    ),
    (
        'Seus modelos de documento',
        'Os documentos saem no Modelo Padrão: letra Calibri, títulos em azul-escuro, uma frase de abertura que muda '
        'de receita para receita, os ingredientes numa linha e em lista com marcadores e, no final, "Receita '
        'escrita por" com o seu nome e a data do dia da receita. As palavras da frase de abertura ficam em '
        '"Minhas variáveis…", para você mudar como quiser.\n\n'
        'Para mudar a letra, as cores ou a ordem das partes, abra Configurações → Documentos → Abrir modelos e '
        'clique em "Duplicar" para criar o seu (o Modelo Padrão vem com o programa e não muda). '
        'Na janela dos modelos, "Como funciona?" mostra um passo a passo, com calma. '
        'Os documentos que já existem não mudam. O selo no alto mostra "Salvando…" e depois "Alterações salvas ✓".\n\n'
        'Quer os ingredientes numa frase? A palavra "Ingredientes numa linha" ({ingredientes_linha}) traz todos '
        'separados por vírgula, só com os nomes ("ovos, farinha"), sem o aviso CONFERIR LISTA. A lista normal '
        'continua com as medidas. Para manter as medidas também na frase, desligue "Tirar medidas da lista de '
        'ingredientes em linha" em Configurações → Inteligência artificial.\n\n'
        'Em "Minhas variáveis…" você cria palavras suas, como {intro}, cada opção na sua própria caixa, que '
        'cresce conforme você escreve (Tab vai para a próxima, Ctrl+Enter acrescenta outra): '
        'o programa escolhe uma para cada receita, e "Sortear outro exemplo" mostra outra na prévia. Dentro delas, '
        'as palavras mágicas e as suas outras variáveis também funcionam ("Olá! {saudacao} Hoje tem {receita}!"). Um nome com errinho de digitação fica '
        'marcado no modelo, com a sugestão do nome certo.\n\n'
        'Ao enviar ou receber um modelo, as variáveis dele vão junto. As suas nunca são trocadas: se o modelo '
        'tiver outras palavras com o mesmo nome, o programa pergunta qual você prefere.',
    ),
    (
        'Estatísticas',
        'No fim de cada busca, o quadro de resumo mostra quanto tempo você economizou (uma conta feita para menos).\n\n'
        'Em "Mais opções" (canto de cima), escolha "Estatísticas" para ver a semana, o mês, o ano ou todo o período: '
        'quantas receitas, o tempo economizado, os canais e as palavras que mais aparecem. Clique numa barra para ver '
        'aquelas receitas. Em "Contar pela", escolha "Data da receita" (o dia da lista) ou "Data em que criei".'
        '\n\nEsses números ficam só neste computador.',
    ),
    (
        'Desfazer e recuperar',
        'Tirou uma receita da lista ou limpou a lista sem querer? Clique em "Desfazer" no aviso que aparece no canto de '
        'baixo.\n\nPassou o tempo do aviso? Em "Mais opções" (canto de cima), escolha "Trazer de volta a lista apagada". '
        'Os documentos do Word nunca são apagados.\n\nPara ver outro dia, veja a página "Mudar o dia".\n\n'
        'Toda semana o programa guarda uma cópia de segurança dos seus modelos, variáveis e ajustes, com uma lista '
        'leve dos dias (sem as chaves), numa pasta separada do Google Drive, longe das suas receitas. Em '
        'Configurações → Rotina aparece quando foi a última cópia. Num computador novo, "Trazer minhas coisas de '
        'volta" fica no guia de boas-vindas e em Configurações → Rotina.',
    ),
    (
        'Ajustes e ajuda',
        'Seu nome fica em Configurações → Aparência. Ele é obrigatório, porque aparece no final de cada receita '
        '("Receita escrita por…") e, com o primeiro nome, na saudação da tela inicial.\n\n'
        'Também em Configurações: o tamanho das letras e o tema claro ou escuro (Aparência), a pasta dos documentos '
        '(Rotina) e o Google Drive. No envio direto pela internet, a pasta do Google Drive do computador não é '
        'usada: as cópias ficam em Documentos → Receitas, e nada aparece repetido.\n\n'
        'Quando sai uma versão nova, o programa avisa. Em "Atualizar agora", ele baixa e confere a versão nova e abre '
        'o instalador: é só clicar em "Instalar", e o programa é atualizado e abre de novo. Seus ajustes e receitas '
        'continuam do mesmo jeito.\n\n'
        'Se algo der errado, o programa explica o que aconteceu e o que tentar, com um botão para tentar de novo.\n\n'
        'Atalhos: Ctrl+Enter começa a busca · Ctrl+S salva a correção · F1 abre este guia.',
    ),
]
