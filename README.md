# Esquematizador de Receitas ♡

Você cola o e-mail com os links das receitas do YouTube, e o programa prepara um documento do Word para cada uma, já com o link do vídeo, o nome do canal e a lista de ingredientes. Depois é só abrir e escrever o modo de preparo.

Você continua no comando: o programa mostra tudo lado a lado para você conferir, e nada é publicado sozinho.

<p align="center">
  <a href="https://github.com/lkotlarenko/esquematizador/releases/latest"><b>⬇️ Baixar a versão mais recente</b></a>
</p>

**Sumário**

- [Como instalar](#como-instalar) — só na primeira vez
- [Como usar no dia a dia](#como-usar-no-dia-a-dia)
- [Se algo der errado](#se-algo-der-errado)
- [Developer guide](#developer-guide) — technical setup, architecture and tests (in English)

---

# Guia de uso

## O que você vai precisar

- Um computador com **Windows**. (Também funciona no Mac e no Linux, veja a dica no final da instalação.)
- **Internet**.
- Uma **conta Google** (a mesma do Gmail serve) e uma **conta na Groq**, um serviço de inteligência artificial com plano gratuito. Não se preocupe: o próprio programa ensina a criar as duas chaves, com calma, passo a passo.
- Uns 20 minutinhos na primeira vez. Depois disso, é só abrir e usar.

## Como instalar

### 1. Baixe o programa

1. Clique aqui: **[⬇️ Baixar a versão mais recente](https://github.com/lkotlarenko/esquematizador/releases/latest)**.
2. Na página que abrir, desça até a parte **Assets** e clique no arquivo que começa com **Esquematizador_de_Receitas** e termina em **.zip**.
3. O arquivo vai para a sua pasta **Downloads**.

### 2. Abra o arquivo baixado

1. Abra a pasta **Downloads**. (Ela fica no Explorador de Arquivos: aquele ícone de pastinha amarela na barra de baixo.)
2. Clique com o **botão direito** do mouse no arquivo **Esquematizador_de_Receitas** e escolha **Extrair tudo…**.
3. Na janela que aparecer, clique em **Extrair**. Uma pasta nova vai se abrir, com o programa dentro.

> 💡 Se preferir guardar o programa em outro lugar, como em **Documentos**, mova essa pasta para lá agora, antes de abrir.

### 3. Abra o programa pela primeira vez

1. Dentro da pasta, dê **dois cliques** em **Abrir.bat**.
2. Uma janela preta aparece e prepara tudo sozinha. Na primeira vez, isso pode levar alguns minutos. Pode ir pegar um café ☕
   - Se aparecer a pergunta **"Instalar Python automaticamente?"**, aperte a tecla **S** e depois **Enter**. O Python é o motor do programa: é gratuito e oficial.
   - Se o Windows perguntar se pode fazer alterações, clique em **Sim**.
3. Quando terminar, a janela do Esquematizador abre sozinha.

> 💡 Se o Windows mostrar **"O Windows protegeu o computador"**, clique em **Mais informações** e depois em **Executar assim mesmo**. Isso aparece com programas novos e é normal.
>
> 🍎 **Mac ou Linux?** Depois de extrair, abra o Terminal dentro da pasta e digite `bash run.sh`.

### 4. O guia de boas-vindas

Na primeira vez, um guia abre sozinho. São 7 passos curtos, e você pode voltar a qualquer passo. Nada é salvo antes do final.

1. **Boas-vindas.** Clique em **Continuar**.
2. **Seu nome e sua divulgação.** Escreva seu nome do jeito que deve aparecer no final das receitas ("Receita escrita por…"). Se quiser, coloque também seu perfil nas redes sociais e a frase de divulgação. A prévia mostra como vai ficar. Pode deixar em branco: a linha simplesmente não aparece.
3. **Chave do YouTube.** Os botões do guia abrem as páginas certas do Google, na ordem. Copie a chave, cole no campo e clique em **Testar**. Apareceu **"Tudo certo ✓"**? Pronto!
4. **Chave da Groq.** Do mesmo jeito: abra a página pelo botão, crie a chave, cole e teste.
5. **Onde guardar e como trabalhar.** Escolha a pasta onde os documentos vão ficar. Recomendamos deixar desligado o "criar sozinho", assim você confere cada receita antes.
6. **Como usar no dia a dia.** Um resumo rapidinho.
7. **Tudo pronto!** Deixe marcado **Criar um atalho na Área de Trabalho** e clique em **Salvar e começar**.

Daqui em diante, abra o programa pelo **atalho na Área de Trabalho**. 🎉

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
6. Quando terminar, clique em **Criar documentos**, no canto de baixo. Os arquivos do Word ficam na sua pasta, separados por dia.
7. Dê **dois cliques** numa receita para abrir o documento e escrever o modo de preparo.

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

### Pausar e fechar

- **Pausar** para a busca em poucos segundos. Para continuar, clique de novo em **Buscar receitas**.
- Se fechar a janela no meio de uma busca, o programa oferece **pausar e fechar sozinho** assim que terminar. Nada se perde.

### Atualizações

Quando sair uma versão nova, o programa mostra a janela **Atualização encontrada**, com um resumo do que mudou. Clique em **Atualizar agora**: ele baixa, confere, instala e abre de novo sozinho. Seus ajustes, chaves e histórico ficam exatamente como estão. Se preferir, clique em **Depois**.

Em **Configurações → Atualizações** você pode desligar a verificação automática ou procurar uma versão nova na hora.

### Atalhos de teclado

| Teclas | O que fazem |
|---|---|
| Ctrl+Enter | Começa a busca |
| Ctrl+S | Salva a correção da receita |
| F1 | Abre o guia "Como usar" |

### Mudar os ajustes

Clique em **Configurações**, no canto de cima:

- **Rotina:** seu nome no final das receitas, a pasta dos documentos, o modo automático.
- **Documentos:** marcadores na lista, links clicáveis, perfil e frase de divulgação.
- **Aparência:** tema (automático, claro ou escuro), **tamanho das letras**, alto contraste.
- **Chaves:** as chaves do YouTube e da Groq.
- **Google Drive:** copiar os documentos para o Google Drive.
- **Atualizações:** verificação automática de versões novas.
- **Inteligência artificial** e **Avançado:** opções técnicas. Normalmente não é preciso mexer.

## Se algo der errado

Quando algo não sai como esperado, o programa explica com calma **o que aconteceu**, **por que isso costuma acontecer** e **o que tentar agora**, com um botão para tentar de novo. Alguns casos comuns:

| O que aconteceu | O que fazer |
|---|---|
| O programa não abre | Dê dois cliques em **Abrir.bat**, dentro da pasta do programa. Se continuar, abra **Diagnostico.bat** e mande uma foto da tela para quem cuida do programa. |
| "A chave não foi aceita" | Abra **Configurações → Chaves**, cole a chave de novo e salve. |
| "O serviço pediu uma pausa" | Espere alguns minutos e clique em **Tentar novamente**. |
| "Sem conexão com a internet" | Confira a internet e tente de novo. |
| Uma receita ficou com **Precisa de você** | Clique nela e depois em **Entender o problema**. |
| "Não consegui salvar no computador" | Feche o documento no Word e confira se há espaço no computador. |

Precisa de ajuda? Na janela do erro, clique em **Mostrar detalhes técnicos** e mande uma foto da tela para quem cuida do programa.

## Seus dados

- Tudo o que você configura fica **só no seu computador**, num arquivo cuidado pelo próprio programa. Você nunca precisa abrir nem editar arquivos.
- O programa só se conecta ao YouTube (para ler as descrições), à Groq (para separar os ingredientes), ao GitHub (para procurar atualizações) e, se você ativar, ao Google Drive.

<p align="center"><br>Criado com ❤️ por Elly</p>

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

## Releasing a new version

1. Bump `__version__` in `receitas/__init__.py` (semantic versioning: `MAJOR.MINOR.PATCH`).
2. Add a `## [X.Y.Z] — YYYY-MM-DD` section at the top of `CHANGELOG.md`, in plain Portuguese. This exact text is shown in the in-app **Atualização encontrada** window.
3. Commit, then tag and push:

```bash
git tag v3.1.0
git push origin v3.1.0
```

`.github/workflows/release.yml` checks that the tag matches the code version and that the changelog has the entry, runs the full CI, builds `Esquematizador_de_Receitas_X.Y.Z.zip` plus `SHA256SUMS.txt`, and publishes a GitHub Release: Portuguese notes first, GitHub's generated technical list after a `---` line.

## How the updater works

- On startup (5 s later, in the background, at most once every 20 h, and only when running from the packaged `.pyz`) the app asks the GitHub API for the latest release. **Depois** snoozes that version for a day. **Configurações → Atualizações** can turn the automatic check off.
- **Atualizar agora** (`receitas/update/installer.py`): download to `.update/*.part` → verify SHA-256 against `SHA256SUMS.txt` → unpack (flat archive only) → `pip install` if `requirements*.txt` changed → trial start of the new `.pyz --check`. Any failure leaves the installed version untouched.
- The app then saves, starts `new.pyz --apply-update <staging> <install dir> <pid>` and closes. `receitas/update/apply.py` waits for the old process to exit, backs up each file, copies the new ones in atomically, restores the backup if anything fails, and reopens the app.
- Settings, keys and history live in the user-data folder and are never touched by an update.

## Architecture

```
__main__.py              startup wrapper: friendly error message + startup.log; --check, --shortcut, --apply-update
receitas/
  errors.py              plain-language catalog: every failure kind → what happened / why / what to try
  config/                user configuration (defaults, validation + migration, config.json store)
  domain/                pure logic, no I/O
    parsing.py           find YouTube links + recipe names in pasted e-mail text
    extraction.py        strict JSON selection, quote-level evidence validation
    prompts.py           instructions sent to the AI model (not user-facing)
    audit.py language.py models.py
    review.py            card states (Pronta / Dê uma olhadinha / Precisa de você) and export rules
  documents/             Word output (template, formatting, writer, safe ingredient updater)
  services/              network adapters: http (retries, cooldowns, cancellation, error kinds),
                         youtube, groq, drive, transcript, keys
  storage/               atomic files, per-row history recovery, single-instance lock
  system/                desktop shortcut, open files
  update/                release lookup, installer (download/verify/stage/trial), apply (swap + rollback)
  ui/
    app.py               App: days, recipe cards, review panel, toasts with undo
    layout.py            the "Hoje" screen: paste card, progress/summary cards, list + review panel
    cards.py             RecipeCard / RecipeList and the thumbnail cache
    theme.py assets.py   palette, Pillow-drawn rounded shapes and icons, light/dark/high contrast
    system_theme.py      follows the computer's light/dark setting
    feedback.py          toasts, themed questions, the three-part error window
    workers.py           background jobs and the event pump
    settings_window.py wizard.py dialogs.py updates.py launcher.py
```

**Data flow.** Pasted text goes through `parsing.parse_email` and becomes one row per video. A background worker fetches the YouTube metadata. Next, `services.groq.extract` asks the model for line and quote pairs, and `domain.extraction.validate_selection` accepts only quotes that appear word for word in the description. An optional audit pass follows, then glossary, lowercase and shuffle. Approved rows go to `documents.writer.save_document`, and optionally to Drive. Workers never touch Tk: they push events onto a queue that the UI polls every 80 ms, and each finished row is checkpointed to `days/<date>.json` immediately.

## Configuration

User settings and API keys live in one file, managed only through the UI:

| OS | Location |
|---|---|
| Windows | `%APPDATA%\EsquematizadorReceitas\config.json` |
| Linux / macOS | `~/.config/EsquematizadorReceitas/config.json` |

`config.example.json` documents the shape with placeholders. Older `settings.json` / `keys.env` / `.env` files are migrated automatically on first launch. Environment variables `YOUTUBE_API_KEY` and `GROQ_API_KEY` override saved keys (developer convenience only; never written to the file).

## Building locally

```bash
python scripts/build.py
```

Produces `dist/esquematizador.pyz`, `dist/Esquematizador_de_Receitas_<version>.zip` (the `.pyz`, Windows launchers, `run.sh`, icon, requirements, README and CHANGELOG) and `dist/SHA256SUMS.txt`. Build artifacts are git-ignored.

## Contributing

1. Branch from `main`, keep commits focused, and open a pull request. CI must pass.
2. Never commit personal names, specific websites or handles, real API keys or local paths. Use generic placeholders (`@seu_perfil`, `https://exemplo.com/...`) and synthetic video IDs in tests.
3. Keep network and file I/O off the Tk thread. Show problems through `receitas/errors.py` kinds and `ui/feedback.py`, never raw exceptions.
4. Add or update tests with every behavior change; GUI changes should extend a `tests/gui_*.py` script.
