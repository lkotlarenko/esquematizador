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
   - [ ] Start Menu and Desktop shortcuts open the program; the taskbar icon is the recipe icon.
   - [ ] *Configurações → Aplicativos* lists "Esquematizador de Receitas" with the right version.
2. **First run**
   - [ ] The welcome guide opens; keys can be pasted; the name and profile steps save.
   - [ ] Paste an e-mail with 3 links (one without `https://`, e.g. `youtu.be/…`), search, approve, create documents.
   - [ ] The documents open in Word; "Atualizar documento" works after changing an ingredient (close Word first).
   - [ ] Configurações → Documentos → Abrir modelos…: duplicate, change the title font, set *Letras* to TUDO MAIÚSCULO, "Ver no Word" opens a sample with the same capitals.
   - [ ] Paste a video whose description has no ingredient list: answer "Baixar agora" to the one-time question; the card shows "Ouvindo o vídeo…" → "Conferindo a lista…"; the list comes back marked for review; `%APPDATA%\EsquematizadorReceitas\audio-temp` is empty afterwards. If the antivirus complains about `componentes\yt-dlp.exe`, note it.
   - [ ] Copy an e-mail with recipe links, switch to the app: the "Encontrei N receitas…" card appears once; switching away and back doesn't ask again; "Adicionar à lista" fills the box and nothing starts.
   - [ ] With Google Drive for desktop installed: Configurações → Google Drive shows "Encontrei o seu Google Drive em G:\Meu Drive"; "Usar esta pasta" then "Testar envio" says "Tudo certo ✓"; created documents appear in Meu Drive › Receitas.
   - [ ] Paste a video with no ingredient list in its description: the listening pieces install with no "chegaram com defeito" message (3.6.0 bug: Deno's Windows checksum file); delete `%APPDATA%\EsquematizadorReceitas\componentes\deno.exe`, search again: it is downloaded again by itself.
   - [ ] With Windows text at 125% and 150% (Configurações do Windows → Tela → Escala) on a 1366×768 screen: Configurações → Documentos → Abrir modelos… fits the screen; "Partes do documento" shows 7 rows; Subir/Descer, drag and the wheel work; the tour "Como funciona?" points at the right controls; Estatísticas shows "Fechar".
   - [ ] During a search of 15+ recipes, scrolling the list, opening ⋯ and clicking Pausar respond right away.
   - [ ] First video without a list: the batch finishes, then ONE question "Ouvir o vídeo para achar os ingredientes?" (main button "Usar transcrição automática (recomendado…)"); "sim" downloads the pieces and listens to that recipe right away; the next video without a list is listened to with no question.
   - [ ] "Abrir pasta das receitas" (footer, after creating documents): with Google Drive para computador it opens drive.google.com searching "Receitas" and the notice offers "Abrir no computador"; with Drive off it opens the day's folder.
   - [ ] Settings → Aparência: "Seu nome" → the greeting says "Boa noite, <primeiro nome>!" and new documents end with "Receita escrita por <nome>"; clearing it and saving shows "Falta o seu nome" and saves nothing; on a special week (dates in `receitas/domain/seasons.py`) the band and accents appear, changing the app's day doesn't change them, and "Desativar temas especiais" removes them; radio buttons show a clear dot, selectors and check boxes are rounded at 100/125/150 %.
   - [ ] After a search, the summary card shows "Você economizou cerca de N minutos nesta lista."; ⋯ → Estatísticas opens, the four periods switch, bars grow in (instant with "Menos animação"), clicking a channel opens Procurar receitas with it; Configurações → Créditos shows the version and "Criado com 💜 pela Elly".
   - [ ] Create a document, change one ingredient in Word, then "Atualizar documento": the side-by-side window appears; "Manter o que está no Word" changes nothing; "Usar a lista nova" replaces only the list and keeps the method.
   - [ ] With that document **still open in Word**, "Atualizar documento" shows the calm "feche o documento" explanation (three parts) and changes nothing; after closing Word it works.
   - [ ] At 125 % and 150 % Windows scaling the text is sharp, not blurry, and the window opens at a sensible size (the app and the installed `.exe` both declare display-scale awareness).
   - [ ] Motion (3.9): new windows fade in; a recipe card's border warms when the mouse is over it; the summary card opens smoothly; Configurações sections and the welcome guide's steps slide in; during a search the spinner turns and the bar shimmers until the first recipe is done. With "Menos animação" all of it is instant, and nothing feels slower than before while a long search runs.
   - [ ] Special weeks (set the Windows date to each one in `receitas/domain/seasons.py`): each shows its own decoration; shapes fade in and out at the edges and stop during a search. (Kept as a surprise: never describe them in user-facing docs.)
3. **Update from the previous release** (install the previous version first)
   - [ ] "Atualização encontrada" appears (or ⋯ → Procurar atualizações).
   - [ ] "Atualizar agora" → Setup's small progress window appears (no console window), the program closes, installs and **reopens by itself**; the antivirus (Windows Security, and any other installed) raises no warning during the whole update.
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
