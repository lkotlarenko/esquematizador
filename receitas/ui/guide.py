"""The text of "Como usar" (F1): short topics, each with a one-line summary and a few bullet points.

Kept apart from the window (``ui/dialogs.py``) so it is easy to read and update with each release.
Written for someone who doesn't know computers well: short sentences, everyday words, and the
exact names of the buttons (in quotes, shown in bold in the window).
"""

from typing import NamedTuple

from receitas.texts import AI_NOTICE


class Topic(NamedTuple):
    """One page of "Como usar": a title, an icon, one line saying what it is about, and its parts."""

    title: str
    icon: str
    summary: str
    parts: tuple[tuple[str, tuple[str, ...]], ...]


GUIDE = [
    Topic(
        'Primeiros passos',
        'heart',
        'Todo dia é do mesmo jeito: colar, conferir e criar os documentos.',
        (
            (
                'O dia a dia em 4 passos',
                (
                    'Copie o e-mail com os links das receitas e clique em "Colar do e-mail".',
                    'Clique em "Buscar receitas" e espere as receitas chegarem na lista.',
                    'Clique em cada receita, confira a lista de ingredientes e clique em "Conferi e aprovo".',
                    'Clique em "Criar documentos". Pronto: é só abrir no Word e escrever o modo de preparo.',
                ),
            ),
            (
                'Ficou em dúvida em alguma tela?',
                (
                    'Os botões com "?" explicam aquela parte, ali mesmo.',
                    'Se algo der errado, o programa explica o que aconteceu e mostra o botão que resolve.',
                ),
            ),
        ),
    ),
    Topic(
        'Cole o e-mail',
        'paste',
        'Pode colar o e-mail inteiro: o programa encontra os vídeos sozinho.',
        (
            (
                'Como colar',
                (
                    'No e-mail, selecione todo o texto e copie (Ctrl+C).',
                    'No programa, clique em "Colar do e-mail". Ou clique no quadro grande e aperte Ctrl+V.',
                    'Copiou antes de abrir o programa? Ele mesmo pergunta se quer colocar os links na lista.',
                ),
            ),
            (
                'Bom saber',
                (
                    'Saudação, assinatura e links repetidos são deixados de lado.',
                    'O texto entre parênteses depois de cada link vira o nome da receita.',
                    'Link de playlist, de canal ou de um trecho (clip) não leva ao vídeo: abra no YouTube, '
                    'clique no vídeo e copie o link dele.',
                ),
            ),
        ),
    ),
    Topic(
        'Busque as receitas',
        'play',
        'Um clique em "Buscar receitas", e elas chegam uma a uma.',
        (
            (
                'Enquanto busca',
                (
                    'Um quadro mostra o andamento e quanto falta (por exemplo, "faltam uns 2 minutos").',
                    'Você já pode conferir as primeiras enquanto as outras chegam.',
                    'Foi fazer outra coisa? Quando terminar, o ícone do programa pisca na barra de tarefas.',
                ),
            ),
            (
                'Precisa parar?',
                ('Clique em "Pausar". Para continuar depois, clique de novo em "Buscar receitas".',),
            ),
        ),
    ),
    Topic(
        'Entenda as etiquetas',
        'check',
        'Cada receita ganha uma etiqueta colorida, com o motivo escrito logo abaixo.',
        (
            (
                'As cores',
                (
                    'Pronta (verde): a lista foi encontrada direitinho.',
                    'Dê uma olhadinha (amarela): quase tudo certo, mas vale conferir um detalhe.',
                    'Precisa de você (rosa): faltou alguma coisa. Clique na receita para ver o que fazer.',
                ),
            ),
        ),
    ),
    Topic(
        'Confira lado a lado',
        'eye',
        'A descrição do vídeo fica à esquerda e os ingredientes, à direita.',
        (
            (
                'Conferindo',
                (
                    'As linhas pintadas de verde mostram de onde veio cada ingrediente.',
                    'Corrija os ingredientes à vontade, um por linha. Na dúvida, clique em "Abrir vídeo".',
                    'Tudo certo? Clique em "Conferi e aprovo": o programa já pula para a próxima.',
                    'Muitas prontas? Em "Mais opções", "Aprovar todas as prontas…" aprova de uma vez.',
                ),
            ),
            (
                '"Você já fez esta receita"',
                (
                    'Dá para abrir o documento daquele dia ou fazer de novo hoje. O documento antigo nunca muda.',
                    'Se ela está esperando na lista de outro dia, "Trazer para hoje" traz o que já foi encontrado.',
                ),
            ),
        ),
    ),
    Topic(
        'Quando falta a lista',
        'sparkle',
        'Vídeo sem a lista na descrição? O programa procura em outros lugares, com calma.',
        (
            (
                'Onde ele procura, nesta ordem',
                (
                    'Primeiro na descrição do vídeo. Depois no comentário do próprio canal (quando o canal '
                    'escreveu a lista lá).',
                    'Depois nas legendas do vídeo, só quando elas são em português.',
                    'Por último, se você deixar, ele ouve o vídeo e anota os ingredientes falados.',
                    'Ele para no primeiro lugar em que acha a lista, e a revisão mostra de onde ela veio.',
                ),
            ),
            (
                'Se ainda assim faltar',
                (
                    'Embaixo do aviso aparecem três botões: "Buscar de novo", "Abrir vídeo no YouTube" e '
                    '"Digitar ou colar ingredientes".',
                    'Escreva ou cole a lista, um ingrediente por linha, e clique em "Conferi e aprovo": o '
                    'documento sai do mesmo jeito.',
                ),
            ),
            (
                'Quando o YouTube pede uma pausa',
                (
                    'Às vezes o YouTube pede para esperar um pouco. Nada se perde: as receitas com lista '
                    'continuam normais.',
                    'Espere uns 30 minutos e clique em "Tentar ouvir de novo" na própria receita.',
                    'Se alguém for ajudar você, "Copiar detalhes" copia o motivo, sem nada pessoal.',
                ),
            ),
        ),
    ),
    Topic(
        'Crie e imprima os documentos',
        'doc',
        'Um documento do Word para cada receita, na sua pasta, separado por dia.',
        (
            (
                'Criando',
                (
                    'Depois de conferir, clique em "Criar documentos", no canto de baixo.',
                    'Dê dois cliques numa receita para abrir o documento e escrever o modo de preparo.',
                    'Na primeira vez, o programa pergunta se quer abrir a pasta sozinho quando tudo ficar pronto.',
                ),
            ),
            (
                'Imprimir e PDF',
                ('Clique em "Imprimir" e escolha a impressora e quantas cópias, ou salve em PDF.',),
            ),
            (
                'Mudou a lista depois?',
                (
                    'Corrija no programa e clique em "Atualizar documento". Só os ingredientes mudam no Word, '
                    'e uma cópia de segurança é guardada antes.',
                    'O aviso CONFERIR LISTA no documento é só um lembrete para dar uma olhadinha.',
                ),
            ),
        ),
    ),
    Topic(
        'Google Drive',
        'folder',
        'Os documentos podem ir sozinhos para o seu Google Drive, organizados por dia.',
        (
            (
                'Dois jeitos',
                (
                    'O mais simples: com o Google Drive instalado no computador, o programa copia para a pasta '
                    'dele, e o resto é com o Google Drive.',
                    'Envio direto (avançado): os documentos vão pela internet, sem o Google Drive instalado. '
                    'Aqui no computador as cópias ficam em Documentos → Receitas, sem repetir.',
                    'Escolha em Configurações → Google Drive.',
                ),
            ),
            (
                'Se o envio falhar',
                (
                    'Os documentos continuam salvos no computador.',
                    'No envio direto, vários documentos sobem ao mesmo tempo, e o programa mostra quantos já foram.',
                    '"Tentar enviar novamente" manda de novo só os que faltaram, sem criar cópias repetidas.',
                    'O Google desconectou? Clique em "Reconectar Google Drive agora", entre na sua conta na '
                    'página que abrir e os documentos vão em seguida.',
                ),
            ),
        ),
    ),
    Topic(
        'Seus modelos de documento',
        'gear',
        'Escolha a letra, as cores e a ordem das partes das receitas no Word.',
        (
            (
                'O Modelo Padrão',
                (
                    'Letra Calibri, títulos em azul-escuro, uma frase de abertura que muda a cada receita, os '
                    'ingredientes com marcadores e, no final, "Receita escrita por" com o seu nome.',
                ),
            ),
            (
                'Criar o seu',
                (
                    'Abra Configurações → Documentos → "Abrir modelos" e clique em "Duplicar".',
                    'Na janela dos modelos, "Como funciona?" mostra um passo a passo, com calma.',
                    'Cada linha é uma parte do documento. Na aba "Texto", os botões como "Nome da receita" são as '
                    'palavras mágicas; "Ver no Word" abre uma amostra e "Usar este modelo" vale para os próximos '
                    'documentos.',
                    'O selo no alto mostra "Salvando…" e depois "Alterações salvas ✓". Os documentos que já '
                    'existem não mudam.',
                ),
            ),
            (
                'Cores e acabamento',
                (
                    'Na aba "Aparência", clique num dos quadradinhos para escolher a cor das letras. O nome '
                    'da cor aparece ao lado. "Outra cor…" deixa escolher qualquer cor.',
                    '"Linha fina depois desta parte" coloca um traço discreto embaixo da parte.',
                    '"Duplicar parte" faz uma cópia da parte escolhida logo abaixo.',
                    'Palavras novas: "Dia da semana", "Mês", "Ano" e "Quantos ingredientes".',
                ),
            ),
            (
                'Ingredientes numa frase',
                (
                    'A palavra "Ingredientes numa linha" ({ingredientes_linha}) escreve todos numa frase, só com '
                    'os nomes: "ovos, farinha, açúcar".',
                    'Ela funciona também dentro das suas variáveis.',
                    'Quer as medidas na frase também? Desligue "Tirar medidas da lista de ingredientes em linha" '
                    'em Configurações → Inteligência artificial.',
                ),
            ),
        ),
    ),
    Topic(
        'Minhas variáveis',
        'sparkle',
        'Palavras suas, como {intro}, com várias versões: cada receita ganha uma.',
        (
            (
                'Como funciona',
                (
                    'Abra "Minhas variáveis…" na janela dos modelos.',
                    'Cada opção fica na sua própria caixa. Tab vai para a próxima, Ctrl+Enter acrescenta outra.',
                    'O programa escolhe uma opção para cada receita, sem repetir em seguida. '
                    '"Sortear outro exemplo" mostra outra na prévia.',
                ),
            ),
            (
                'Testar e duplicar',
                (
                    '"Testar" mostra o que as próximas três receitas vão receber.',
                    '"Se ficar em branco, escrever" é um texto para quando a opção fica vazia (por exemplo, '
                    'sem o seu perfil). "Duplicar" faz uma cópia da variável.',
                ),
            ),
            (
                'Dicas',
                (
                    'Dentro de uma opção, as palavras mágicas e as suas outras variáveis também funcionam: '
                    '"Olá! {saudacao} Hoje tem {receita}!"',
                    'Um nome com errinho de digitação fica marcado no modelo, com a sugestão do nome certo.',
                    'Ao enviar ou receber um modelo, as variáveis dele vão junto. As suas nunca são trocadas sem '
                    'o programa perguntar.',
                ),
            ),
        ),
    ),
    Topic(
        'Mudar o dia',
        'calendar',
        'Cada dia tem a sua lista de receitas e a sua pasta de documentos.',
        (
            (
                'Outro dia',
                (
                    'Clique na data embaixo de "Receitas de hoje" e escolha o dia no calendário.',
                    'Os dias que já têm receitas aparecem marcados.',
                    'Para voltar, clique em "Voltar para hoje", ao lado da data.',
                ),
            ),
            (
                'Depois da meia-noite',
                (
                    'Com o programa aberto, ele passa sozinho para o dia novo e avisa. As receitas de ontem '
                    'continuam em ontem.',
                    'Se você escolheu outro dia, ele nunca muda o dia sozinho.',
                ),
            ),
        ),
    ),
    Topic(
        'Estatísticas',
        'clock',
        'Quanto tempo você economizou, e as receitas da semana, do mês e do ano.',
        (
            (
                'Onde ver',
                (
                    'No fim de cada busca, o resumo mostra o tempo economizado (uma conta feita para menos).',
                    'Em "Mais opções" → "Estatísticas": receitas, canais e as palavras que mais aparecem.',
                    'Clique numa barra para ver aquelas receitas.',
                    'Esses números ficam só neste computador.',
                ),
            ),
        ),
    ),
    Topic(
        'Desfazer e cópias de segurança',
        'undo',
        'Errou? Quase tudo volta com um clique, e suas coisas ganham uma cópia toda semana.',
        (
            (
                'Desfazer',
                (
                    'Tirou uma receita ou limpou a lista sem querer? Clique em "Desfazer" no aviso do canto.',
                    'Passou o tempo do aviso? Em "Mais opções", "Trazer de volta a lista apagada".',
                    'Os documentos do Word nunca são apagados.',
                ),
            ),
            (
                'Cópia de segurança automática',
                (
                    'Toda semana, seus modelos, variáveis e ajustes ganham uma cópia numa pasta separada do '
                    'Google Drive, longe das receitas (os códigos de acesso não vão junto).',
                    'Em Configurações → Rotina aparece quando foi a última cópia.',
                    'Num computador novo, "Trazer minhas coisas de volta" fica no guia de boas-vindas e em '
                    'Configurações → Rotina.',
                ),
            ),
        ),
    ),
    Topic(
        'Os códigos de acesso',
        'help',
        'Dois códigos gratuitos e pessoais que deixam o programa ler os vídeos e separar os ingredientes.',
        (
            (
                'O que são',
                (
                    'Um é do YouTube (para ler a descrição dos vídeos) e o outro é da Groq (a inteligência '
                    'artificial que separa os ingredientes).',
                    'São gratuitos, não pedem cartão de crédito e ficam só neste computador. Não envie para ninguém.',
                    'O guia de boas-vindas mostra onde clicar para pegar cada um e confere na hora.',
                ),
            ),
            (
                'Se um código parar de funcionar',
                (
                    'O aviso traz o botão "Corrigir código agora": clique em "Colar" e veja se aparece '
                    '"Tudo certo!". A busca continua em seguida.',
                    'Os dois também ficam em Configurações → Códigos de acesso.',
                ),
            ),
        ),
    ),
    Topic(
        'A inteligência artificial',
        'sparkle',
        'Ela só organiza o que está no vídeo: nunca inventa uma receita.',
        (
            ('O que ela faz', (AI_NOTICE,)),
            (
                'A palavra final é sua',
                (
                    'Toda lista mostra de onde veio cada ingrediente (as linhas pintadas de verde), e a '
                    'conferência final é sempre sua.',
                ),
            ),
        ),
    ),
    Topic(
        'Ajustes, novidades e atalhos',
        'gear',
        'Seu nome, as letras, o tema, as pastas e as versões novas.',
        (
            (
                'Configurações',
                (
                    'Seu nome fica em Configurações → Aparência. Ele assina cada receita ("Receita escrita '
                    'por…") e aparece na saudação.',
                    'Também em Aparência: o tamanho das letras e o tema claro ou escuro.',
                    'A pasta dos documentos fica em Rotina.',
                ),
            ),
            (
                'Versões novas',
                (
                    'Quando sai uma versão nova, o programa avisa. Clique em "Atualizar agora" e depois em '
                    '"Instalar": seus ajustes e receitas continuam do mesmo jeito.',
                ),
            ),
            (
                'Se algo der errado',
                (
                    'O programa explica o que aconteceu e mostra o botão que resolve ali mesmo: "Tentar '
                    'novamente", "Reconectar Google Drive agora", "Corrigir código agora" ou "Escolher pasta '
                    'agora".',
                ),
            ),
            (
                'Atalhos do teclado',
                ('Ctrl+Enter começa a busca · Ctrl+S salva a correção · F1 abre este guia.',),
            ),
        ),
    ),
]


def as_text(topics: list[Topic] | None = None) -> str:
    """Everything "Como usar" says, as plain text (for the checks that keep it in step with the app)."""
    return '\n'.join(
        '\n'.join([t.title, t.summary, *(line for heading, lines in t.parts for line in (heading, *lines))])
        for t in (GUIDE if topics is None else topics)
    )


def topic(title: str) -> int:
    """The position of a topic in "Como usar" (for the "Ver no Como usar" links of the "?" tips)."""
    return next(i for i, t in enumerate(GUIDE) if t.title == title)
