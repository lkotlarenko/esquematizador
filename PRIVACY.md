# Privacidade

O Esquematizador de Receitas não coleta dados sobre você e não envia nada para quem
criou o programa. Tudo o que você configura (seu nome, os códigos de acesso, as receitas e o
histórico) fica **somente no seu computador**.

O programa só se conecta à internet para fazer o que você pede:

| Quando | Para onde | O que vai |
|---|---|---|
| Você clica em **Buscar receitas** | YouTube (Google) | Os links dos vídeos e o seu código de acesso do YouTube, para ler título, canal e descrição. |
| Você clica em **Buscar receitas** | Groq | O nome da receita, o título e a descrição do vídeo, para separar os ingredientes. |
| O modelo usa *{ingredientes_linha}* e "Tirar medidas da lista de ingredientes em linha" está ligado | Groq | Só as linhas de ingredientes já encontradas (por exemplo, *250 g de farinha de trigo*), para escrever os nomes sem as medidas. Uma vez por receita. |
| A descrição não tem a lista e "Olhar primeiro o comentário do próprio canal" está ligado | YouTube (Google), depois Groq | O código do vídeo e o seu código de acesso do YouTube, para ler os comentários públicos pelo serviço oficial do YouTube (só leitura, o mesmo usado para a descrição). Só os comentários do próprio canal são guardados e mandados para a Groq (sem a descrição, que já foi lida antes); os comentários de outras pessoas são descartados na hora. |
| Nem a descrição nem o comentário têm a lista (opção ligada) | YouTube, depois Groq | O link do vídeo, para ler as legendas em português (só as escritas em português, nunca as traduzidas). O texto das legendas vai para a Groq separar os ingredientes. |
| As legendas também não têm a lista e "ouvir os vídeos" está ligado | YouTube, depois Groq | O programa baixa só o áudio do vídeo e manda para a Groq escrever o que foi falado. O áudio é apagado logo depois. Se as legendas já trouxeram a lista, o áudio nem é baixado. |
| Você aceita baixar as peças para ouvir os vídeos | GitHub | O download de duas peças (yt-dlp e Deno), conferidas antes de usar. |
| Você cola um código de acesso (ou clica em **Testar**) | YouTube (Google) ou Groq | Só o código, para o próprio serviço dizer se ele funciona. Nada mais vai junto. |
| Você liga o envio ao Google Drive | Google Drive | Os documentos criados, na pasta que você escolher. No envio direto, cada documento leva uma marquinha interna com o código do vídeo, para o programa reconhecer os seus envios. Se você criar de novo o documento de um vídeo, o envio anterior daquele mesmo vídeo vai para a lixeira do seu Google Drive (dá para recuperar por 30 dias); arquivos que não foram enviados pelo programa nunca são mexidos. |
| Você clica em **Atualizar agora** | GitHub | O download da nova versão do programa. |

Algumas coisas acontecem sozinhas, e todas podem ser desligadas:

| O quê | Para onde | Como desligar |
|---|---|---|
| Verificar uma vez por dia se existe versão nova | GitHub | **Configurações → Atualizações → Verificar atualizações automaticamente** |
| Mostrar a miniatura dos vídeos nos cartões | YouTube | **Configurações → Aparência → Mostrar miniaturas dos vídeos** |
| Atualizar as peças para ouvir os vídeos (no máximo a cada 3 dias, ou a cada 6 horas se o YouTube mudou e a peça parou de funcionar; só durante uma busca que precise ouvir um vídeo, e só se você as baixou) | GitHub | **Configurações → Inteligência artificial → Procurar só nas legendas** |
| Abrir a pasta das receitas quando os documentos ficam prontos (só se você ligou e usa o Google Drive): uma conferência rápida se o Google Drive responde, sem enviar nada | Google Drive | **Configurações → Rotina → Abrir a pasta das receitas quando os documentos ficarem prontos** |

Nenhuma dessas conexões envia seu nome, suas receitas ou seus códigos de acesso para outro lugar
além do próprio serviço indicado na tabela.

O botão **Copiar detalhes**, em algumas janelas de aviso, só copia um texto para a sua área de
transferência, para você mandar a quem ajuda, se quiser. Esse texto não leva links, o endereço da
sua internet, nomes de pastas do computador, e-mails nem códigos de acesso.

**Cópia de segurança.** Uma vez por semana, o programa guarda uma cópia dos seus modelos,
variáveis e configurações, com uma lista leve dos dias (nomes das receitas, ingredientes e
onde ficou cada documento; as descrições e o que foi falado nos vídeos não vão). Ela fica numa
pasta separada, *_Backup Esquematizador*, dentro da pasta do Google Drive (se você usa o Drive,
ela sobe para a sua conta pelo próprio Google Drive), na pasta do programa neste computador ou
na pasta que você escolher. Os códigos de acesso do YouTube e da Groq **nunca** vão na cópia.
Dá para desligar em **Configurações → Rotina**. No Windows, os códigos de acesso ficam guardados de
um jeito que só a sua conta do Windows, neste computador, consegue ler.

---

## Privacy (English summary)

This program does not collect telemetry and sends nothing to its authors. It only
contacts the services listed above (YouTube, Groq, Google Drive, GitHub), and only
when the user asks for that feature. When a video description has no ingredient
list, the program first reads the video's public comments through the official YouTube Data
API (read-only, with the user's own key, one request) and keeps only the channel owner's own
comments, which go to Groq on their own; everyone else's comments are discarded
right away (this can be turned off). Next come the video's own Portuguese captions (never
auto-translated ones), whose text goes to Groq. Only when there is still no list and "listen to
videos" is on is the video's audio downloaded and sent to Groq for transcription, then deleted.
With direct Google Drive uploads, each document carries a private marker with the video's code;
re-creating a video's document moves that same video's earlier upload to the user's Drive trash
(recoverable for 30 days), and files the program didn't upload are never touched. The automatic connections — the daily update check
(GitHub), video thumbnails (YouTube) and refreshing the optional listening components
(GitHub, at most every three days, or every six hours when YouTube changed and the component
stopped working, and only during a search that needs them), and, when the user turns on opening the recipes folder after documents are ready, a
quick reachability check of drive.google.com that sends nothing — can each be turned off in the settings. All settings, keys and history are stored locally on the user's computer (on Windows the
keys are encrypted for the user's account with DPAPI). A weekly backup of templates,
variables, settings and a light record of each day (recipe names, ingredients and where the
documents went; never video descriptions or transcripts, never the keys) is written to a
separate "_Backup Esquematizador" subfolder of the Google Drive sync folder when the user has
one (which Google Drive then uploads), else to the app's own data folder or a folder the user
chooses; it can be turned off.
