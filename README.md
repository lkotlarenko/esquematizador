<p align="center"><img src="receitas/icon.png" alt="Ícone do programa: um chapéu de cozinheiro que também é uma lista de receita, com os itens marcados" width="112"></p>

# Esquematizador de Receitas ♡

<p align="center"><a href="https://lkotlarenko.github.io/esquematizador/"><b>🌐 Conheça o site do programa</b></a></p>

Você cola o e-mail com os links das receitas do YouTube, e o programa prepara um documento do Word para cada uma, já com o link do vídeo, o nome do canal e a lista de ingredientes. Depois é só abrir e escrever o modo de preparo.

Você continua no comando: o programa mostra tudo lado a lado para você conferir, e nada é publicado sozinho.

<p align="center">
  <a href="https://github.com/lkotlarenko/esquematizador/releases/latest/download/Esquematizador-Instalador-Windows.exe"><b>⬇️ Baixar para Windows</b></a>
  &nbsp;·&nbsp;
  <a href="https://github.com/lkotlarenko/esquematizador/releases/latest/download/Esquematizador-Instalador-macOS.dmg">Mac</a>
  &nbsp;·&nbsp;
  <a href="https://github.com/lkotlarenko/esquematizador/releases/latest/download/Esquematizador-Linux.AppImage">Linux</a>
</p>

<p align="center"><sub>Programa gratuito e de código aberto (licença MIT).</sub></p>

**Sumário**

- [Como instalar](#como-instalar) — só na primeira vez
- [Como usar no dia a dia](#como-usar-no-dia-a-dia)
- [Se algo der errado](#se-algo-der-errado)
- [Developer guide](#developer-guide) — technical setup, architecture and tests (in English)

---

> **Sobre a inteligência artificial:** o Esquematizador nunca inventa nem escreve receitas. A inteligência artificial só lê os vídeos e links que você colou e organiza a lista de ingredientes exatamente como está neles. Quando algo não aparece no vídeo, o programa avisa em vez de completar.

# Guia de uso

## O que você vai precisar

- Um computador com **Windows**. (Também funciona no Mac e no Linux, veja mais abaixo.)
- **Internet**.
- Uma **conta Google** (a mesma do Gmail serve). Com ela você também entra na **Groq**, a inteligência artificial que separa os ingredientes.
- Dois **códigos de acesso gratuitos**, um do YouTube e um da Groq. Não pedem cartão de crédito, e o próprio programa mostra onde clicar para pegar cada um, com calma, passo a passo.
- Uns 20 minutinhos na primeira vez. Depois disso, é só abrir e usar.

## Como instalar

### No Windows

1. Clique aqui: **[⬇️ Baixar o instalador para Windows](https://github.com/lkotlarenko/esquematizador/releases/latest/download/Esquematizador-Instalador-Windows.exe)**. O arquivo **Esquematizador-Instalador-Windows** vai para a sua pasta **Downloads**.
2. Abra o arquivo baixado: clique nele na barra de downloads do navegador, ou abra a pasta **Downloads** e dê **dois cliques** nele.
3. Siga o instalador: clique em **Avançar** algumas vezes e depois em **Instalar**. Não precisa de senha de administrador.
4. No final, deixe marcado **Abrir o Esquematizador agora** e clique em **Concluir**.

Pronto! O programa ganha um atalho no **Menu Iniciar** (e na **Área de Trabalho**, se você quiser).

> 💙 **Apareceu "O Windows protegeu o computador"?** Não se preocupe: isso acontece com programas novos, que o Windows ainda não conhece. Clique em **Mais informações** e depois em **Executar assim mesmo**. É só desta primeira vez: as próximas versões chegam sozinhas, por dentro do programa.

> 💡 Quer instalar em outra pasta? No instalador, marque **Quero escolher outra pasta para instalar**, em **Opções avançadas**.

### No Mac

1. Baixe **[o instalador para Mac](https://github.com/lkotlarenko/esquematizador/releases/latest/download/Esquematizador-Instalador-macOS.dmg)** e abra o arquivo baixado.
2. Arraste o ícone do **Esquematizador** para a pasta **Aplicativos**.
3. Na primeira vez, abra a pasta **Aplicativos**, clique no Esquematizador com o **botão direito** e escolha **Abrir** (e depois **Abrir** de novo). O Mac pede isso porque o programa não vem da App Store. Depois, é só abrir normalmente.

(Feito para Macs com chip Apple: M1 ou mais novo.)

### No Linux

1. Baixe **[o programa para Linux](https://github.com/lkotlarenko/esquematizador/releases/latest/download/Esquematizador-Linux.AppImage)**.
2. Clique com o botão direito no arquivo → **Propriedades** → marque **Permitir executar como programa** (ou rode `chmod +x Esquematizador-Linux.AppImage`).
3. Dê dois cliques para abrir.

### Seus dados ficam guardados

Instalar de novo, atualizar ou desinstalar **nunca** apaga seus ajustes, seus códigos de acesso, seus modelos ou seu histórico: eles ficam numa pasta separada, só sua. Para remover o programa no Windows, use **Configurações → Aplicativos → Esquematizador de Receitas**.

### O guia de boas-vindas

Na primeira vez, um guia abre sozinho. São 7 passos curtos, e você pode voltar a qualquer passo. Nada é salvo antes do final.

1. **Boas-vindas.** Clique em **Continuar**. Já usava o programa em outro computador? Aqui mesmo dá para **Trazer minhas coisas de volta** de uma cópia de segurança.
2. **Seu nome e sua divulgação.** Escreva o seu nome: ele aparece no final de cada receita, como quem a escreveu ("Receita escrita por…"), e o primeiro nome aparece na saudação da tela inicial, como *"Boa noite, Ana!"*. O nome é obrigatório. Se quiser, coloque também seu perfil nas redes sociais e a frase de divulgação; se deixar o perfil em branco, a frase não aparece. A prévia mostra como vai ficar.
3. **Código de acesso do YouTube.** O botão **Abrir site para pegar o código** abre a página certa do Google, e os passos numerados mostram exatamente em quais botões clicar por lá (com o nome em português e em inglês, como **Criar credenciais** / **Create credentials**). Copie o código, volte e clique em **Colar**: ele é conferido sozinho. Apareceu **"Tudo certo! Código funcionando ✓"** em verde? Pronto!
4. **Código de acesso da Groq.** Do mesmo jeito: abra o site pelo botão, clique em **Create API Key**, copie, volte e clique em **Colar**. Se você colar o código errado sem querer (o do YouTube, por exemplo) ou vier um pedacinho a mais, o guia avisa com calma o que conferir.
5. **Onde guardar e como trabalhar.** Escolha a pasta onde os documentos vão ficar. Recomendamos deixar desligado o "criar sozinho", assim você confere cada receita antes.
6. **Como usar no dia a dia.** Um resumo rapidinho.
7. **Tudo pronto!** Confira o resumo e clique em **Salvar e começar**. Quer deixar os documentos com a sua cara? **Salvar e abrir os modelos** abre os modelos com um passo a passo.

> 🔒 Os dois códigos são gratuitos e funcionam como senhas do programa. Não mande para ninguém. Eles ficam guardados só no seu computador.

## Como usar no dia a dia

1. **Abra o programa** pelo atalho. A data de hoje já aparece embaixo do título.
2. **Copie o e-mail** com os links: no e-mail, aperte **Ctrl+A** (seleciona tudo) e depois **Ctrl+C** (copia).
3. No programa, clique em **Colar do e-mail**. Pode colar o e-mail inteiro, com saudação e tudo: o programa encontra os vídeos e ignora os repetidos.
4. Clique no botão grande, **Buscar receitas**. Um quadro mostra o andamento (com uma estimativa, como *"faltam uns 2 minutos"*), e as receitas vão aparecendo na lista. Pode ir fazer outra coisa: quando terminar, o ícone do programa pisca na barra de tarefas (no Mac, pula no Dock).
5. **Confira cada receita.** Clique numa receita para abrir o quadro de conferência:
   - à esquerda, a descrição do vídeo, com as linhas usadas pintadas de **verde**;
   - à direita, os ingredientes, que você pode corrigir à vontade (um por linha);
   - na dúvida, clique em **Abrir vídeo**.
   
   Está tudo certo? Clique em **Conferi e aprovo**. O programa já pula para a próxima (e, se foi sem querer, **Desfazer** no aviso volta atrás).
   
   Muitas receitas com a etiqueta **Pronta**? **Mais opções → Aprovar todas as prontas…** mostra quais são e aprova todas de uma vez, depois de perguntar. As outras continuam esperando por você.
6. Quando terminar, clique em **Criar documentos**, no canto de baixo. Os arquivos do Word ficam na sua pasta, separados por dia. O botão **Abrir pasta das receitas** leva direto até eles (no Google Drive, se você usa o Drive).

   Quer que a pasta abra sozinha? Na primeira vez que os documentos ficarem prontos, o programa pergunta: **Sim, sempre**, **Sim, só desta vez** ou **Não, obrigado**. Dá para mudar quando quiser em **Configurações → Rotina** (*Abrir a pasta das receitas quando os documentos ficarem prontos*). Com o Google Drive, a pasta abre no navegador; sem ele (ou sem internet), aqui no computador. Mesmo com muitos documentos de uma vez, ela abre uma vez só.
7. Dê **dois cliques** numa receita para abrir o documento e escrever o modo de preparo. Para imprimir, clique em **Imprimir**, ao lado de **Abrir documento**: no Windows abre a janela de impressão do próprio Word, onde você escolhe a impressora e quantas cópias; no Mac e no Linux aparece uma janelinha com as suas impressoras e o número de cópias.

O programa abre sempre no tamanho e no lugar em que você deixou a janela.

### Mudar o dia

Cada dia tem a sua lista de receitas e a sua pasta de documentos. Normalmente o programa abre no dia de hoje, mas você pode trabalhar em outro dia, por exemplo para **organizar hoje as receitas de amanhã** ou terminar as de ontem:

1. Clique na **data**, embaixo do título *Receitas de hoje* (ou em **Mais opções → Escolher outro dia…**).
2. No calendário, clique no dia que quiser. Os dias que já têm receitas aparecem marcados.
3. O título muda para *Receitas do dia* e tudo o que você buscar e criar fica guardado naquele dia, na pasta dele.
4. Para voltar, clique em **Voltar para hoje**, ao lado da data.

A saudação da tela inicial sempre segue a data e a hora de verdade do computador, mesmo quando você está olhando outro dia.

Deixou o programa aberto de um dia para o outro? Passada a meia-noite, ele vai sozinho para o dia novo (se você estava no dia de hoje, nada estava sendo buscado e não havia correção por salvar) e avisa: *"Começou um novo dia; as receitas de ontem continuam salvas em ontem."* Se você escolheu outro dia (amanhã, por exemplo), ele nunca muda o dia sozinho.

### "Você já fez esta receita"

Se um vídeo que você colou já virou documento num outro dia, o cartão avisa: *"Você já fez esta receita em 12/03."* Ao abrir a receita, aparecem dois botões:

- **Abrir a de antes** abre o documento daquele dia (no computador, no Google Drive ou na pasta em que ele estava). Se ele não estiver mais lá, o programa leva você até aquele dia.
- **Fazer de novo hoje** tira o aviso, e a receita segue como sempre.

O documento de antes nunca é trocado nem apagado.

Várias receitas da lista já viraram documento antes? O aviso pergunta uma vez só: **Tirar da lista**, **Fazer todas de novo hoje** ou decidir uma por uma. A mesma pergunta fica em **Mais opções → Receitas que você já fez…**.

Se o link já está na lista de **outro dia, ainda sem documento**, o cartão avisa: *"Esta receita também está na lista de 03/12, ainda sem documento."* **Trazer para hoje** traz a receita com o que já foi encontrado (sem buscar de novo) e a tira da lista daquele dia; **Deixar nas duas listas** só tira o aviso.

### Links que não são de um vídeo

Links "embrulhados" pelo e-mail (do Gmail, do Outlook ou do próprio YouTube) funcionam normalmente. Um link de **playlist**, de **canal** ou de um **trecho (clip)** não leva ao vídeo da receita: ele fica na caixa com um aviso, para você abrir no YouTube, clicar no vídeo e copiar o link dele. As outras receitas do e-mail entram na lista normalmente.

### O que as etiquetas querem dizer

Cada receita ganha uma etiqueta colorida, com o motivo escrito logo abaixo:

| Etiqueta | Quer dizer |
|---|---|
| 🟢 **Pronta** | A lista foi encontrada direitinho. |
| 🟡 **Dê uma olhadinha** | Quase tudo certo, mas vale conferir algum detalhe (o motivo está escrito no cartão). |
| 🔴 **Precisa de você** | Faltou alguma coisa. Clique na receita e depois em **Entender o problema**. |
| ⏳ **Na fila** / **Buscando…** | Ainda está sendo lida. |

### Errou? Dá para desfazer

Tirou uma receita da lista ou clicou em **Limpar lista** sem querer? Aparece um aviso no cantinho de baixo com o botão **Desfazer**. Passou o tempo do aviso? Clique em **Mais opções** (no canto de cima) e escolha **Trazer de volta a lista apagada**.

Os documentos do Word **nunca** são apagados pelo programa.

### "CONFERIR LISTA" no documento

Se você ligou o modo automático, os documentos com alguma dúvida recebem o aviso **CONFERIR LISTA** antes dos ingredientes. É só um lembrete. Para resolver: corrija a lista no programa e clique em **Atualizar documento** (feche o Word antes). Só os ingredientes mudam no documento, e uma cópia de segurança é guardada antes.

### Quando algo dá errado em algumas receitas

No fim da busca, o quadro de resumo mostra o botão **Tentar de novo as que deram erro**: só as receitas com problema são buscadas outra vez. Se o limite de uso do dia acabou, no dia seguinte o programa pergunta se você quer tentar de novo as receitas que pararam.

Quer o documento de uma receita só? Clique em **Mais opções** e escolha **Criar só o documento desta receita**. Para mandar a receita para alguém, **Mais opções → Salvar esta receita em PDF** cria um PDF ao lado do documento (usa o Word, ou o LibreOffice se não tiver Word).

### Copiou links? O programa avisa

Quando você copia um e-mail ou links de receitas e abre (ou volta para) o programa, aparece um aviso: *"Encontrei 2 receitas na sua área de transferência. Deseja adicioná-las à lista?"*. **Adicionar à lista** coloca os links no quadro; a busca só começa quando você clicar em **Buscar receitas**. O mesmo texto copiado nunca é oferecido duas vezes. Dá para desligar em **Configurações → Rotina**.

### Receitas esperando de outros dias

Se quiser, o programa pode lembrar você de receitas da última semana que ainda esperam conferência: ligue em **Configurações → Rotina → Avisar quando ficar receita de outro dia esperando conferência**. O aviso aparece no cantinho, no máximo uma vez por dia; clique em **Ver** para ir até aquele dia. Ele vem desligado e nunca aparece no modo automático.

### Vídeos sem a lista na descrição

O programa procura a lista em quatro lugares, sempre nesta ordem, e para no primeiro em que ela aparece:

1. na **descrição** do vídeo;
2. no **comentário do próprio canal** (muita gente escreve a lista num comentário fixado);
3. nas **legendas** do vídeo, só quando elas são em português (nunca as traduzidas automaticamente);
4. por último, se você deixar, ele **ouve o vídeo** (a *transcrição automática*): baixa só o áudio, manda para a Groq escrever o que foi falado e confere a lista com uma segunda leitura.

Seja de onde vier, a lista passa pelos mesmos cuidados (partes como *Massa:* e *Recheio:*, nomes sem medidas para `{ingredientes_linha}`), e a revisão mostra de onde ela veio: *Descrição do vídeo*, *Descrição e comentário do canal*, *Legendas do vídeo* ou *O que foi falado no vídeo*. O cartão mostra o andamento ("Ouvindo o vídeo…", "Conferindo a lista…"). As listas das legendas e do áudio sempre ficam para você conferir, porque a fala é menos confiável que uma lista escrita.

A primeira vez que um vídeo vier sem a lista, o programa pergunta **uma vez só** se pode usar a transcrição automática (recomendado para melhor qualidade). Se você disser que sim, ele baixa duas peças extras (cerca de 60 MB, uma vez só), ouve na hora os vídeos que ficaram sem lista e, daí em diante, faz isso sozinho, sem perguntar de novo. As peças são conferidas antes de usar e, se alguma estragar (um download interrompido, por exemplo), o programa baixa de novo sozinho. Dá para mudar em **Configurações → Inteligência artificial → Quando a descrição não tiver a lista**.

Nos comentários, só os de quem publicou o vídeo são lidos; os das outras pessoas são deixados de lado. Quando a lista vem de lá, o cartão avisa, para você conferir.

Às vezes o YouTube **pede uma pausa** e não deixa ouvir os vídeos por um tempo (acontece mais com VPN, com internet compartilhada ou depois de muitos vídeos seguidos). O programa não insiste: espera a vez de cada vídeo com calma e, se a pausa vier, mostra um aviso só no resumo e no cartão da receita, sem janelas pulando na tela. No cartão aparecem três botões: **Tentar ouvir de novo** (depois de uns 30 minutos, ou depois de reiniciar o roteador do Wi-Fi ou desligar a VPN), **Abrir vídeo no YouTube** e **Digitar ou colar ingredientes**, para você escrever a lista e aprovar normalmente. Na janela que explica o aviso, **Copiar detalhes** copia o motivo exato, sem chaves nem nada pessoal, para mandar a quem ajuda você.

### Achar uma receita de outro dia

Aperte **Ctrl+F** (ou **Mais opções → Procurar receitas…**). Sem escrever nada, aparecem as receitas desta semana. A caixa de busca dá uma dica: *Ex.: frango, chocolate*. Escreva parte do nome, do canal ou de um ingrediente (acentos não importam) e dê dois cliques no resultado: o programa abre aquele dia já com a receita escolhida.

### Quanto tempo você economizou

No fim de cada busca, o quadro de resumo mostra uma estimativa: *"Você economizou cerca de 18 minutos nesta lista."* A conta é feita para menos: ela considera o tempo de abrir o vídeo, ler ou ouvir os ingredientes, digitá-los e montar o documento, e desconta o tempo do programa e da sua conferência.

Em **Mais opções → Estatísticas** você vê o total da semana, do mês, do ano ou de todo o período: quantas receitas foram organizadas, o tempo economizado, os canais que mais aparecem e as palavras mais comuns nas receitas. Clique numa barra para ver aquelas receitas. Em **Contar pela**, escolha **Data da receita** (o dia da lista) ou **Data em que criei** (o dia em que o documento foi feito); o quadro também mostra quantas receitas foram preparadas antes do dia delas. Esses números ficam só no seu computador.

### Pausar e fechar

- **Pausar** para a busca em poucos segundos. Para continuar, clique de novo em **Buscar receitas**.
- Se fechar a janela no meio de uma busca, o programa oferece **pausar e fechar sozinho** assim que terminar. Nada se perde.

### Atualizações

Quando sair uma versão nova, o programa mostra a janela **Atualização encontrada**, com um resumo do que mudou. Clique em **Atualizar agora**: ele baixa a versão nova, confere se o arquivo chegou perfeito e abre o instalador de sempre. No Windows, o programa fecha e aparece a janela de instalação, já pronta: é só clicar em **Instalar**, e ele é atualizado e abre de novo sozinho. Se algo der errado no meio, a versão de antes volta e explica o que aconteceu. Seus ajustes, chaves, modelos e histórico ficam exatamente como estão. Se preferir, clique em **Depois**.

Em **Configurações → Atualizações** você pode desligar a verificação automática ou procurar uma versão nova na hora.

### Atalhos de teclado

| Teclas | O que fazem |
|---|---|
| Ctrl+Enter | Começa a busca |
| Ctrl+S | Salva a correção da receita |
| Ctrl+F | Procura receitas de outros dias (nome, canal ou ingrediente) |
| Ctrl+ e Ctrl− | Letras maiores ou menores na hora |
| F1 | Abre o guia "Como usar" |

### Montar o seu modelo de documento

Os documentos saem no **Modelo Padrão**: o link do vídeo e o canal, o nome da receita, títulos em azul-escuro (*Como fazer…*, *Ingredientes da receita de…*, *Modo de preparo*) em letra Calibri, uma frase de abertura que muda de receita para receita seguida dos ingredientes numa linha, os ingredientes numa lista com marcadores, espaço para o modo de preparo e, no final, *"Receita escrita por"* com o **seu nome** (o de **Configurações → Aparência**) e a data. As palavras da frase de abertura ficam em **Minhas variáveis** (`{intro_do_como_fazer}`, `{adverbio}` e `{verbo_usar}`): mude como quiser, o programa nunca troca as suas.

Quer os documentos com outra letra, o nome da receita maior ou uma frase sua no final? Abra **Configurações → Documentos** e clique em **Abrir modelos…** (ou, no fim do guia de boas-vindas, em **Salvar e abrir os modelos**).

> 🧭 **Passo a passo:** na primeira vez, o programa mostra *"Como montar e editar seus modelos"*, cinco passos que apontam para os botões de verdade. Para ver de novo, clique em **Como funciona?**, no alto da janela. Se preferir, marque **Não mostrar novamente**.

- **Modelo**, no alto: o **Modelo Padrão** vem com o programa e não muda. Clique em **Duplicar** para criar o seu, ou em **Mais opções → Começar de um modelo pronto** (*Elegante*, *Simples* ou *Para imprimir*), e depois em **Usar este modelo**. Renomear, excluir e enviar um modelo para alguém também ficam em **Mais opções**.
- **Partes do documento**, à esquerda: o documento é feito de partes (título, informações do vídeo, ingredientes, modo de preparo, texto livre, rodapé). Clique numa parte e use **↑ Subir** e **↓ Descer** (ou arraste pelos pontinhos ⋮⋮) para mudar a ordem; **+ Adicionar** coloca uma parte nova e **Remover** tira a escolhida. A lista sempre mostra pelo menos sete partes e rola com a rodinha do mouse.
- **Texto** (primeira aba): escreva o que quiser. Para colocar uma informação da receita, clique numa das **palavras mágicas**:

  | Botão | No texto | Vira |
  |---|---|---|
  | Nome da receita | `{titulo}` | Bolo de cenoura |
  | Nome em minúsculas | `{receita}` | bolo de cenoura |
  | Canal | `{canal}` | o nome do canal |
  | Link do vídeo | `{link}` | o endereço do vídeo |
  | Data | `{data}` | a data do dia escolhido na lista (o dia da receita) |
  | Dia da semana | `{dia_semana}` | o dia da semana desse dia (*domingo*) |
  | Mês | `{mes}` | o mês por extenso (*dezembro*) |
  | Ano | `{ano}` | o ano (*2026*) |
  | Quantos ingredientes | `{total_ingredientes}` | quantos ingredientes a lista tem (os títulos como *Massa:* não contam) |
  | Ingredientes | `{ingredientes}` | a lista de ingredientes (fica sozinha na linha) |
  | Ingredientes numa linha | `{ingredientes_linha}` | os ingredientes numa linha só, separados por vírgula, para usar no meio de uma frase. Vem só com os nomes (*ovos, farinha, fermento*), sem as medidas; a lista normal continua com todas. Para manter as medidas (*3 ovos, 2 xícaras de farinha…*), desligue **Configurações → Inteligência artificial → Tirar medidas da lista de ingredientes em linha**. Nunca leva o aviso CONFERIR LISTA |
  | Espaço do preparo | `{preparo}` | uma linha vazia para escrever no Word |
  | Seu nome | `{autor}` | o seu nome, de **Configurações → Aparência** |
  | Perfil | `{perfil}` | o seu perfil nas redes |
  | Frase de divulgação | `{divulgacao}` | a frase de divulgação |

  As linhas com o perfil ou a frase somem sozinhas enquanto eles estiverem vazios em Configurações. O seu nome é obrigatório, então a linha com ele sempre aparece.
- **Minhas variáveis**: além das palavras mágicas, você pode criar as suas, como `{intro}` ou `{despedida}`. Clique em **Minhas variáveis…** (junto das palavras mágicas), depois em **+ Nova variável** e dê um nome. Cada opção tem a sua própria caixa, que cresce conforme você escreve (de 2 até 6 linhas; **Enter** pula de linha, **Tab** vai para a próxima caixa, **Ctrl+Enter** ou **+ Adicionar opção** acrescenta outra, **Tirar** apaga uma). Ao lado ficam as palavras mágicas e as suas outras variáveis: é só clicar para colocar na opção que você está escrevendo, e o **Exemplo de como fica** mostra o resultado na hora:
  - com **uma opção só**, ela aparece sempre igual (bom para uma assinatura ou um recado fixo);
  - com **várias opções**, o programa escolhe uma para cada receita. Escolha como: **Evitar repetir em seguida (recomendado)** usa todas antes de repetir e nunca a mesma duas vezes seguidas; **Totalmente aleatório** pode sair qualquer uma; **Em ordem** vai da primeira à última e recomeça.
  - **Se ficar em branco, escrever** (opcional): um texto para quando a opção sai vazia, por exemplo *"Siga {perfil}!"* sem o perfil preenchido. Sem ele, a linha com a variável fica de fora, como antes.
  - **Testar: próximas 3 receitas** mostra o que as próximas três receitas vão receber, e **Duplicar** faz uma cópia da variável (*intro_copia*) para você mudar à vontade.

  Cada variável vira um botão ao lado das palavras mágicas. Dentro das opções, as palavras mágicas também funcionam: *"Hoje tem {receita}!"* sai com o nome da receita. As suas outras variáveis também: *"Olá! {saudacao} Vamos fazer {receita}."* (até quatro níveis; se duas variáveis usarem uma à outra, aquele pedacinho fica em branco e *Minhas variáveis* avisa). Na prévia, **Sortear outro exemplo** mostra outra opção; numa receita que já virou documento, a prévia mostra as palavras que foram para aquele documento. **Renomear** troca o nome também nos seus modelos (inclusive no que está aberto); se você apagar uma variável, a linha com ela fica de fora dos próximos documentos (os que já existem não mudam).

  As variáveis vão junto com o modelo: ao salvar, enviar para alguém ou receber um modelo, as variáveis que ele usa vêm junto e aparecem sozinhas em *Minhas variáveis*. As suas nunca são trocadas; se um modelo recebido tiver outras palavras numa variável com o mesmo nome, o programa pergunta se você quer **Ficar com as minhas** ou **Usar as do modelo**.

  No texto do modelo, as suas variáveis ficam coloridas como as palavras mágicas. Um nome entre chaves que não é variável (um errinho de digitação, por exemplo) fica marcado, e o aviso embaixo sugere o nome certo: *"Você quis dizer {intro}?"*. Esse nome sairia no documento exatamente como foi escrito.
- **Letras**: para cada seção, escolha *Como veio*, *TUDO MAIÚSCULO*, *tudo minúsculo*, *Primeira letra maiúscula* ou *Primeira letra sempre maiúscula*. Para mudar só um pedaço, selecione o texto e clique em **MAIÚSCULAS**, **minúsculas**, **Primeira maiúscula** ou **Sempre maiúscula**: o programa coloca marcas como `{MAIÚSCULAS}…{/MAIÚSCULAS}` em volta. O link do vídeo e o perfil nunca mudam.
- **Aparência** (segunda aba): letra, tamanho, negrito, itálico, sublinhado, alinhamento, espaço entre linhas, lista com marcadores ou numerada, cor das letras e cor de fundo. A cor das letras é escolhida em quadradinhos, com o nome de cada cor ao lado (*Vinho*, *Azul-petróleo*, *Verde-floresta*…); **Outra cor…** deixa escolher qualquer cor, e o programa avisa com calma se ela ficar clarinha demais no papel branco. **Linha fina depois desta parte** coloca um traço discreto embaixo da parte, no Word e no Google Docs.
- **Prévia**: mostra na hora como fica, com uma receita de exemplo. Em telas largas ela fica ao lado; em telas menores, na aba **Prévia**. **Ver no Word** abre uma amostra de verdade.

A janela cabe em telas pequenas (1366×768), também com o texto do Windows aumentado para 125% ou 150%.

As mudanças são guardadas sozinhas: no alto da janela aparece **Salvando…** e, logo depois, **Alterações salvas ✓**. **Desfazer** / **Refazer** (ou Ctrl+Z / Ctrl+Y) voltam atrás. Documentos que já existem não mudam.

Para dar um nome seu a uma parte (só na lista, o documento não muda), dê dois cliques nela ou use **Renomear…**. **Duplicar parte** faz uma cópia da parte escolhida logo abaixo, com a mesma aparência. A janela dos modelos pode ser maximizada e abre de novo do tamanho em que você deixou.

### Mudar os ajustes

Clique em **Configurações**, no canto de cima:

- **Rotina:** a pasta dos documentos, o modo automático, abrir a pasta quando os documentos ficarem prontos e a **cópia de segurança**.
- **Documentos:** o modelo do documento, o perfil e a frase de divulgação.
- **Aparência:** **seu nome** (vai no final das receitas e na saudação; é obrigatório), tema (automático, claro ou escuro), **tamanho das letras**, alto contraste, menos animação e miniaturas dos vídeos.
- **Códigos de acesso:** os códigos do YouTube e da Groq, cada um com **Colar** e conferência na hora.
- **Google Drive:** copiar os documentos para o Google Drive. Se o Google Drive para computador estiver instalado, o programa encontra a pasta sozinho: clique em **Usar esta pasta** e depois em **Testar envio**. No modo **Enviar direto pela internet**, os documentos vão só pela internet; a pasta do Google Drive do computador não é usada, e as cópias ficam em **Documentos → Receitas** (assim nada aparece duas vezes nem vira *"Receita (2)"*). Com vários documentos, até três sobem ao mesmo tempo, e o programa mostra o andamento: *"Enviando para o Google Drive (3 de 8)…"*.
- **Atualizações:** verificação automática de versões novas.
- **Inteligência artificial:** tirar as medidas dos ingredientes numa linha (ligado: *"ovos, farinha"*), o que fazer quando a descrição não tem a lista (legendas e ouvir o vídeo) e as leituras. **Avançado:** opções técnicas. Normalmente não é preciso mexer.

### Cópia de segurança

As suas receitas prontas já ficam no Google Drive, onde você as termina. Por isso, uma vez por semana, o programa guarda uma cópia do que só existe aqui dentro: os seus **modelos**, as suas **variáveis** e as **configurações**, com uma lista leve dos dias (nomes, ingredientes e onde ficou cada documento), para *"Você já fez esta receita"* e as Estatísticas continuarem funcionando num computador novo. Os códigos de acesso do YouTube e da Groq **não** vão na cópia (eles ficam só neste computador).

A cópia vai para uma pasta separada, **_Backup Esquematizador**, dentro da pasta do Google Drive (se você usa o Drive), ou para a pasta do próprio programa neste computador, ou para a pasta que você escolher em **Configurações → Rotina**. A pasta onde você abre as suas receitas fica limpinha. Ficam as 4 cópias mais novas. Em **Configurações → Rotina** aparece quando foi a última cópia (*"Última cópia: 04/12 ✓"*), com **Fazer uma cópia agora** e **Abrir pasta das cópias**.

Trocou de computador? No guia de boas-vindas (ou em **Configurações → Rotina**), clique em **Trazer minhas coisas de volta…** e escolha o arquivo *Esquematizador-copia-…*. O programa só acrescenta o que falta: nada que já está no computador é apagado. Se os códigos de acesso não estiverem neste computador, o aviso lembra de colá-los de novo.

## Se algo der errado

Quando algo não sai como esperado, o programa explica com calma **o que aconteceu**, **por que isso costuma acontecer** e **o que tentar agora**, com o botão que resolve ali mesmo, sem procurar nada nas Configurações. Alguns casos comuns:

| O que aconteceu | O que fazer |
|---|---|
| O programa não abre | Baixe e rode o [instalador mais recente](https://github.com/lkotlarenko/esquematizador/releases/latest/download/Esquematizador-Instalador-Windows.exe) por cima. Seus ajustes e receitas continuam guardados. |
| "O código de acesso não foi aceito" | Clique em **Corrigir código agora**, depois em **Colar**, e espere o **"Tudo certo!"**. A busca continua sozinha. |
| "O Google Drive não está conectado" | Clique em **Reconectar Google Drive agora** e entre na sua conta Google na página que abrir. Os documentos que faltaram vão em seguida. |
| "Não encontrei a pasta dos documentos" | Conecte de novo o pen drive ou o disco e clique em **Tentar novamente**, ou clique em **Escolher pasta agora**. |
| "O documento está aberto no Word" | Feche o documento no Word e clique em **Tentar novamente**. |
| "O serviço pediu uma pausa" | Espere alguns minutos e clique em **Tentar novamente**. |
| "Sem conexão com a internet" | Confira a internet e tente de novo. |
| Uma receita ficou com **Precisa de você** | Clique nela e depois em **Entender o problema**. |
| "Não consegui salvar no computador" | Feche o documento no Word e confira se há espaço no computador. |

Precisa de ajuda? Na janela do erro, clique em **Mostrar detalhes técnicos** e mande uma foto da tela para quem cuida do programa.

## Seus dados

- Tudo o que você configura fica **só no seu computador**, num arquivo cuidado pelo próprio programa. Você nunca precisa abrir nem editar arquivos. No Windows, os códigos de acesso ficam guardados de um jeito que só a sua conta do Windows consegue ler.
- A cópia de segurança semanal guarda os modelos, as variáveis, as configurações e uma lista leve dos dias. Ela vai só para a pasta separada dentro do seu Google Drive, para a pasta do programa neste computador ou para a que você escolher, e nunca leva os códigos de acesso.
- O programa só se conecta ao YouTube (para ler as descrições), à Groq (para separar os ingredientes), ao GitHub (para procurar atualizações) e, se você ativar, ao Google Drive. A verificação de atualizações e as miniaturas podem ser desligadas em **Configurações**. Detalhes em [PRIVACY.md](PRIVACY.md).

<p align="center"><br>Criado com 💜 pela Elly</p>

---

# Developer guide

Everything below is for people working on the code. The app's interface and messages are in Brazilian Portuguese on purpose: keep user-facing text in warm, plain Portuguese, without technical jargon.

## Quick start

Requires Python 3.11+ with Tk (`python3-tk` on Debian/Ubuntu, `tk` on Arch).

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python .                             # run the app from source
```

To keep your real data untouched while developing, point the app at a scratch data folder:

```bash
ESQUEMATIZADOR_HOME=/tmp/esq-dev python .
```

## Tests and linting

```bash
python -m pytest                      # unit tests + GUI tests (GUI is skipped without Tk/display)
xvfb-run -a python -m pytest          # headless Linux, runs the GUI tests too
python -m pytest -m "not gui"         # unit tests only
mypy                                  # strict type check of the whole package (config in pyproject.toml)
ruff check . && ruff format --check .
```

[tests/README.md](tests/README.md) explains the two kinds of tests and how to write new ones.

- **Unit tests** (`tests/test_*.py`) are offline: every network call is mocked, thumbnails are disabled, and the "automatic" theme is pinned to light (see `tests/__init__.py`).
- **GUI tests** (`tests/gui_*.py`) drive the real Tk window end to end with mocked services. `tests/test_gui.py` runs each one in its own process; each can also run alone (`python -m tests.gui_experience`).
- **Plain-language guard**: `tests/test_plain_language.py` fails if user-facing strings contain jargon (HTTP, JSON, API, traceback, exception, timeout, rate limit, raw codes…). Model prompts live in `receitas/domain/prompts.py`, which is exempt; labels copied verbatim from external websites are wrapped in `on_site()`.
- **Privacy guard**: `tests/test_privacy.py` fails if personal names, specific sites or local machine paths appear anywhere in the repo. Forbidden words are stored only as SHA-256 hashes.
- **Site guard**: `tests/test_site.py` checks the website in `docs/` (valid HTML, working anchors and files, no outside scripts or trackers, the credit line, the AI note, the antivirus explanation, plain Portuguese).

CI (`.github/workflows/ci.yml`) runs ruff and mypy, then the full suite on Ubuntu (Python 3.11, 3.12 and 3.14, GUI under Xvfb), Windows and macOS (Python 3.12) with the exact dependency versions the installers ship.

## Building the installers

Release installers are built **only by GitHub Actions**, from the tagged source, with hash-locked dependencies (`requirements.lock`, `installer/requirements-build.lock`) and actions pinned to commits (`.github/workflows/package.yml`). To try a build locally on the matching OS:

```bash
pip install --require-hashes --no-deps -r requirements.lock -r installer/requirements-build.lock
python installer/build.py app      # PyInstaller --onedir (never --onefile, no UPX)
python installer/build.py smoke    # the built app must start (--check)
python installer/build.py windows  # Inno Setup → Esquematizador-Instalador-Windows.exe
python installer/build.py macos    # Esquematizador-Instalador-macOS.dmg
python installer/build.py linux    # Esquematizador-Linux.AppImage (pinned appimagetool, verified by SHA-256)
```

| Platform | Package | Notes |
|---|---|---|
| Windows | Inno Setup installer (`installer/windows/esquematizador.iss`) | Per-user install in `%LocalAppData%\Programs\Esquematizador`, no admin password; Start Menu/Desktop shortcuts; uninstall entry; Brazilian Portuguese wizard with a privacy page. |
| macOS | `.app` in a drag-to-Applications `.dmg` | Apple Silicon. Not notarized (needs an Apple Developer account), so the first open is right-click → Abrir. |
| Linux | AppImage (`installer/linux/`) | Built on Ubuntu 22.04 for broad glibc compatibility. |

`Package check` builds all three whenever a push or pull request changes packaged files, so packaging problems show up early.

## Releasing a new version

1. Bump `__version__` in `receitas/__init__.py` (semantic versioning: `MAJOR.MINOR.PATCH`).
2. Add a `## [X.Y.Z] — YYYY-MM-DD` section at the top of `CHANGELOG.md`, in plain Portuguese. This exact text is shown in the in-app **Atualização encontrada** window.
3. Run the manual checklist in [`docs/TESTING.md`](docs/TESTING.md) on real Windows/macOS/Linux machines.
4. Commit, then tag and push:

```bash
git tag vX.Y.Z
git push origin vX.Y.Z
```

`.github/workflows/release.yml` checks the tag against the code version and the changelog, runs the full CI, builds the three installers (signing the Windows ones through SignPath when configured), writes one `SHA256SUMS.txt` for everything, has GitHub sign a build-provenance record for each installer (since 3.24), and publishes the GitHub Release (Portuguese notes first, generated technical list after a `---` line).

Anyone can check that a downloaded installer was built by this repository's release workflow, from a tagged commit:

```bash
gh attestation verify Esquematizador-Instalador-Windows.exe --repo lkotlarenko/esquematizador
```

## How the updater works

- On startup (5 s later, in the background, at most once every 20 h) an installed copy asks the GitHub API for the latest release. **Depois** snoozes that version for a day; **Configurações → Atualizações** turns the automatic check off.
- **Atualizar agora** downloads the file that matches how this copy was installed (`receitas/update/installer.py`, `install_kind()`) into a per-user cache folder (`%LOCALAPPDATA%\EsquematizadorReceitas\Atualizacao`, `~/Library/Caches/…`, `~/.cache/…`), with the app's User-Agent. Nothing changes until the file has the size GitHub announced, starts like the right kind of program (`MZ`, ELF, a `.dmg` trailer), matches `SHA256SUMS.txt` and, on Windows, carries no broken Authenticode signature (unsigned is accepted until code signing is approved).
- The update never writes or runs scripts and never starts hidden shells (the patterns antivirus programs flag in updaters; `tests/test_native_updates.py` guards this):

| Installed as | Update |
|---|---|
| Windows installer | The installer is opened the normal Windows way (`os.startfile`, a visible window) in its short update form, `/SP- /UPDATE=1 /NORESTART /RELAUNCH=1 /LOG=…`: the first-install pages are skipped and she clicks **Instalar** herself (no silent or message-hiding switches). The app closes as Setup opens; Setup (`CloseApplications=yes`, fixed `AppId`) upgrades in place and reopens it. If it fails, Setup rolls back and reopens the old version with `--update-failed`, which shows the friendly error; the log is `instalacao.log` in the update cache. |
| AppImage | The file is replaced in Python (old one kept as `.anterior` until the new version has started); the launcher `exec`s the new one after the app has closed and released its lock. |
| macOS `.app` | `hdiutil`/`ditto` (plain argument lists) copy the new `.app` next to the old one and swap them, rolling back on failure; the launcher runs `open -n` on it after the app has closed. If the image can't be opened, nothing changes and the app explains why. |

- Downloaded installers are deleted at the next start; the update folder never grows.
- Copies run from the source files (or the old ZIP from before 3.3) don't update themselves; the download page has the installers.

- Settings, keys, templates and history live in the user-data folder and are never touched by an install, update or uninstall.

## Architecture

The folders, how a pasted e-mail becomes a Word document, the threading model (workers never touch
Tk; an event pump gathers their updates), templates and Minhas variáveis, the files in the
user-data folder, key storage and backups, updates, and how the window is painted on Windows are
described in **[ARCHITECTURE.md](ARCHITECTURE.md)**. In short:

```
receitas/
  domain/      pure logic: parsing, evidence checks, card states, statistics
  services/    YouTube, Groq, Google Drive, captions, audio pieces; pipeline.py reads one recipe
  documents/   templates and Word/PDF output
  config/ storage/ system/ update/
  ui/          the Tk window: App + mixins, and shared building blocks (feedback, motion, charts…)
```

## Configuration

User settings and API keys live in one file, managed only through the UI:

| OS | Location |
|---|---|
| Windows | `%APPDATA%\EsquematizadorReceitas\config.json` |
| Linux / macOS | `~/.config/EsquematizadorReceitas/config.json` |

`config.example.json` documents the shape with placeholders. Document templates are JSON files in `templates/` next to `config.json`; the built-in "Modelo Padrão" lives in code. Config version 5 sets the second reading back to GPT-OSS 20B for written descriptions (Qwen 3.8 27B now checks speech only), unless the model was chosen on purpose (`cleanup_model_chosen`); version 4 had moved it to Qwen. Config version 3 moved the 3.1 text template and its formatting switches into a template file (only when customized), producing byte-identical paragraphs (`tests/test_templates.py` checks this against a frozen copy of the 3.1 engine). Older `settings.json` / `keys.env` / `.env` files are migrated automatically on first launch. Environment variables `YOUTUBE_API_KEY` and `GROQ_API_KEY` override saved keys (developer convenience only; never written to the file).

## Code signing policy

Windows releases are signed with free code signing provided by [SignPath.io](https://about.signpath.io/), certificate by [SignPath Foundation](https://signpath.org/) (Free code signing provided by SignPath.io, certificate by SignPath Foundation). Until the project is approved, releases are published unsigned.

- **Committers and reviewers:** [@lkotlarenko](https://github.com/lkotlarenko) (owner)
- **Approvers:** [@lkotlarenko](https://github.com/lkotlarenko) — every release is approved manually before signing
- Only binaries built by GitHub Actions from this repository's tagged source are signed.
- **Privacy:** see [PRIVACY.md](PRIVACY.md). The program contacts other systems only for features the user uses (YouTube, Groq, Google Drive, GitHub downloads); the two automatic connections (daily update check and video thumbnails) can each be turned off in the settings.

## License

[MIT](LICENSE) © Elly (lkotlarenko). Contributions are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md), the [Code of Conduct](CODE_OF_CONDUCT.md) and the [security policy](SECURITY.md).

## Contributing

1. Branch from `main`, keep commits focused, and open a pull request (the template has a short checklist). CI must pass. Start with [ARCHITECTURE.md](ARCHITECTURE.md) and [CONTRIBUTING.md](CONTRIBUTING.md).
2. Never commit personal names, specific websites or handles, real API keys or local paths. Use generic placeholders (`@seu_perfil`, `https://exemplo.com/...`) and synthetic video IDs in tests.
3. Keep network and file I/O off the Tk thread. Show problems through `receitas/errors.py` kinds and `ui/feedback.py`, never raw exceptions.
4. Add or update tests with every behavior change; GUI changes should extend a `tests/gui_*.py` script.
