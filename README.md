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
- Uma **conta Google** (a mesma do Gmail serve) e uma **conta na Groq**, um serviço de inteligência artificial com plano gratuito. Não se preocupe: o próprio programa ensina a criar as duas chaves, com calma, passo a passo.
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

Instalar de novo, atualizar ou desinstalar **nunca** apaga seus ajustes, suas chaves, seus modelos ou seu histórico: eles ficam numa pasta separada, só sua. Para remover o programa no Windows, use **Configurações → Aplicativos → Esquematizador de Receitas**.

### O guia de boas-vindas

Na primeira vez, um guia abre sozinho. São 7 passos curtos, e você pode voltar a qualquer passo. Nada é salvo antes do final.

1. **Boas-vindas.** Clique em **Continuar**.
2. **Seu nome e sua divulgação.** Conte como gostaria de ser chamada (aparece nas saudações, como *"Boa noite, Ana!"*). Escreva seu nome do jeito que deve aparecer no final das receitas ("Receita escrita por…"). Se quiser, coloque também seu perfil nas redes sociais e a frase de divulgação. A prévia mostra como vai ficar. Pode deixar em branco: a linha simplesmente não aparece.
3. **Chave do YouTube.** Os botões do guia abrem as páginas certas do Google, na ordem. Copie a chave, cole no campo e clique em **Testar**. Apareceu **"Tudo certo ✓"**? Pronto!
4. **Chave da Groq.** Do mesmo jeito: abra a página pelo botão, crie a chave, cole e teste.
5. **Onde guardar e como trabalhar.** Escolha a pasta onde os documentos vão ficar. Recomendamos deixar desligado o "criar sozinho", assim você confere cada receita antes.
6. **Como usar no dia a dia.** Um resumo rapidinho.
7. **Tudo pronto!** Confira o resumo e clique em **Salvar e começar**. Quer deixar os documentos com a sua cara? **Salvar e abrir os modelos** abre os modelos com um passo a passo.

> 🔒 As chaves funcionam como senhas do programa. Não mande para ninguém. Elas ficam guardadas só no seu computador.

## Como usar no dia a dia

1. **Abra o programa** pelo atalho. A data de hoje já aparece embaixo do título.
2. **Copie o e-mail** com os links: no e-mail, aperte **Ctrl+A** (seleciona tudo) e depois **Ctrl+C** (copia).
3. No programa, clique em **Colar do e-mail**. Pode colar o e-mail inteiro, com saudação e tudo: o programa encontra os vídeos e ignora os repetidos.
4. Clique no botão grande, **Buscar receitas**. Um quadro mostra o andamento, e as receitas vão aparecendo na lista.
5. **Confira cada receita.** Clique numa receita para abrir o quadro de conferência:
   - à esquerda, a descrição do vídeo, com as linhas usadas pintadas de **verde**;
   - à direita, os ingredientes, que você pode corrigir à vontade (um por linha);
   - na dúvida, clique em **Abrir vídeo**.
   
   Está tudo certo? Clique em **Conferi e aprovo**. O programa já pula para a próxima.
6. Quando terminar, clique em **Criar documentos**, no canto de baixo. Os arquivos do Word ficam na sua pasta, separados por dia. O botão **Abrir pasta das receitas** leva direto até eles (no Google Drive, se você usa o Drive).
7. Dê **dois cliques** numa receita para abrir o documento e escrever o modo de preparo.

### Mudar o dia

Cada dia tem a sua lista de receitas e a sua pasta de documentos. Normalmente o programa abre no dia de hoje, mas você pode trabalhar em outro dia, por exemplo para **organizar hoje as receitas de amanhã** ou terminar as de ontem:

1. Clique na **data**, embaixo do título *Receitas de hoje* (ou em **⋯ → Escolher outro dia…**).
2. No calendário, clique no dia que quiser. Os dias que já têm receitas aparecem marcados.
3. O título muda para *Receitas do dia* e tudo o que você buscar e criar fica guardado naquele dia, na pasta dele.
4. Para voltar, clique em **Voltar para hoje**, ao lado da data.

As saudações e os temas das datas especiais sempre seguem a data de verdade do computador, mesmo quando você está olhando outro dia.

### O que as etiquetas querem dizer

Cada receita ganha uma etiqueta colorida, com o motivo escrito logo abaixo:

| Etiqueta | Quer dizer |
|---|---|
| 🟢 **Pronta** | A lista foi encontrada direitinho. |
| 🟡 **Dê uma olhadinha** | Quase tudo certo, mas vale conferir algum detalhe (o motivo está escrito no cartão). |
| 🔴 **Precisa de você** | Faltou alguma coisa. Clique na receita e depois em **Entender o problema**. |
| ⏳ **Na fila** / **Buscando…** | Ainda está sendo lida. |

### Errou? Dá para desfazer

Tirou uma receita da lista ou clicou em **Limpar lista** sem querer? Aparece um aviso no cantinho de baixo com o botão **Desfazer**. Passou o tempo do aviso? Abra o menu **⋯** (no canto de cima) e escolha **Trazer de volta a lista apagada**.

Os documentos do Word **nunca** são apagados pelo programa.

### "CONFERIR LISTA" no documento

Se você ligou o modo automático, os documentos com alguma dúvida recebem o aviso **CONFERIR LISTA** antes dos ingredientes. É só um lembrete. Para resolver: corrija a lista no programa e clique em **Atualizar documento** (feche o Word antes). Só os ingredientes mudam no documento, e uma cópia de segurança é guardada antes.

### Quando algo dá errado em algumas receitas

No fim da busca, o quadro de resumo mostra o botão **Tentar de novo as que deram erro**: só as receitas com problema são buscadas outra vez. Se o limite de uso do dia acabou, no dia seguinte o programa pergunta se você quer tentar de novo as receitas que pararam.

Quer o documento de uma receita só? Abra o menu **⋯** e escolha **Criar só o documento desta receita**. Para mandar a receita para alguém, **⋯ → Mais opções → Salvar esta receita em PDF** cria um PDF ao lado do documento (usa o Word, ou o LibreOffice se não tiver Word).

### Copiou links? O programa avisa

Quando você copia um e-mail ou links de receitas e abre (ou volta para) o programa, aparece um aviso: *"Encontrei 2 receitas na sua área de transferência. Deseja adicioná-las à lista?"*. **Adicionar à lista** coloca os links no quadro; a busca só começa quando você clicar em **Buscar receitas**. O mesmo texto copiado nunca é oferecido duas vezes. Dá para desligar em **Configurações → Rotina**.

### Receitas esperando de outros dias

Se quiser, o programa pode lembrar você de receitas da última semana que ainda esperam conferência: ligue em **Configurações → Rotina → Avisar quando ficar receita de outro dia esperando conferência**. O aviso aparece no cantinho, no máximo uma vez por dia; clique em **Ver** para ir até aquele dia. Ele vem desligado e nunca aparece no modo automático.

### Vídeos sem a lista na descrição

Quando a descrição não tem os ingredientes, o programa procura nas **legendas** e, se você deixar, **ouve o vídeo** (a *transcrição automática*): ele baixa só o áudio, manda para a Groq escrever o que foi falado, compara com as legendas e confere a lista com uma segunda leitura. O cartão mostra o andamento ("Ouvindo o vídeo…", "Conferindo a lista…"). Essas listas sempre ficam para você conferir, porque a fala é menos confiável que uma lista escrita.

A primeira vez que um vídeo vier sem a lista, o programa pergunta **uma vez só** se pode usar a transcrição automática (recomendado para melhor qualidade). Se você disser que sim, ele baixa duas peças extras (cerca de 60 MB, uma vez só), ouve na hora os vídeos que ficaram sem lista e, daí em diante, faz isso sozinho, sem perguntar de novo. As peças são conferidas antes de usar e, se alguma estragar (um download interrompido, por exemplo), o programa baixa de novo sozinho. Dá para mudar em **Configurações → Inteligência artificial → Quando a descrição não tiver a lista**.

### Achar uma receita de outro dia

Aperte **Ctrl+F** (ou **⋯ → Procurar receitas…**). Sem escrever nada, aparecem as receitas desta semana. Escreva parte do nome, do canal ou de um ingrediente (acentos não importam) e dê dois cliques no resultado: o programa abre aquele dia já com a receita escolhida.

### Quanto tempo você economizou

No fim de cada busca, o quadro de resumo mostra uma estimativa: *"Você economizou cerca de 18 minutos nesta lista."* A conta é feita para menos: ela considera o tempo de abrir o vídeo, ler ou ouvir os ingredientes, digitá-los e montar o documento, e desconta o tempo do programa e da sua conferência.

Em **⋯ → Estatísticas** você vê o total da semana, do mês, do ano ou de todo o período: quantas receitas foram organizadas, o tempo economizado, os canais que mais aparecem e as palavras mais comuns nas receitas. Clique numa barra para ver aquelas receitas. Esses números ficam só no seu computador.

### Datas especiais

Nas semanas de **Natal**, **Ano Novo**, **Páscoa**, **Dia das Mães** e **Festa Junina**, o programa ganha cores e enfeites suaves no alto da janela (neve, brilhos, pétalas, coraçõezinhos ou bandeirinhas) e uma saudação especial, como *"Feliz Natal, Ana!"*. Os enfeites param enquanto o programa busca receitas e ficam parados com **Menos animação**. Prefere sem? **Configurações → Aparência → Desativar temas especiais (não recomendado)**.

### Pausar e fechar

- **Pausar** para a busca em poucos segundos. Para continuar, clique de novo em **Buscar receitas**.
- Se fechar a janela no meio de uma busca, o programa oferece **pausar e fechar sozinho** assim que terminar. Nada se perde.

### Atualizações

Quando sair uma versão nova, o programa mostra a janela **Atualização encontrada**, com um resumo do que mudou. Clique em **Atualizar agora**: ele baixa, confere se o arquivo chegou perfeito, instala e abre de novo sozinho. Seus ajustes, chaves e histórico ficam exatamente como estão. Se preferir, clique em **Depois**.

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
  | Data | `{data}` | a data do dia |
  | Ingredientes | `{ingredientes}` | a lista de ingredientes (fica sozinha na linha) |
  | Espaço do preparo | `{preparo}` | uma linha vazia para escrever no Word |
  | Seu nome | `{autor}` | o seu nome |
  | Perfil | `{perfil}` | o seu perfil nas redes |
  | Frase de divulgação | `{divulgacao}` | a frase de divulgação |

  As linhas com o seu nome, o perfil ou a frase somem sozinhas enquanto eles estiverem vazios em Configurações.
- **Letras**: para cada seção, escolha *Como veio*, *TUDO MAIÚSCULO*, *tudo minúsculo*, *Primeira letra maiúscula* ou *Primeira letra sempre maiúscula*. Para mudar só um pedaço, selecione o texto e clique em **MAIÚSCULAS**, **minúsculas**, **Primeira maiúscula** ou **Sempre maiúscula**: o programa coloca marcas como `{MAIÚSCULAS}…{/MAIÚSCULAS}` em volta. O link do vídeo e o perfil nunca mudam.
- **Aparência** (segunda aba): letra, tamanho, negrito, itálico, sublinhado, alinhamento, espaço entre linhas, lista com marcadores ou numerada, cor das letras e cor de fundo.
- **Prévia**: mostra na hora como fica, com uma receita de exemplo. Em telas largas ela fica ao lado; em telas menores, na aba **Prévia**. **Ver no Word** abre uma amostra de verdade.

A janela cabe em telas pequenas (1366×768), também com o texto do Windows aumentado para 125% ou 150%.

As mudanças são guardadas sozinhas, e **Desfazer** / **Refazer** (ou Ctrl+Z / Ctrl+Y) voltam atrás. Documentos que já existem não mudam.

### Mudar os ajustes

Clique em **Configurações**, no canto de cima:

- **Rotina:** seu nome no final das receitas, a pasta dos documentos, o modo automático.
- **Documentos:** o modelo do documento, o perfil e a frase de divulgação.
- **Aparência:** como você gostaria de ser chamada, tema (automático, claro ou escuro), **tamanho das letras**, alto contraste, menos animação, miniaturas dos vídeos e os **temas das datas especiais**.
- **Chaves:** as chaves do YouTube e da Groq.
- **Google Drive:** copiar os documentos para o Google Drive. Se o Google Drive para computador estiver instalado, o programa encontra a pasta sozinho: clique em **Usar esta pasta** e depois em **Testar envio**.
- **Atualizações:** verificação automática de versões novas.
- **Inteligência artificial:** o que fazer quando a descrição não tem a lista (legendas e ouvir o vídeo) e as leituras. **Avançado:** opções técnicas. Normalmente não é preciso mexer.

## Se algo der errado

Quando algo não sai como esperado, o programa explica com calma **o que aconteceu**, **por que isso costuma acontecer** e **o que tentar agora**, com um botão para tentar de novo. Alguns casos comuns:

| O que aconteceu | O que fazer |
|---|---|
| O programa não abre | Baixe e rode o [instalador mais recente](https://github.com/lkotlarenko/esquematizador/releases/latest/download/Esquematizador-Instalador-Windows.exe) por cima. Seus ajustes e receitas continuam guardados. |
| "A chave não foi aceita" | Abra **Configurações → Chaves**, cole a chave de novo e salve. |
| "O serviço pediu uma pausa" | Espere alguns minutos e clique em **Tentar novamente**. |
| "Sem conexão com a internet" | Confira a internet e tente de novo. |
| Uma receita ficou com **Precisa de você** | Clique nela e depois em **Entender o problema**. |
| "Não consegui salvar no computador" | Feche o documento no Word e confira se há espaço no computador. |

Precisa de ajuda? Na janela do erro, clique em **Mostrar detalhes técnicos** e mande uma foto da tela para quem cuida do programa.

## Seus dados

- Tudo o que você configura fica **só no seu computador**, num arquivo cuidado pelo próprio programa. Você nunca precisa abrir nem editar arquivos.
- O programa só se conecta ao YouTube (para ler as descrições), à Groq (para separar os ingredientes), ao GitHub (para procurar atualizações) e, se você ativar, ao Google Drive. A verificação de atualizações e as miniaturas podem ser desligadas em **Configurações**. Detalhes em [PRIVACY.md](PRIVACY.md).

<p align="center"><br>Criado com 💜 pela Elly</p>

---

# Developer guide

Everything below is for people working on the code. The app's interface and messages are in Brazilian Portuguese on purpose: keep user-facing text in warm, plain Portuguese, without technical jargon.

## Quick start

Requires Python 3.10+ with Tk (`python3-tk` on Debian/Ubuntu, `tk` on Arch).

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
ruff check . && ruff format --check .
```

- **Unit tests** (`tests/test_*.py`) are offline: every network call is mocked, thumbnails are disabled, and the "automatic" theme is pinned to light (see `tests/__init__.py`).
- **GUI tests** (`tests/gui_*.py`) drive the real Tk window end to end with mocked services. `tests/test_gui.py` runs each one in its own process; each can also run alone (`python -m tests.gui_experience`).
- **Plain-language guard**: `tests/test_plain_language.py` fails if user-facing strings contain jargon (HTTP, JSON, API, traceback, exception, timeout, rate limit, raw codes…). Model prompts live in `receitas/domain/prompts.py`, which is exempt; labels copied verbatim from external websites are wrapped in `on_site()`.
- **Privacy guard**: `tests/test_privacy.py` fails if personal names, specific sites or local machine paths appear anywhere in the repo. Forbidden words are stored only as SHA-256 hashes.

CI (`.github/workflows/ci.yml`) runs ruff, then the full suite on Ubuntu (Python 3.10 and 3.13, GUI under Xvfb) and on Windows (Python 3.12), then builds the distributable ZIP as an artifact.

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
git tag v3.2.0
git push origin v3.2.0
```

`.github/workflows/release.yml` checks the tag against the code version and the changelog, runs the full CI, builds the three installers (signing the Windows ones through SignPath when configured), writes one `SHA256SUMS.txt` for everything, and publishes the GitHub Release (Portuguese notes first, generated technical list after a `---` line).

## How the updater works

- On startup (5 s later, in the background, at most once every 20 h) an installed copy asks the GitHub API for the latest release. **Depois** snoozes that version for a day; **Configurações → Atualizações** turns the automatic check off.
- **Atualizar agora** downloads the file that matches how this copy was installed (`receitas/update/installer.py`, `install_kind()`), into the user-data folder, and verifies it against `SHA256SUMS.txt` before anything changes:

| Installed as | Update |
|---|---|
| Windows installer | A hidden PowerShell runs the new installer with `/VERYSILENT /RELAUNCH=1 /LOG=…`; Inno closes the app, upgrades in place and reopens it. If the installer fails (Inno rolls back), the helper reopens the old version with `--update-failed <code>`, which shows the friendly error; the log is `<dados>/atualizacao/instalacao.log`. |
| AppImage | Replaces the AppImage file (old one kept as `.anterior` until the new version has started) and reopens after the app exits. |
| macOS `.app` | Mounts the `.dmg`, swaps the `.app` with a backup (restored on failure, removed once the new version starts) and reopens it; if the image can't be mounted the old app reopens. |
| Old ZIP (`.pyz`) | On Windows it moves to the installer ("Nova forma de instalar"). Since 3.3 releases have no ZIP, so ZIP copies on Mac/Linux get a "Baixe a versão nova" window pointing to the download page. |

- Downloaded installers are deleted at the next start; the update folder never grows.

- Settings, keys, templates and history live in the user-data folder and are never touched by an install, update or uninstall.

## Architecture

```
__main__.py              startup wrapper: friendly error message + startup.log; --check, --apply-update
receitas/
  errors.py              plain-language catalog: every failure kind → what happened / why / what to try
  config/                user configuration (defaults, validation + migration, config.json store)
  domain/                pure logic, no I/O
    parsing.py           find YouTube links + recipe names in pasted e-mail text
    extraction.py        strict JSON selection, quote-level evidence validation
    prompts.py           instructions sent to the AI model (not user-facing)
    audit.py language.py models.py
    review.py            card states (Pronta / Dê uma olhadinha / Precisa de você) and export rules
    spoken.py            ingredients from speech: number words, clean-line check, filler trimming, token budget
    arrange.py           mixes ingredient order so it looks mixed (local, after both readings)
  documents/             Word output
    templates.py         template schema (sections + styles), the built-in model, JSON library, 3.1 migration
    template.py          fills a template with one recipe → styled paragraphs (shared by Word, preview)
    casing.py            letter case per section and {MAIÚSCULAS}…{/MAIÚSCULAS}-style wrapping tags
    writer.py            paragraphs → .docx, ingredient bookmark; never overwrites
    updater.py           "Atualizar documento": finds the list by bookmark (or 3.1 headings), atomic swap
    formatting.py        social/link helpers, legacy settings migration
  services/              network adapters: http (retries, cooldowns, cancellation, error kinds),
                         youtube, groq, drive, transcript, keys
    listen.py            no-list fallback: captions + audio (yt-dlp) → Groq Whisper → dual-source reading + Qwen check
    components.py        yt-dlp/Deno downloaded on first use, SHA-256 verified, self-updating (user data)
  storage/               atomic files, per-row history recovery, single-instance lock
  system/                open files, taskbar identity
  update/                release lookup, per-install-type updates, apply (swap + rollback)
installer/               PyInstaller spec, Inno Setup script, AppImage files, build.py
docs/                    the website (index.html, styles.css, site.js; published by .github/workflows/pages.yml) and TESTING.md
  ui/
    app.py               App: startup, list state, controls, closing (the mixins below do the rest)
    history.py           days: load/save, drafts, "Limpar lista" and its undo
    review.py            review panel: open, edit, approve, previews, the video
    summary.py           after a batch: summary card, retry failed recipes, daily-limit retry offer
    stats_window.py      Estatísticas window; charts.py draws its ranked/split bars (domain/stats.py does the math)
    layout.py            the "Hoje" screen: paste card, progress/summary cards, list + review panel
    cards.py             RecipeCard / RecipeList and the thumbnail cache
    theme.py assets.py   palette, Pillow-drawn rounded shapes and icons, light/dark/high contrast
    system_theme.py      follows the computer's light/dark setting
    feedback.py          toasts, themed questions, the three-part error window
    workers.py           background jobs and the event pump
    template_editor.py   template manager, section editor, wildcard chips, undo/redo, drag-to-reorder
    doc_preview.py       page-like document preview and the "Ver no Word" samples
    settings_window.py wizard.py dialogs.py updates.py launcher.py
```

**Data flow.** Pasted text goes through `parsing.parse_email` and becomes one row per video. A background worker fetches the YouTube metadata. Next, `services.groq.extract` asks the model for line and quote pairs, and `domain.extraction.validate_selection` accepts only quotes that appear word for word in the description. An optional audit pass follows, then glossary, lowercase and shuffle. Approved rows go to `documents.writer.save_document`, and optionally to Drive. Workers never touch Tk: they push events onto a queue that the UI polls every 80 ms, and each finished row is checkpointed to `days/<date>.json` immediately.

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

1. Branch from `main`, keep commits focused, and open a pull request. CI must pass.
2. Never commit personal names, specific websites or handles, real API keys or local paths. Use generic placeholders (`@seu_perfil`, `https://exemplo.com/...`) and synthetic video IDs in tests.
3. Keep network and file I/O off the Tk thread. Show problems through `receitas/errors.py` kinds and `ui/feedback.py`, never raw exceptions.
4. Add or update tests with every behavior change; GUI changes should extend a `tests/gui_*.py` script.
