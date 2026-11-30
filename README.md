# Esquematizador de Receitas ♡

Transforma um e-mail cheio de links de receitas do YouTube em documentos do Word prontos para você terminar de escrever.

O programa lê a descrição de cada vídeo, separa a lista de ingredientes e mostra tudo lado a lado para você conferir. Depois, cria um documento por receita, já com o link do vídeo, o nome do canal e os ingredientes. Você continua no controle: nada é publicado sozinho.

**Sumário**

- [Guia de uso](#guia-de-uso) — para o dia a dia, passo a passo
- [Developer guide](#developer-guide) — technical setup, architecture and tests (in English)

---

# Guia de uso

## O que você vai precisar

- Um computador com **Windows** (também funciona em Mac e Linux, com uma instalação um pouco diferente).
- **Internet**.
- Uma **conta Google** (a mesma do Gmail serve) e uma **conta na Groq**, um serviço de inteligência artificial com plano gratuito. O programa ensina a criar as duas chaves de acesso, passo a passo.
- Uns 20 minutos na primeira vez. Depois disso, é só abrir e usar.

## 1. Instalar

1. Você vai receber um arquivo chamado **Esquematizador_de_Receitas** (termina em `.zip`).
2. Clique nele com o **botão direito** e escolha **Extrair tudo…**. Escolha uma pasta fácil de achar, como **Documentos**, e clique em **Extrair**.
3. Abra a pasta que apareceu e dê **dois cliques** em **Abrir.bat**.
4. Na primeira vez, uma janela preta aparece e prepara o programa sozinha. Pode levar alguns minutos.
   - Se aparecer a pergunta **"Instalar Python automaticamente?"**, aperte **S** e depois **Enter**. O Python é o motor que faz o programa funcionar. É gratuito e oficial.
   - Se o Windows pedir permissão, clique em **Sim**.
5. Quando terminar, a janela do Esquematizador abre sozinha.

> 🍎 **Mac ou Linux?** Extraia o arquivo, abra o Terminal dentro da pasta e digite `bash run.sh`.

> 💡 Se o Windows mostrar "O Windows protegeu o computador", clique em **Mais informações** e depois em **Executar assim mesmo**.

## 2. Primeira abertura: o guia de boas-vindas

Na primeira vez, um guia abre sozinho. Ele tem 7 passos curtos. Você pode voltar a qualquer passo e nada é salvo antes do final.

1. **Boas-vindas.** Clique em **Continuar**.
2. **Seu nome e sua divulgação.**
   - Escreva seu nome do jeito que deve aparecer no final das receitas ("Receita escrita por…").
   - Se quiser, escreva seu perfil nas redes sociais (por exemplo `@seu_perfil`) e a frase de divulgação. A prévia mostra como vai ficar.
   - Pode deixar em branco: a linha simplesmente não aparece nos documentos.
3. **Chave do YouTube.** Siga os botões do guia: eles abrem as páginas certas do Google. Copie a chave, cole no campo e clique em **Testar conexão**. Uma mensagem verde de "conectado" confirma que deu certo.
4. **Chave da Groq.** Do mesmo jeito: abra o site pelo botão, crie a chave, cole e teste.
5. **Sua rotina e arquivos.** Escolha a pasta onde os documentos vão ficar. Escolha também se prefere conferir cada receita antes de gerar (recomendado) ou gerar tudo automaticamente.
6. **Como usar no dia a dia.** Um resumo rápido.
7. **Tudo pronto!** Marque **Criar atalho na Área de Trabalho** e clique em **Salvar e concluir**.

Daqui em diante, abra o programa pelo **atalho na Área de Trabalho**.

> 🔒 As chaves funcionam como senhas do programa. Não envie para ninguém. Elas ficam guardadas só no seu computador.

## 3. Usar no dia a dia

1. **Abra o programa** pelo atalho. A data de hoje já vem escolhida (para outro dia, clique na data no topo).
2. **Copie o e-mail** com os links: selecione o texto do e-mail e aperte **Ctrl+C**.
3. No programa, clique em **Colar e-mail**. Não precisa separar os links: o programa encontra os vídeos e ignora os repetidos. O texto entre parênteses depois de cada link vira o nome da receita.
4. Clique em **Buscar ingredientes**. As receitas aparecem na lista da esquerda e vão sendo preenchidas.
5. **Confira cada receita.** Clique em uma receita da lista:
   - No meio fica a **descrição original do vídeo**, com as linhas usadas em destaque.
   - À direita ficam os **ingredientes**, que você pode corrigir à vontade.
   - Se tiver dúvida, clique em **Abrir vídeo**.
   - Está tudo certo? Clique em **✓ Conferi e aprovo**. O programa pula para a próxima receita.
6. Clique em **Gerar aprovadas**. Os documentos são criados na sua pasta, separados por dia (por exemplo `25-11-26`).
7. Dê **dois cliques** numa receita para abrir o documento no Word e terminar de escrever o modo de preparo.

### O que os símbolos da lista significam

| Símbolo | Significado |
|---|---|
| ○ | Aguardando a busca |
| … | Buscando agora |
| • | Ingredientes encontrados, falta conferir |
| ! | Precisa de atenção: clique em **Detalhes** para saber o motivo |
| ✓ | Conferida ou documento criado |

### "CONFERIR LISTA:" no documento

No modo automático, quando o programa não tem certeza dos ingredientes, ele escreve **CONFERIR LISTA:** em vermelho antes da lista. É só um lembrete para você olhar com calma. Para resolver, corrija a lista no programa e clique em **Atualizar documento**.

### Corrigir um documento que já foi criado

1. **Feche o documento no Word.**
2. No programa, selecione a receita, corrija os ingredientes e clique em **Atualizar documento**.
3. Só a lista de ingredientes é trocada. O modo de preparo e o resto do texto ficam como estavam, e o programa guarda uma cópia de segurança antes.

### Pausar e fechar

- **Pausar** interrompe a busca em poucos segundos. Para continuar, clique de novo em **Buscar ingredientes**.
- Se fechar a janela no meio de uma busca, o programa pergunta se pode **pausar e fechar sozinho** assim que terminar. Nada se perde.

### Atalhos de teclado

| Teclas | O que fazem |
|---|---|
| Ctrl+Enter | Começa a busca |
| Ctrl+S | Salva a correção da receita |
| F1 | Abre o guia "Como usar" |

## 4. Mudar os ajustes

Clique em **Configurações** (no canto de cima):

- **Rotina:** seu nome no crédito, pasta dos documentos, modo automático.
- **Documentos:** marcadores na lista, links clicáveis, perfil e frase de divulgação.
- **Aparência:** tema claro ou escuro, **tamanho do texto**, alto contraste.
- **IA e revisão** e **Avançado:** opções técnicas. Normalmente não é preciso mexer.
- **Google Drive:** copiar os documentos automaticamente para o Google Drive.

Quer refazer o guia de boas-vindas? Clique em **Como usar → Introdução guiada**.

## 5. Se algo der errado

| O que aconteceu | O que fazer |
|---|---|
| O programa não abre | Dê dois cliques em **Abrir.bat**, dentro da pasta do programa. Se ainda não abrir, use **Diagnostico.bat** e envie o que aparecer para quem cuida do programa. |
| "Chave de API inválida" | Abra **Configurações → Avançado**, cole a chave de novo e salve. |
| "Limite temporário da API" | Espere alguns minutos e tente de novo. Se acontecer sempre, em **Configurações → IA e revisão** diminua "Receitas simultâneas". |
| Uma receita ficou com erro | Selecione a receita e use **Mais opções → Refazer extração**. |
| "Documento não atualiza" | Feche o documento no Word e tente de novo. |
| Apaguei a lista sem querer | **Mais opções → Restaurar última lista limpa**. |
| Uma mensagem fala de "dados recuperados" | O programa encontrou um arquivo com problema, guardou uma cópia e continuou com o resto. Normalmente não é preciso fazer nada. |

## Seus dados

- Tudo o que você configura fica **só no seu computador**, num arquivo cuidado pelo próprio programa. Não é preciso abrir nem editar nenhum arquivo.
- O programa só se conecta ao YouTube (para ler as descrições), à Groq (para separar os ingredientes) e, se você ativar, ao Google Drive.
- Para ver a pasta de dados: **Mais opções → Abrir pasta de dados e logs**.

<p align="center"><br>Criado com ❤️ por Elly</p>

---

# Developer guide

Everything below is for people working on the code. The app's UI and messages are in Brazilian Portuguese on purpose: keep user-facing strings in Portuguese and plain language.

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

- **Unit tests** (`tests/test_*.py`) are offline: every network call is mocked.
- **GUI tests** (`tests/gui_*.py`) drive the real Tk window end to end with mocked services. `tests/test_gui.py` runs them under pytest; each one can also run alone (`python -m tests.gui_smoke`).
- **Privacy guard**: `tests/test_privacy.py` fails if personal names, specific sites or local machine paths appear anywhere in the repo. The forbidden words are stored only as SHA-256 hashes.

CI (`.github/workflows/ci.yml`) runs ruff, then the full suite on Ubuntu (Python 3.10 and 3.13, GUI under Xvfb) and on Windows (Python 3.12), then builds the distributable ZIP as an artifact.

## Architecture

```
__main__.py              startup wrapper: friendly error dialog + startup.log, never a raw traceback
receitas/
  config/                user configuration
    defaults.py          default settings (personal fields empty)
    schema.py            validation + migration; a bad value resets only itself
    store.py             config.json in the user-data folder, legacy migration
    validation.py        input checks for the wizard/Settings, atomic save
  domain/                pure logic, no I/O
    parsing.py           find YouTube links + recipe names in pasted e-mail text
    extraction.py        AI prompt, strict JSON schema, quote-level evidence validation
    audit.py             reconcile the second-model audit, lowercase, section-aware shuffle
    language.py          conservative English→PT-BR glossary
    models.py            curated Groq models and reasoning effort
    review.py            warning/export rules and status summaries
  documents/             Word output
    template.py          default template and $Placeholder$ rendering
    formatting.py        bullets, hyperlinks, social/credit lines, legacy template migration
    writer.py            create .docx (never overwrites)
    updater.py           replace only the ingredient block of an existing .docx, with backup
  services/              network adapters (no Tk)
    http.py              retries, per-model 429 cooldowns, cancellation, friendly errors
    youtube.py groq.py drive.py transcript.py keys.py
  storage/
    files.py             atomic writes, exclusive publish, safe file names
    recovery.py          per-row history recovery, quarantine, diagnostics, single-instance lock
  system/                OS integration (desktop shortcut, open files)
  ui/                    Tkinter
    app.py               App: days, recipe list, review editor
    theme.py layout.py workers.py settings_window.py   mixins composed into App
    wizard.py dialogs.py launcher.py
```

**Data flow.** Pasted text goes through `parsing.parse_email` and becomes one row per video. A background worker (`ui/workers.py`) then fetches the YouTube metadata. Next, `services.groq.extract` asks the model for line and quote pairs, and `domain.extraction.validate_selection` accepts only quotes that appear word for word in the description. An optional audit pass follows, then glossary, lowercase and shuffle. Approved rows go to `documents.writer.save_document`, and optionally to Drive.

Workers never touch Tk directly: they push events onto a queue, and the UI polls it every 80 ms. Each finished row is checkpointed to `days/<date>.json` immediately. Pausing sets a `threading.Event` that the HTTP layer checks between attempts and during backoff.

## Configuration

User settings and API keys live in one file, managed only through the UI:

| OS | Location |
|---|---|
| Windows | `%APPDATA%\EsquematizadorReceitas\config.json` |
| Linux / macOS | `~/.config/EsquematizadorReceitas/config.json` |

`config.example.json` documents the shape with placeholders. On first launch after an update, the old `settings.json`, `keys.env` and `.env` files are migrated automatically and renamed to `*.migrado-*`. Environment variables `YOUTUBE_API_KEY` and `GROQ_API_KEY` override saved keys (developer convenience only; they are never written to the file). The same folder holds daily history (`days/`), drafts, backups and logs.

## Building a release

```bash
python scripts/build.py
```

This produces `dist/esquematizador.pyz` (a zipapp of `__main__.py` and `receitas/`) and `dist/Esquematizador_de_Receitas_<version>.zip`, which contains the `.pyz`, the Windows launchers (`Abrir.bat`, `Instalar.bat`, `Criar atalho.bat`, `Diagnostico.bat`), `run.sh`, the icon and the requirements files. Bump `receitas/__init__.py` before building. Build artifacts are git-ignored.

## Contributing

1. Branch from `main`, keep commits focused, and open a pull request. CI must pass.
2. Never commit personal names, specific websites or handles, real API keys or local paths. Use generic placeholders (`@seu_perfil`, `https://exemplo.com/...`) and synthetic video IDs in tests. The privacy guard enforces this.
3. Keep network and file I/O out of the Tk thread, and show users friendly Portuguese messages instead of exceptions.
4. Add or update tests with every behavior change; GUI changes should extend a `tests/gui_*.py` script.
