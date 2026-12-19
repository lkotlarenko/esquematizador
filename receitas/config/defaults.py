"""Default settings. Personal details are empty until the user fills them in."""

from pathlib import Path
from typing import Any

from receitas.documents.formatting import FORMAT_DEFAULTS
from receitas.documents.templates import BUILTIN_NAME
from receitas.domain.models import DEFAULT_SECOND
from receitas.domain.prompts import PROMPT

DEFAULTS: dict[str, Any] = {
    'model': 'openai/gpt-oss-120b',
    'prompt': PROMPT,
    'active_template': BUILTIN_NAME,
    'double_check': True,
    'cleanup_pass': True,
    'cleanup_model': DEFAULT_SECOND,
    # True once she picks the second-reading model herself: a new default then never replaces it.
    'cleanup_model_chosen': False,
    'shuffle_ingredients': True,
    'theme': 'auto',
    'output': str(Path.home() / 'Receitas'),
    'drive_mode': 'off',
    'sync_path': '',
    'drive_parent': '',
    'drive_folder_name': 'Receitas',
    'oauth_file': '',
    'drive_convert': False,
    'auto_upload': True,
    'auto_generate': False,
    'workers': 3,
    'parallel_checks': True,
    'effort': 'balanced',
    'portuguese_cleanup': True,
    'font_size': 12,
    # Her name: signs every recipe and greets her (first name). Required; asked by the welcome guide.
    'author': '',
    'transcript_fallback': True,
    'author_comment': True,  # 3.20: the channel's own comment, before captions and audio
    # Also listen to the video (Groq Whisper) when there is no list; needs the downloaded pieces.
    'listen_videos': True,
    # Offer recipe links found in the clipboard when the app opens or comes back to the front.
    'clipboard_check': True,
    'template_tutorial_seen': False,
    'seasonal_themes_off': False,  # "Desativar temas especiais (não recomendado)"
    'auto_transcribe_audio': False,  # listen to videos with no list, without asking again
    'audio_consent_asked': False,  # the one-time question was shown (or answered in Settings)
    'high_contrast': False,
    'reduce_motion': False,
    'auto_update_check': True,
    'show_thumbnails': True,
    'remind_waiting': False,
    # Cópia de segurança: once a week, into backup_folder ('' = the Google Drive folder, or next
    # to the documents). See storage/backup.py.
    'backup_auto': True,
    'backup_folder': '',
    # Open the recipes folder (Google Drive in the browser, or this computer) when new documents
    # are ready; asked once the first time (open_folder_asked). See ui/ready_folder.py.
    'open_folder_when_ready': False,
    'open_folder_asked': False,
    # The main window's last size and place ('' = centred, as on the first day).
    'window_geometry': '',
    # The template editor's last size and place, or 'zoomed' when it was maximised.
    'template_editor_geometry': '',
}


DEFAULTS.update(FORMAT_DEFAULTS)
