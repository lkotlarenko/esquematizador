"""Plain-language explanations for everything that can go wrong.

Every problem the person using the app can run into has a *kind*. Each kind has
three short answers in everyday Brazilian Portuguese — what happened, why it
usually happens, and what to try now — plus a one-line version for recipe cards.

Technical details (status codes, exception names) never go into these texts.
They travel separately as ``detail`` and are only shown behind
"Mostrar detalhes técnicos".
"""

import re
from dataclasses import dataclass, field

from receitas.texts import on_site

# Actions the error screen can offer as buttons.
RETRY = 'retry'
OPEN_SETTINGS = 'settings'
OPEN_KEYS = 'keys'
OPEN_AI = 'ai'
OPEN_DRIVE = 'drive'
OPEN_VIDEO = 'video'
OPEN_DATA = 'data'
# Fixes right where the problem happened: the button repairs it there (no trip to Configurações)
# and, when the problem stopped some work, offers that work again once it is fixed.
RECONNECT_DRIVE = 'reconnect_drive'
FIX_YOUTUBE = 'fix_youtube'
FIX_GROQ = 'fix_groq'
CHOOSE_FOLDER = 'choose_folder'
CHOOSE_DRIVE_FOLDER = 'choose_drive_folder'
FIXES = frozenset({RECONNECT_DRIVE, FIX_YOUTUBE, FIX_GROQ, CHOOSE_FOLDER, CHOOSE_DRIVE_FOLDER})


@dataclass(frozen=True)
class Friendly:
    """The plain explanation of one kind of problem: what happened, why, and what to try now."""

    title: str
    what: str
    why: str
    steps: tuple
    short: str
    actions: tuple = field(default=())


CATALOG = {
    'offline': Friendly(
        title='Sem conexão com a internet',
        what='Não consegui falar com o serviço agora.',
        why='Isso costuma acontecer quando a internet oscila ou cai por alguns instantes.',
        steps=(
            'Confira se a internet está funcionando (tente abrir um site qualquer).',
            'Espere um minutinho e clique em Tentar novamente.',
        ),
        short='Sem conexão no momento. Tente de novo em instantes.',
        actions=(RETRY,),
    ),
    'slow': Friendly(
        title='O serviço demorou para responder',
        what='Esperei, mas a resposta não chegou a tempo.',
        why='A internet pode estar lenta ou o serviço pode estar sobrecarregado.',
        steps=('Espere um pouquinho e clique em Tentar novamente.',),
        short='A resposta demorou demais. Tente de novo.',
        actions=(RETRY,),
    ),
    'busy': Friendly(
        title='O serviço pediu uma pausa',
        what='O serviço que lê as receitas pediu para esperarmos um pouco.',
        why='Quando muitas receitas são buscadas ao mesmo tempo, ele pede um intervalo.',
        steps=(
            'Espere alguns minutos e clique em Tentar novamente.',
            'Se acontecer sempre, diminua "Receitas ao mesmo tempo" em Configurações → Inteligência artificial.',
        ),
        short='O serviço pediu uma pausa. Tente de novo em alguns minutos.',
        actions=(RETRY, OPEN_AI),
    ),
    'daily_limit': Friendly(
        title='A leitura de hoje chegou ao limite',
        what='O plano gratuito da Groq lê uma quantidade de texto por dia, e a de hoje acabou.',
        why='Esse limite conta as últimas 24 horas e vai se renovando aos poucos.',
        steps=(
            'Tente de novo mais tarde, ou amanhã.',
            'As receitas que já foram lidas continuam guardadas.',
        ),
        short='A leitura de hoje chegou ao limite do plano gratuito. Tente de novo mais tarde.',
        actions=(RETRY,),
    ),
    'service_down': Friendly(
        title='O serviço está fora do ar',
        what='O serviço não está respondendo como deveria.',
        why='De vez em quando ele passa por manutenção ou instabilidade.',
        steps=('Tente de novo daqui a alguns minutos.',),
        short='O serviço está instável agora. Tente de novo mais tarde.',
        actions=(RETRY,),
    ),
    'youtube_key_missing': Friendly(
        title='Falta o código de acesso do YouTube',
        what='O programa ainda não tem o código de acesso do YouTube.',
        why='É ele que deixa o programa ler a descrição dos vídeos, e ele pode não ter sido salvo no guia.',
        steps=(
            'Clique em Corrigir código agora e cole o código.',
            'Ainda não tem o código? Na mesma janela, "Ver passo a passo" mostra como pegar o seu, de graça.',
        ),
        short='Falta o código de acesso do YouTube. Clique para colocar.',
        actions=(FIX_YOUTUBE, OPEN_KEYS),
    ),
    'groq_key_missing': Friendly(
        title='Falta o código de acesso da Groq',
        what='O programa ainda não tem o código de acesso da Groq.',
        why='É ele que deixa a inteligência artificial separar os ingredientes, e ele pode não ter sido salvo no guia.',
        steps=(
            'Clique em Corrigir código agora e cole o código.',
            'Ainda não tem o código? Na mesma janela, "Ver passo a passo" mostra como pegar o seu, de graça.',
        ),
        short='Falta o código de acesso da Groq. Clique para colocar.',
        actions=(FIX_GROQ, OPEN_KEYS),
    ),
    'youtube_key_invalid': Friendly(
        title='O código de acesso do YouTube não foi aceito',
        what='O YouTube não aceitou o código de acesso guardado no programa.',
        why='Ele pode ter sido colado com um pedacinho faltando, ou foi apagado ou trocado no site do Google.',
        steps=(
            'Clique em Corrigir código agora, cole o código de novo e veja se aparece "Tudo certo".',
            'Se não tiver mais o código, "Ver passo a passo" (na mesma janela) ensina a pegar outro.',
        ),
        short='O YouTube não aceitou o código de acesso. Clique para corrigir.',
        actions=(FIX_YOUTUBE, OPEN_KEYS),
    ),
    'groq_key_invalid': Friendly(
        title='O código de acesso da Groq não foi aceito',
        what='A Groq não aceitou o código de acesso guardado no programa.',
        why='Ele pode ter sido colado com um pedacinho faltando, ou foi apagado ou trocado no site da Groq.',
        steps=(
            'Clique em Corrigir código agora, cole o código de novo e veja se aparece "Tudo certo".',
            'Se não tiver mais o código, "Ver passo a passo" (na mesma janela) ensina a pegar outro.',
        ),
        short='A Groq não aceitou o código de acesso. Clique para corrigir.',
        actions=(FIX_GROQ, OPEN_KEYS),
    ),
    'quota': Friendly(
        title='O limite de hoje acabou',
        what='O serviço não está aceitando mais pedidos hoje.',
        why='Cada código de acesso pode ser usado um tanto por dia, e esse limite se renova sozinho.',
        steps=(
            'Tente de novo amanhã.',
            'Se isso acontecer com frequência, peça ajuda para aumentar o limite.',
        ),
        short='O limite de uso de hoje acabou. Tente de novo amanhã.',
        actions=(),
    ),
    'model_unavailable': Friendly(
        title='A inteligência artificial escolhida não está disponível',
        what='O modelo de inteligência artificial escolhido não respondeu.',
        why='Esses modelos mudam de tempos em tempos e às vezes um deles sai do ar.',
        steps=('Em Configurações → Inteligência artificial, escolha a opção marcada como recomendada.',),
        short='A inteligência artificial escolhida não está disponível. Escolha a recomendada em Configurações.',
        actions=(OPEN_AI,),
    ),
    'bad_response': Friendly(
        title='A resposta veio incompleta',
        what='A leitura dos ingredientes voltou pela metade.',
        why='Às vezes o serviço se atrapalha com uma descrição muito longa ou diferente do comum.',
        steps=(
            'Clique em Tentar novamente.',
            'Se continuar, abra o vídeo e escreva os ingredientes à mão.',
        ),
        short='A leitura veio incompleta. Tente de novo ou preencha à mão.',
        actions=(RETRY, OPEN_VIDEO),
    ),
    'too_large': Friendly(
        title='A descrição é grande demais',
        what='A descrição deste vídeo é longa demais para ser lida de uma vez.',
        why='Alguns vídeos trazem textos enormes, com várias receitas juntas.',
        steps=('Abra o vídeo e escreva os ingredientes à mão.',),
        short='Descrição longa demais. Abra o vídeo e preencha à mão.',
        actions=(OPEN_VIDEO,),
    ),
    'video_unavailable': Friendly(
        title='Vídeo não encontrado',
        what='Não encontrei esse vídeo no YouTube.',
        why='Ele pode ter sido apagado ou ficado privado, ou o link pode estar incompleto.',
        steps=(
            'Clique em Abrir vídeo para conferir.',
            'Se o vídeo abrir normalmente, escreva os ingredientes à mão.',
        ),
        short='Vídeo não encontrado. Ele pode ter sido apagado ou ficado privado.',
        actions=(OPEN_VIDEO,),
    ),
    'cancelled': Friendly(
        title='Busca pausada',
        what='A busca foi pausada antes de terminar.',
        why='Você clicou em Pausar ou fechou o programa durante a busca.',
        steps=('Clique em Buscar receitas para continuar de onde parou.',),
        short='Pausada. Clique em Buscar receitas para continuar.',
        actions=(),
    ),
    'drive_not_connected': Friendly(
        title='O Google Drive não está conectado',
        what='O programa não tem permissão para enviar arquivos ao seu Google Drive.',
        why='A conexão nunca foi feita, ou a permissão venceu (isso acontece se a senha do Google mudar).',
        steps=(
            'Clique em Reconectar Google Drive agora e entre na sua conta Google na página que abrir.',
            'Depois, os documentos que não foram são enviados de novo: os documentos continuam salvos no computador.',
        ),
        short='O Google Drive se desconectou. Clique para reconectar.',
        actions=(RECONNECT_DRIVE, OPEN_DRIVE),
    ),
    'drive_folder': Friendly(
        title='Não encontrei a pasta do Google Drive',
        what='A pasta do Google Drive escolhida não está disponível.',
        why='O Google Drive para computador pode estar fechado, ou a pasta mudou de lugar.',
        steps=(
            'Abra o Google Drive no computador, espere ele terminar de abrir e clique em Tentar novamente.',
            'Se a pasta mudou de lugar, clique em Escolher pasta agora.',
        ),
        short='A pasta do Google Drive não está disponível. Abra o Google Drive e tente de novo.',
        actions=(RETRY, CHOOSE_DRIVE_FOLDER),
    ),
    'drive_conflict': Friendly(
        title='Já existe um arquivo com esse nome no Drive',
        what='Encontrei um arquivo diferente com o mesmo nome na pasta do Google Drive.',
        why='Uma receita com esse nome provavelmente já foi enviada antes.',
        steps=(
            'Nada foi substituído: seus dois arquivos estão a salvo.',
            'Se quiser enviar de novo, renomeie ou apague o arquivo antigo no Drive.',
        ),
        short='Já existe um arquivo com esse nome no Drive. Nada foi substituído.',
        actions=(),
    ),
    'drive_full': Friendly(
        title='O seu Google Drive está cheio',
        what='O Google Drive não aceitou o documento porque o espaço da sua conta acabou.',
        why='Cada conta do Google tem um espaço limitado, somado entre Drive, Gmail e Fotos.',
        steps=(
            'O documento continua salvo no computador.',
            'Apague arquivos grandes no Drive (ou na lixeira dele) e clique em Tentar novamente.',
        ),
        short='O Google Drive está cheio. O documento continua no computador.',
        actions=(RETRY,),
    ),
    'drive_failed': Friendly(
        title='Não deu para enviar ao Google Drive',
        what='O envio ao Google Drive não terminou.',
        why='A internet pode ter oscilado ou o Drive pode estar sem espaço.',
        steps=(
            'O documento continua salvo no seu computador.',
            'Tente de novo em alguns minutos.',
        ),
        short='O envio ao Drive falhou. O documento continua no computador.',
        actions=(RETRY,),
    ),
    'file_missing': Friendly(
        title='O documento não foi encontrado',
        what='Não achei o documento no lugar em que ele foi salvo.',
        why='Ele pode ter sido movido, renomeado ou apagado.',
        steps=('Abra a pasta de documentos para conferir.',),
        short='Documento não encontrado. Ele pode ter sido movido ou apagado.',
        actions=(),
    ),
    'print_failed': Friendly(
        title='Não consegui mandar para a impressora',
        what='O documento não foi enviado para imprimir.',
        why='Isso costuma acontecer quando a impressora está desligada ou sem papel, ou quando nenhuma '
        'impressora foi escolhida no computador.',
        steps=(
            'Confira se a impressora está ligada e tente de novo.',
            'Ou clique em Abrir documento e imprima por lá, em Arquivo → Imprimir.',
        ),
        short='Não deu para imprimir direto. Abra o documento e imprima por lá.',
        actions=(),
    ),
    'document_open': Friendly(
        title='O documento está aberto no Word',
        what='Não consegui atualizar o documento porque ele está aberto em outro programa.',
        why='Enquanto o documento fica aberto, o Word (ou outro programa) não deixa ninguém mexer no arquivo.',
        steps=(
            'Feche o documento no Word. Se pedir para salvar, salve.',
            'Volte aqui e clique em Tentar novamente.',
        ),
        short='O documento está aberto no Word. Feche-o e tente de novo.',
        actions=(RETRY,),
    ),
    'name_missing': Friendly(
        title='Falta o seu nome',
        what='Não criei os documentos porque o seu nome está em branco.',
        why='O seu nome vai no final de cada receita, como quem a escreveu ("Receita escrita por…").',
        steps=(
            'Clique em Abrir Configurações e escreva o seu nome em Aparência.',
            'Salve e clique em Criar documento de novo.',
        ),
        short='Falta o seu nome: escreva em Configurações → Aparência.',
        actions=(OPEN_SETTINGS,),
    ),
    'disk': Friendly(
        title='Não consegui salvar no computador',
        what='Não foi possível gravar o arquivo no computador.',
        why='O disco pode estar cheio, ou a pasta pode estar protegida ou aberta em outro programa.',
        steps=(
            'Feche o documento no Word, se estiver aberto.',
            'Libere um pouco de espaço no computador.',
            'Se continuar, escolha outra pasta para os documentos.',
        ),
        short='Não consegui salvar no computador. Confira o espaço e se o arquivo está aberto.',
        actions=(RETRY, CHOOSE_FOLDER, OPEN_SETTINGS),
    ),
    'folder_unavailable': Friendly(
        title='Não encontrei a pasta dos documentos',
        what='A pasta escolhida para guardar os documentos não está disponível.',
        why='Ela pode estar num pen drive ou num disco que foi desconectado, ou foi apagada ou mudou de lugar.',
        steps=(
            'Se a pasta fica num pen drive ou num disco, conecte de novo e clique em Tentar novamente.',
            'Ou clique em Escolher pasta agora: os documentos são criados lá em seguida.',
        ),
        short='A pasta dos documentos não está disponível. Escolha outra ou conecte o disco.',
        actions=(CHOOSE_FOLDER, RETRY),
    ),
    'links_not_videos': Friendly(
        title='Esses links não levam a um vídeo',
        what='Os links colados levam a uma playlist, a um canal ou a um trecho (clip), e não ao vídeo da receita.',
        why='No YouTube, compartilhar uma playlist, um canal ou um trecho gera um link diferente do link do vídeo.',
        steps=(
            'Abra o link no YouTube e clique no vídeo da receita.',
            'Copie o endereço desse vídeo (ou use Compartilhar → Copiar link) e cole aqui de novo.',
        ),
        short='O link não leva a um vídeo.',
        actions=(),
    ),
    'backup_failed': Friendly(
        title='Não consegui fazer a cópia de segurança',
        what='A cópia dos seus modelos, variáveis e configurações não pôde ser gravada.',
        why='A pasta das cópias não existe mais, está sem espaço, ou o Google Drive estava ocupado com ela.',
        steps=(
            'Clique em Tentar novamente daqui a pouco.',
            'Se continuar, escolha outra pasta para as cópias em Configurações → Rotina.',
        ),
        short='A cópia de segurança não pôde ser gravada.',
        actions=(RETRY, OPEN_SETTINGS),
    ),
    'backup_not_ours': Friendly(
        title='Este arquivo não é uma cópia do programa',
        what='O arquivo escolhido não é uma cópia de segurança do Esquematizador.',
        why='É fácil escolher sem querer outro arquivo parecido, com o mesmo tipo de ícone.',
        steps=('Escolha um arquivo chamado "Esquematizador-copia-…" (com a data no nome).',),
        short='Este arquivo não é uma cópia do Esquematizador.',
        actions=(),
    ),
    'backup_damaged': Friendly(
        title='Não deu para usar esta cópia',
        what='A cópia de segurança não pôde ser lida até o fim. Nada foi mudado neste computador.',
        why='A cópia pode ainda estar chegando pelo Google Drive, ou ficou incompleta.',
        steps=(
            'Se ela está no Google Drive, espere o Google Drive terminar de copiar e tente de novo.',
            'Ou escolha uma cópia de outra data.',
        ),
        short='A cópia não pôde ser lida até o fim.',
        actions=(),
    ),
    'update_offline': Friendly(
        title='Não consegui baixar a atualização',
        what='A versão nova não terminou de chegar.',
        why='A internet pode ter oscilado enquanto ela chegava.',
        steps=(
            'Nada foi alterado: o programa continua funcionando como antes.',
            'Tente de novo quando a internet estiver estável.',
        ),
        short='A atualização não terminou de chegar. Nada foi alterado.',
        actions=(RETRY,),
    ),
    'update_damaged': Friendly(
        title='A atualização chegou com defeito',
        what='O arquivo baixado não passou na conferência de segurança.',
        why='A internet pode ter caído no meio do caminho.',
        steps=(
            'Nada foi alterado: o programa continua funcionando como antes.',
            'Tente atualizar de novo mais tarde.',
        ),
        short='A atualização chegou com defeito. Nada foi alterado.',
        actions=(RETRY,),
    ),
    'update_failed': Friendly(
        title='Não deu para concluir a atualização',
        what='A nova versão não pôde ser instalada.',
        why='Pode ter faltado espaço no computador ou permissão para trocar os arquivos.',
        steps=(
            'O programa voltou para a versão anterior e continua funcionando.',
            'Tente de novo mais tarde. Se continuar, peça ajuda.',
        ),
        short='A atualização não foi concluída. A versão anterior continua funcionando.',
        actions=(RETRY,),
    ),
    'update_mac_location': Friendly(
        title='O programa está numa pasta que não pode ser atualizada',
        what='Não consegui colocar a versão nova porque o programa está sendo aberto direto da pasta '
        + on_site('Downloads')
        + ' (ou de outra pasta protegida).',
        why='O Mac só deixa trocar programas que estão na pasta Aplicativos.',
        steps=(
            'Feche o programa e arraste o Esquematizador para a pasta Aplicativos.',
            'Abra de novo por lá e clique em Atualizar agora.',
        ),
        short='Arraste o programa para a pasta Aplicativos e tente atualizar de novo.',
        actions=(),
    ),
    'update_linux_location': Friendly(
        title='O programa está numa pasta que não pode ser atualizada',
        what='Não consegui colocar a versão nova porque não é possível gravar na pasta onde o programa está.',
        why='Algumas pastas só deixam gravar com senha de administrador.',
        steps=(
            'Mova o arquivo do Esquematizador para uma pasta sua, como a pasta pessoal.',
            'Abra de novo por lá e clique em Atualizar agora.',
        ),
        short='Mova o programa para uma pasta sua e tente atualizar de novo.',
        actions=(),
    ),
    'components_offline': Friendly(
        title='Não consegui baixar as peças para ouvir os vídeos',
        what='As peças extras não terminaram de chegar.',
        why='A internet pode ter oscilado, ou o site onde elas ficam estava fora do ar.',
        steps=(
            'Nada foi alterado: as receitas continuam sendo lidas pelas legendas.',
            'Tente de novo em Configurações → Inteligência artificial → Baixar as peças agora.',
        ),
        short='Não consegui baixar as peças para ouvir os vídeos. As legendas continuam funcionando.',
        actions=(RETRY,),
    ),
    'components_damaged': Friendly(
        title='As peças para ouvir os vídeos chegaram com defeito',
        what='O arquivo baixado não passou na conferência de segurança, então não foi usado.',
        why='A internet pode ter caído no meio do caminho.',
        steps=('Tente baixar de novo mais tarde.',),
        short='As peças chegaram com defeito e não foram usadas. Tente de novo mais tarde.',
        actions=(RETRY,),
    ),
    'components_failed': Friendly(
        title='As peças para ouvir os vídeos não estão funcionando',
        what='Uma das peças extras não conseguiu abrir.',
        why='Ela pode ter sido apagada ou estar desatualizada.',
        steps=(
            'Abra Configurações → Inteligência artificial e clique em Baixar as peças agora.',
            'Enquanto isso, as receitas continuam sendo lidas pelas legendas.',
        ),
        short='As peças para ouvir os vídeos não abriram. Baixe de novo em Configurações.',
        actions=(OPEN_AI,),
    ),
    'components_blocked': Friendly(
        title='O antivírus bloqueou uma peça do programa',
        what='A peça que tira o áudio dos vídeos foi impedida de abrir.',
        why='Alguns antivírus desconfiam de programas baixados que eles ainda não conhecem.',
        steps=(
            'No antivírus, permita a pasta "componentes" dentro da pasta de dados do Esquematizador.',
            'Se preferir, desligue "ouvir os vídeos" em Configurações → Inteligência artificial: as legendas continuam funcionando.',
        ),
        short='O antivírus bloqueou a peça que ouve os vídeos. As legendas continuam funcionando.',
        actions=(OPEN_DATA,),
    ),
    'audio_unavailable': Friendly(
        title='Não deu para ouvir este vídeo',
        what='O YouTube não deixou baixar o áudio deste vídeo.',
        why='Isso costuma acontecer com vídeos privados, só para membros ou com restrição de idade.',
        steps=('Abra o vídeo e confira os ingredientes.',),
        short='Não deu para ouvir este vídeo. Confira os ingredientes no vídeo.',
        actions=(OPEN_VIDEO,),
    ),
    'audio_too_long': Friendly(
        title='O vídeo é longo demais para ouvir',
        what='O áudio deste vídeo passou do tamanho que o serviço aceita de uma vez.',
        why='O plano gratuito aceita arquivos de áudio de até 25 MB (pouco mais de uma hora de fala).',
        steps=('Abra o vídeo e confira os ingredientes.',),
        short='O vídeo é longo demais para ouvir. Confira os ingredientes no vídeo.',
        actions=(OPEN_VIDEO,),
    ),
    'youtube_blocked': Friendly(
        title='O YouTube pediu uma pausa na leitura dos vídeos',
        what='O YouTube não deixou o programa ler as legendas nem ouvir alguns vídeos agora.',
        why='Isso costuma acontecer com VPN, com internet que muita gente divide (como a de empresas '
        'e de alguns provedores de casa) ou depois de muitos vídeos seguidos. A pausa passa sozinha.',
        steps=(
            'Espere uns 30 minutos e clique em Tentar ouvir de novo, na própria receita.',
            'Se estiver usando VPN, desligue. Desligar o roteador do Wi-Fi por um minuto e ligar de novo também costuma ajudar.',
            'Enquanto isso, abra o vídeo e escreva os ingredientes na receita: o documento sai normalmente.',
        ),
        short='O YouTube pediu uma pausa e não deixou ouvir o vídeo agora. Tente mais tarde.',
        actions=(RETRY, OPEN_VIDEO),
    ),
    'audio_refused': Friendly(
        title='O YouTube não entregou o áudio agora',
        what='O YouTube recusou a entrega do áudio deste vídeo, mesmo depois de uma segunda tentativa.',
        why='Às vezes ele recusa por alguns minutos, sem motivo aparente.',
        steps=(
            'Tente ouvir este vídeo de novo daqui a pouco.',
            'Enquanto isso, confira os ingredientes no vídeo.',
        ),
        short='O YouTube não entregou o áudio agora. Tente de novo daqui a pouco.',
        actions=(RETRY, OPEN_VIDEO),
    ),
    'audio_failed': Friendly(
        title='Não consegui ouvir o vídeo',
        what='O áudio do vídeo não pôde ser baixado agora.',
        why='O YouTube muda de vez em quando; a peça que ouve os vídeos se atualiza sozinha em poucos dias.',
        steps=(
            'Tente buscar esta receita de novo mais tarde.',
            'Enquanto isso, confira os ingredientes no vídeo.',
        ),
        short='Não consegui ouvir o vídeo agora. Tente de novo mais tarde.',
        actions=(RETRY, OPEN_VIDEO),
    ),
    'pdf_unavailable': Friendly(
        title='Não encontrei um programa para criar o PDF',
        what='Para transformar o documento em PDF, o Esquematizador usa o Word ou o LibreOffice.',
        why='Nenhum dos dois foi encontrado neste computador.',
        steps=(
            'Abra o documento no Word e use Arquivo → Salvar como → PDF.',
            'Ou instale o LibreOffice, que é gratuito, e tente de novo.',
        ),
        short='Não encontrei o Word nem o LibreOffice para criar o PDF.',
        actions=(),
    ),
    'pdf_failed': Friendly(
        title='Não deu para criar o PDF',
        what='O documento não pôde ser transformado em PDF.',
        why='Isso costuma acontecer quando o documento está aberto ou o Word está mostrando alguma janela.',
        steps=(
            'Feche o Word e tente de novo.',
            'Se continuar, abra o documento e use Arquivo → Salvar como → PDF.',
        ),
        short='Não deu para criar o PDF. Feche o Word e tente de novo.',
        actions=(RETRY,),
    ),
    'unexpected': Friendly(
        title='Algo deu errado',
        what='Aconteceu um problema inesperado.',
        why='Pode ter sido uma falha passageira.',
        steps=(
            'Clique em Tentar novamente.',
            'Se continuar, clique em Mostrar detalhes técnicos e mande uma foto da tela para quem cuida do programa.',
        ),
        short='Algo deu errado. Tente de novo.',
        actions=(RETRY, OPEN_DATA),
    ),
}


def describe(kind: str) -> Friendly:
    """Friendly explanation for ``kind`` (unknown kinds get the generic one)."""
    return CATALOG.get(kind) or CATALOG['unexpected']


class AppError(Exception):
    """A problem with a kind (for the friendly texts) and optional technical detail."""

    def __init__(self, kind: str = 'unexpected', detail: str = '', message: str | None = None) -> None:
        self.kind = kind if kind in CATALOG else 'unexpected'
        self.detail = detail
        super().__init__(message or describe(self.kind).short)

    @property
    def friendly(self) -> Friendly:
        """The plain explanation for this error's kind."""
        return describe(self.kind)


_LINK = re.compile(r'(?:https?|file)://\S+', re.I)
_FOLDER = re.compile(
    r'(?:[A-Za-z]:[\\/]+(?:Users|Documents and Settings)|/(?:home|Users))[\\/]+[^\\/:;,)\n]+', re.I
)
_EMAIL = re.compile(r'[\w.+-]+@[\w-]+\.[\w.]+')
# The connection's own address, when an error mentions it outside a link (IPv4, or IPv6 with at
# least four groups, so a time like 12:30:45 stays).
_IP = re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b|\b[0-9a-f]{1,4}(?::[0-9a-f]{0,4}){3,7}(?![\w:])', re.I)
_SECRET = re.compile(r'\b(?:gsk_|AIza|ya29\.|gh[pousr]_|GOCSPX[-])[\w-]{8,}|\b[A-Za-z0-9_-]{32,}\b')


def private_free(text: str) -> str:
    """Technical text safe to copy and send: no links (they carry the connection's address), no
    personal folders, e-mails or anything that looks like a key."""
    text = _LINK.sub('<link>', str(text))
    text = _FOLDER.sub('<pasta>', text)
    text = _EMAIL.sub('<e-mail>', text)
    text = _IP.sub('<endereço>', text)
    return _SECRET.sub('<código>', text)


def support_report(kind: str, details: str, version: str, system: str, extra: str = '') -> str:
    """The text "Copiar detalhes" puts on the clipboard, for whoever helps her."""
    lines = [f'Esquematizador {version} · {system}', f'Problema: {kind}']
    if extra:
        lines.append(extra)
    if details:
        lines.append('Detalhes: ' + details)
    return private_free('\n'.join(lines))


def technical_details(exc: Exception) -> str:
    """A compact, key-free description for the collapsed 'detalhes técnicos' area."""
    detail = getattr(exc, 'detail', '')
    name = type(exc).__name__
    return f'{name}: {detail}' if detail else name
