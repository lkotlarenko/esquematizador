# Manual test checklist (real computers)

CI runs every unit and GUI test on Linux, Windows and macOS and builds the three
installers, but some things only a real computer shows: SmartScreen and Gatekeeper,
Start Menu shortcuts, *Configurações → Aplicativos*, and an update replacing a running
program. Run this list before each release (about 30 minutes).

Use a **test release**: tag a version like `vX.Y.Z` only after this list passes; to test
updates, first install the previous release, then point the update at the new one.

## Windows (10 or 11)

Use a Windows user whose name has an accent or a space if possible (e.g. "João Silva"),
since that is where most path problems appear.

1. **Fresh install**
   - [ ] Download `Esquematizador-Instalador-Windows.exe` from the release page.
   - [ ] SmartScreen: "Mais informações → Executar assim mesmo" works (until code signing is approved).
   - [ ] No administrator password is asked.
   - [ ] "Opções avançadas": tick it, choose `C:\Program Files\Teste` → a Portuguese message
         says that folder needs an administrator; choose a folder inside your user folder → it installs.
   - [ ] Start Menu and Desktop shortcuts open the program; the taskbar, title bar, Start Menu and Explorer show the recipe card with a heart, sharp at every size (an older icon still on the desktop refreshes after signing out and in). The installer's own pages show it too. Switch between light, dark and high contrast with a dialog open, at 100 %, 125 % and 150 %: the title bar and taskbar icons change colour and stay sharp.
   - [ ] *Configurações → Aplicativos* lists "Esquematizador de Receitas" with the right version.
2. **First run**
   - [ ] The welcome guide opens; the name and profile steps save.
   - [ ] On each access-code page, **Abrir site para pegar o código** opens the right page, the button names shown match the site, and **Colar** turns the answer green (*"Tudo certo! Código funcionando ✓"*) by itself.
   - [ ] In **Configurações → Google Drive**, choose *Enviar direto pela internet*, then remove the app's access in your Google account: the next send says the Drive disconnected, and **Reconectar Google Drive agora** opens the Google page and then sends only what was missing.
   - [ ] Paste an e-mail with 3 links (one without `https://`, e.g. `youtu.be/…`), search, approve, create documents.
   - [ ] The documents open in Word; "Atualizar documento" works after changing an ingredient (close Word first).
   - [ ] Configurações → Documentos → Abrir modelos…: duplicate, change the title font, set *Letras* to TUDO MAIÚSCULO, "Ver no Word" opens a sample with the same capitals.
   - [ ] Paste a video whose description has no ingredient list: answer "Baixar agora" to the one-time question; the card shows "Ouvindo o vídeo…" → "Conferindo a lista…"; the list comes back marked for review; `%APPDATA%\EsquematizadorReceitas\audio-temp` is empty afterwards. The pieces are in `%LOCALAPPDATA%\EsquematizadorReceitas\Componentes` (`yt-dlp\yt-dlp.exe` with its `_internal` folder, and `deno.exe`), not in `%APPDATA%`. If the antivirus complains about any of them, note it.
   - [ ] Copy an e-mail with recipe links, switch to the app: the "Encontrei N receitas…" card appears once; switching away and back doesn't ask again; "Adicionar à lista" fills the box and nothing starts.
   - [ ] With Google Drive for desktop installed: Configurações → Google Drive shows "Encontrei o seu Google Drive em G:\Meu Drive"; "Usar esta pasta" then "Testar envio" says "Tudo certo ✓"; created documents appear in Meu Drive › Receitas.
   - [ ] Paste a video with no ingredient list in its description: the listening pieces install with no "chegaram com defeito" message (3.6.0 bug: Deno's Windows checksum file); delete `%LOCALAPPDATA%\EsquematizadorReceitas\Componentes\deno.exe`, search again: it is downloaded again during that search (never at start-up, never in the background).
   - [ ] With Windows text at 125% and 150% (Configurações do Windows → Tela → Escala) on a 1366×768 screen: Configurações → Documentos → Abrir modelos… fits the screen; "Partes do documento" shows 7 rows; Subir/Descer, drag and the wheel work; the tour "Como funciona?" points at the right controls; Estatísticas shows "Fechar".
   - [ ] During a search of 15+ recipes, scrolling the list, opening ⋯ and clicking Pausar respond right away.
   - [ ] A search of 8 recipes with the default settings finishes in about a minute; cards waiting say "Esperando a vez: o serviço lê algumas receitas por minuto…" and go back to "Lendo a descrição do vídeo…"; "O serviço pediu uma pausa" doesn't show up again and again (3.18.1).
   - [ ] Upload a created document to Google Drive and open it in Google Docs: the cursor moves through the ingredient lines smoothly, with no jumps or stuck letters (3.18.1: hidden characters are cleaned).
   - [ ] The same with a recipe in parts (*Massa*, *Recheio*, *Cobertura*), in Google Docs and in Word: the bullets of every part sit at the same place, at the left margin (3.18.2).
   - [ ] A video whose list is only in the channel's own (pinned) comment: the card says "A lista veio de um comentário do próprio canal. Confira e aprove." and the review panel shows the comment under "— Comentário do próprio canal —" with the used lines in green; a video with comments turned off just goes on to the captions (3.20).
   - [ ] YouTube's pause (e.g. on a VPN that YouTube refuses): no window pops up during the search; the summary card says how many recipes YouTube didn't let the program listen to, with "O que aconteceu?"; the three-part window has "Copiar detalhes" (no keys, folders or links in what is copied); the card shows "Tentar ouvir de novo", "Abrir vídeo no YouTube" and "Digitar ou colar ingredientes", and a typed list can be approved and becomes a document (3.20).
   - [ ] Windows, dark theme: the title bar of the main window, Configurações and every dialog is dark, also right after switching the theme in Configurações; light again in the light theme (3.20).
   - [ ] First video without a list: the batch finishes, then ONE question "Ouvir o vídeo para achar os ingredientes?" (main button "Usar transcrição automática (recomendado…)"); "sim" downloads the pieces and listens to that recipe right away; the next video without a list is listened to with no question.
   - [ ] "Abrir pasta das receitas" (footer, after creating documents): with Google Drive para computador it opens drive.google.com searching "Receitas" and the notice offers "Abrir no computador"; with Drive off it opens the day's folder.
   - [ ] Settings → Aparência: "Seu nome" → the greeting says "Boa noite, <primeiro nome>!" and new documents end with "Receita escrita por <nome>"; clearing it and saving shows "Falta o seu nome" and saves nothing; radio buttons show a clear dot, selectors and check boxes are rounded at 100/125/150 %.
   - [ ] After a search, the summary card shows "Você economizou cerca de N minutos nesta lista."; ⋯ → Estatísticas opens, the four periods switch, bars grow in (instant with "Menos animação"), clicking a channel opens Procurar receitas with it; Configurações → Créditos shows the version and "Criado com 💜 pela Elly".
   - [ ] Create a document, change one ingredient in Word, then "Atualizar documento": the side-by-side window appears; "Manter o que está no Word" changes nothing; "Usar a lista nova" replaces only the list and keeps the method.
   - [ ] With that document **still open in Word**, "Atualizar documento" shows the calm "feche o documento" explanation (three parts) and changes nothing; after closing Word it works.
   - [ ] At 125 % and 150 % Windows scaling the text is sharp, not blurry, and the window opens at a sensible size (the app and the installed `.exe` both declare display-scale awareness).
   - [ ] Motion: a recipe card's border warms when the mouse is over it; during a search the spinner turns and the bar shimmers until the first recipe is done. With "Menos animação" all of it is instant, and nothing feels slower than before while a long search runs.
   - [ ] Opening (3.17): Modelos, Minhas variáveis and Configurações appear already finished, in one go (no pieces popping in or text re-wrapping after they show); choosing other parts in Modelos and other sections in Configurações changes only what differs, without the window redrawing piece by piece.
   - [ ] Opening (3.19): Configurações appears right after the click; leave Modelos maximised, close it and open it again: it appears maximised and finished, nothing moves; *Como funciona* shows each card straight in its place; questions and error windows appear once, without blinking; maximising and restoring a window changes everything at once; the main window's button is on the taskbar from the start.
   - [ ] `{ingredientes_linha}` (3.17): with "Tirar medidas da lista de ingredientes em linha" on, a new document's one-line list has only the names ("farinha de trigo, ovos"), with sub-lists kept apart; `{ingredientes}` keeps every measure; turning the switch off brings the measures back.
   - [ ] Four stages (3.23): a video with the list only in the channel's comment → the review panel's heading says *Descrição e comentário do canal*; one with no list but Portuguese captions that name the ingredients → *Legendas do vídeo* and no audio is downloaded (`audio-temp` stays empty); one with English captions only → the captions are skipped and the audio is heard (*O que foi falado no vídeo*).
   - [ ] Google Drive, direct mode, first try (3.25): leave the program open for more than an hour, then create one document on a day with no folder yet in Drive → it arrives on the first try, in one folder, once. Do the same with the document's folder inside an antivirus-watched place.
   - [ ] Modelos de documento (3.25): **Mais opções** and **+ Adicionar** open the program's own menus; the arrow keys, Enter and Esc work; every arrow in the program looks the same, at 100 % and 150 %.
   - [ ] Google Drive, direct mode (3.23): create 8 documents → the footer counts *"Enviando para o Google Drive (1 de 8)…"* up to 8 while the window stays responsive; the folder opens once; Drive shows no *"(2)"*; create one of them again after changing a word → Drive keeps one copy and the old one is in Drive's trash; a file of yours with the same name that the program didn't send is never touched.
   - [ ] Modelos (3.23): on a copy, click a few color squares (the name shows next to them, the preview follows), **Outra cor…** picks any color, *Linha fina depois desta parte* draws a thin line in the preview, in Word and in Google Docs; **Duplicar parte**; the chips *Dia da semana*, *Mês*, *Ano*, *Quantos ingredientes*. **Minhas variáveis**: *Se ficar em branco, escrever*, **Testar** and **Duplicar**. The Modelo Padrão makes the same document as before.
   - [ ] On a 1024×768 screen at text size 12, 14 and 16 (Configurações → Aparência): a recipe with no list shows its note, the three ways forward and an ingredients box of at least five lines (3.23).
   - [ ] Windows display scale 150 % and the largest text size (3.24): nothing is cut on the empty day (**Buscar receitas**), in the summary (**Revisar agora**, **Criar documentos**), in Configurações → Códigos de acesso (**Colar**, **Testar**) or in Modelos (the word buttons); opening a recipe hides the summary until **‹ Lista**, and during a search the progress card keeps one line with **Pausar**.
   - [ ] Esc closes ⋯ → *Ver a descrição completa do vídeo* and *Ver prévia do documento* (3.24).
   - [ ] Build provenance (3.24): `gh attestation verify Esquematizador-Instalador-Windows.exe --repo lkotlarenko/esquematizador` (and the `.dmg` and `.AppImage`) reports a verified attestation from `release.yml` at the release tag.
   - [ ] The extra look checks in ARCHITECTURE.md (**Looks → Manual checks**).
3. **Update from the previous release** (install the previous version first)
   - [ ] "Atualização encontrada" appears (or ⋯ → Procurar atualizações).
   - [ ] "Atualizar agora" → the program closes and the installer window appears in its short update form ("Tudo pronto para atualizar…", no console window, no first-install pages); click **Instalar**: it installs and the program **reopens by itself**; the antivirus (Windows Security, and any other installed) raises no warning during the whole update.
   - [ ] "Salvar esta receita em PDF" and "Imprimir" work with Word installed (Word's own print window comes to the front); Task Manager shows no `powershell.exe` started by the program at any time.
   - [ ] *Configurações → Aplicativos* shows the new version; the program folder has no leftover `.update` files.
   - [ ] Settings, keys, templates and today's recipes are unchanged.
   - [ ] After the next start, `%LOCALAPPDATA%\EsquematizadorReceitas\Atualizacao` has no `.exe` left, and no `.ps1`, `.bat`, `.cmd` or `.sh` file was created anywhere.
4. **Failed update** (simulates a broken install)
   - [ ] On the program folder (`%LOCALAPPDATA%\Programs\Esquematizador`): *Propriedades → Segurança →
         Editar*, select your user and tick **Negar** for *Gravar*. Then update from the app.
   - [ ] The old version **reopens by itself** with "Não deu para concluir a atualização".
   - [ ] `%LOCALAPPDATA%\EsquematizadorReceitas\Atualizacao\instalacao.log` exists.
   - [ ] Remove the **Negar** tick again afterwards.
5. **Uninstall**
   - [ ] *Configurações → Aplicativos → Desinstalar* removes the program and shortcuts;
         `%APPDATA%\EsquematizadorReceitas` (settings, keys and recipes) stays.

## macOS (Apple Silicon)

1. - [ ] Open the `.dmg`, drag the app to Aplicativos, then right-click → Abrir the first time.
2. - [ ] Daily flow as on Windows (search, approve, create documents, open in Word or Pages).
3. - [ ] Update from the previous release: the app closes and reopens on the new version;
         `Esquematizador.app.anterior` disappears a few seconds after it opens.

## Linux (AppImage)

1. - [ ] `chmod +x Esquematizador-Linux.AppImage` and open it; the window and icons look right.
2. - [ ] Update from the previous release: the file is replaced, the app reopens;
         `Esquematizador-Linux.AppImage.anterior` is removed after the new version starts.

## Copies installed from the old ZIP (3.1.x / 3.2.x)

Since 3.9 the app no longer updates ZIP copies (the bridge existed from 3.3 to 3.8). Nothing to
test: people on those versions download the installer from the site.

## Antivirus warnings (until code signing is approved)

The Windows builds are made to look like what they are: a program built in public, by GitHub
Actions, from this repository's tagged source. Things that antivirus programs score as
suspicious were removed on purpose (3.14.1):

- PyInstaller's starter program is compiled from source in the Windows build (the prebuilt one is
  shared by countless other programs); `installer/build.py bootloader-check` refuses to build
  with the stock one. Folder build (`--onedir`), never `--onefile`, never UPX.
- The program and the installer carry full, matching version information.
- Updates open the installer as its normal window (she clicks **Instalar**): no `/SILENT`,
  `/VERYSILENT` or `/SUPPRESSMSGBOXES`, no helper scripts, nothing in `%TEMP%`.
- No PowerShell: Word is asked directly from inside the program for PDFs and printing.
- The listening pieces are downloaded only during a search she started (never at start-up or in
  the background), verified against the published SHA-256, kept in `%LOCALAPPDATA%`, and yt-dlp
  is its folder version, not the self-unpacking single `.exe`.

If Windows Security (Microsoft Defender) still flags a release as a Trojan:

1. Note the exact detection name: Windows Security → Proteção contra vírus e ameaças → Histórico
   de proteção (for example `Trojan:Win32/Wacatac.B!ml`) and which file it names.
2. Check the file's SHA-256 against `SHA256SUMS.txt` of that release
   (`certutil -hashfile <arquivo> SHA256`). If it doesn't match, the file is not ours: delete it.
3. Submit it to Microsoft as a false positive: <https://www.microsoft.com/wdsi/filesubmission>
   - sign in with a Microsoft account and choose **Software developer**;
   - product: **Microsoft Defender Antivirus (Windows 10/11)** (also *Microsoft Defender
     SmartScreen* if SmartScreen blocked it);
   - upload the installer (and, if it was flagged separately, `Esquematizador.exe` from the
     program folder, zipped);
   - choose **Incorrectly detected as malware/malicious**, paste the detection name, and explain:
     open-source program, built by GitHub Actions from the public tagged source, checksums
     published in `SHA256SUMS.txt`, code signing pending with SignPath Foundation;
   - keep the submission ID; the answer usually comes within one to three days.
4. After Microsoft clears it, refresh the definitions on the affected computer (as administrator):
   `"%ProgramFiles%\Windows Defender\MpCmdRun.exe" -RemoveDefinitions -DynamicSignatures`, then
   `"%ProgramFiles%\Windows Defender\MpCmdRun.exe" -SignatureUpdate`, and download the installer
   again.
5. Other engines: check the file on VirusTotal (the installers are public anyway) and use each
   vendor's false-positive form for any remaining detection.

## Code signing (SignPath): ready for when it is approved

Nothing in the code needs to change. Once SignPath Foundation approves the project:

1. In SignPath: create the project (slug, e.g. `esquematizador`), a signing policy (e.g.
   `release-signing`, approved manually by the owner) and two artifact configurations, pasting
   `installer/signpath/program.xml` and `installer/signpath/installer.xml`.
2. In GitHub → Settings → Secrets and variables → Actions: the secret `SIGNPATH_API_TOKEN` and the
   variables `SIGNPATH_ORGANIZATION_ID`, `SIGNPATH_PROJECT_SLUG`, `SIGNPATH_SIGNING_POLICY_SLUG`,
   `SIGNPATH_APP_CONFIGURATION_SLUG`, `SIGNPATH_INSTALLER_CONFIGURATION_SLUG`.
3. Tag a release: `release.yml` calls `package.yml` with `sign: true`; the program folder is signed
   first (so `Esquematizador.exe` inside the installer is signed), then the installer. The in-app
   updater already refuses a Windows download whose signature is present but broken.
4. Run this checklist on the first signed release: SmartScreen stops asking for "Executar assim
   mesmo" once the certificate builds reputation.
