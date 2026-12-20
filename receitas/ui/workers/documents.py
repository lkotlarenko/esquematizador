"""Creating Word documents and updating an existing one ("Atualizar documento")."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from receitas.documents.templates import ingredient_case, list_style
from receitas.documents.updater import block_lines, list_changes, snapshot, update_ingredient_section
from receitas.documents.variables import VariableLibrary
from receitas.domain.names import needs_names, wants_names
from receitas.domain.review import eligible_for_export, needs_warning
from receitas.errors import OPEN_SETTINGS, AppError, describe, technical_details
from receitas.services.drive import documents_root
from receitas.services.groq import fill_inline_names
from receitas.services.http import ServiceError
from receitas.storage.recovery import diagnostic
from receitas.ui import feedback
from receitas.ui.state import AppBase, Row, window


class DocumentsMixin(AppBase):
    """Documents on this computer."""

    def name_missing(self) -> bool:
        """True (and a calm explanation) when her name is empty: documents are never made unsigned."""
        if str(self.settings.get('author', '')).strip():
            return False
        feedback.show_error(
            window(self), 'name_missing', actions={OPEN_SETTINGS: lambda: self.settings_window('appearance')}
        )
        return True

    def export(self) -> None:
        if self.busy or not self.check_edits() or self.name_missing():
            return
        rows = self.exportable()
        if not rows:
            self.toast('Nenhuma receita pronta ainda: confira e aprove as listas primeiro.', 'info')
            return
        self.auto_after_export = bool(
            self.settings['auto_upload'] and self.settings['drive_mode'] != 'off' and rows
        )
        self.start(rows, self.export_worker)

    def export_one(self, vid: str | None = None) -> None:
        """Create the document for just this recipe."""
        r = self.get(vid)
        if not r or self.busy or not self.check_edits() or self.name_missing():
            return
        if r.get('file') or not eligible_for_export(r, self.settings['auto_generate']):
            self.toast('Confira e aprove esta receita antes de criar o documento.', 'info')
            return
        self.auto_after_export = bool(self.settings['auto_upload'] and self.settings['drive_mode'] != 'off')
        self.start([r], self.export_worker)

    # --- creating documents -------------------------------------------------------
    def export_worker(self, rows: list[Row], s: dict[str, Any], k: dict[str, str], iso: str) -> None:
        from receitas.documents.writer import save_document  # python-docx loads with the first document

        variables = VariableLibrary(self.home)
        root = str(documents_root(s))  # Direct mode never writes into the Drive for desktop folder
        try:
            Path(root).mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            # A pen drive or disk that was unplugged, or a folder that's gone: one calm
            # explanation with "Escolher pasta agora", instead of the same failure per recipe.
            diagnostic(self.home, exc, 'pasta dos documentos')
            for r in rows:
                r.update(
                    status='save_error',
                    error_kind='folder_unavailable',
                    error_detail=technical_details(exc),
                    note=describe('folder_unavailable').short,
                )
                self.emit(r)
            self.notice('folder_unavailable')
            return
        # With Google Drive, Drive holds the real document: a recipe made again replaces its own
        # earlier copy here (kept in document-backups) instead of becoming "Receita (2)".
        replace_own = s.get('drive_mode', 'off') != 'off'
        names_wanted = wants_names(s, variables.load())
        for r in rows:
            if self.stop.is_set():
                break
            self.events.put(('working', r['name'] or r['id']))
            if names_wanted and needs_names(r):
                # The names for {ingredientes_linha}, asked once per list (kept on the recipe);
                # without them the document still uses names made by rules.
                try:
                    fill_inline_names(r, k.get('GROQ_API_KEY', ''), self.stop)
                except Exception as exc:  # Pausar included: this document is still made
                    if not isinstance(exc, ServiceError):
                        diagnostic(self.home, exc, 'nomes dos ingredientes')
            try:
                warning = needs_warning(r)
                values, rotation = variables.draw()  # her own {variables}: chosen for this recipe
                r['file'] = save_document(
                    r,
                    s['template_data'],
                    iso,
                    root,
                    automatic=s['auto_generate'],
                    author=s['author'],
                    brand=s,
                    variables=values,
                    replace_own=replace_own,
                    backups=self.home / 'document-backups' / iso,
                )
                variables.commit(rotation)  # only now: a document that failed used up nothing
                # What this document says, so its preview shows the same words (not a new example).
                r['variable_values'] = {k: v for k, v in values.items() if v}
                r['status'] = 'saved'
                r['created'] = datetime.now().isoformat(timespec='seconds')  # the day it was really made
                r['export_warning'] = warning
                r['error_kind'] = ''
                r['error_detail'] = ''
                r.update(
                    snapshot(
                        r,
                        bullets=list_style(s['template_data']) != 'none',
                        case=ingredient_case(s['template_data']),
                    )
                )
                if not warning:
                    r['note'] = 'Documento criado.'
            except Exception as exc:
                diagnostic(self.home, exc, 'exportação')
                r['status'] = 'save_error'
                if isinstance(exc, ValueError):
                    r['error_kind'] = ''
                    r['error_detail'] = ''
                    r['note'] = str(exc)
                else:
                    r['error_kind'] = 'disk'
                    r['error_detail'] = technical_details(exc)
                    r['note'] = 'Não consegui criar o documento.'
            self.emit(r)

    # --- updating an existing document ---------------------------------------
    def update_again(self, vid: str) -> None:
        """ "Tentar novamente" after the document was open in Word: the same update, asked again."""
        if self.get(vid) is None:
            return
        self.select_row(vid)
        self.update_document()

    def update_document(self) -> None:
        r = self.get()
        if not r or not r.get('file') or self.busy:
            return
        if not self.save_review():
            return
        if not r['ingredients'].strip():
            self.inform('A lista está vazia', 'Escreva os ingredientes antes de atualizar o documento.')
            return
        if not (r.get('document_dirty') or r.get('export_warning')):
            return
        remote = r.get('uploaded', '')
        extra = (
            '\n\nA cópia na pasta do Google Drive também será atualizada.'
            if remote and not remote.startswith(('http://', 'https://'))
            else '\n\nA cópia que está no Google Drive (na internet) não muda sozinha: depois atualize por lá também.'
            if remote
            else ''
        )
        edited = list_changes(r['file'], r) if Path(r['file']).is_file() else None
        if edited is not None:
            if not self.ask_replace_edited(r, edited):
                return
            r['_replace_edits'] = True
        elif not feedback.ask(
            window(self),
            'Atualizar o documento?',
            'Vou trocar somente a lista de ingredientes no Word e tirar o aviso "CONFERIR LISTA". '
            'O modo de preparo e o resto do texto ficam como estão, e guardo uma cópia de segurança antes.'
            + extra
            + '\n\nAntes de continuar, feche o documento no Word.',
            confirm='Atualizar documento',
            cancel='Agora não',
        ):
            return
        if 'document_ingredients' not in r:
            r.update(snapshot(r))
        self.auto_after_export = bool(
            self.settings['auto_upload'] and self.settings['drive_mode'] != 'off' and not r.get('uploaded')
        )
        self.start([r], self.update_worker)
        r.pop('_replace_edits', None)  # the choice is for this update only (the worker got its copy)

    def ask_replace_edited(self, r: Row, edited: Any) -> bool:
        """She changed the list in Word: show both versions and let her decide (keeping is the default)."""
        new = block_lines(
            r['ingredients'],
            False,
            r.get('source_kind', 'description'),
            r.get('document_bullets', False),
            r.get('document_case', 'original'),
        )
        expected = set(edited.expected)
        changed = [i for i, line in enumerate(edited.found) if line not in expected]
        message = (
            'Parece que você mudou a aparência de alguns ingredientes no Word (negrito, cor…).'
            if edited.formatting and not changed
            else 'Você mudou a lista de ingredientes no Word. As linhas em destaque são as que você escreveu ou mudou.'
        )
        return bool(
            feedback.compare(
                window(self),
                'Você mudou a lista no Word',
                message
                + '\n\nO modo de preparo e o resto do documento nunca são mexidos. Se usar a lista nova, '
                'só a lista é trocada e uma cópia de segurança é guardada antes.',
                ('Agora no Word', edited.found),
                ('Lista nova do programa', new),
                [('Manter o que está no Word', False, 'primary'), ('Usar a lista nova', True, 'ghost')],
                changed=changed,
                escape=False,
            )
        )

    def update_worker(self, rows: list[Row], s: dict[str, Any], k: dict[str, str], iso: str) -> None:
        for r in rows:
            if self.stop.is_set():
                break
            self.events.put(('working', r['name']))
            try:
                backup_dir = self.home / 'document-backups' / iso
                replace = bool(r.pop('_replace_edits', False))
                backup = update_ingredient_section(r['file'], r, backup_dir, replace_edits=replace)
            except AppError as exc:
                # e.g. the document is open in Word: the calm three-part explanation, once.
                r['note'] = str(exc)
                r['error_kind'] = ''
                r['error_detail'] = ''
                self.notice(exc.kind)
                self.emit(r)
                continue
            except Exception as exc:
                diagnostic(self.home, exc, 'atualizar documento')
                if isinstance(exc, ValueError):
                    r['note'] = str(exc)
                    self.notice(message=str(exc))
                else:
                    r['note'] = 'Não consegui atualizar o documento.'
                    self.notice('disk')
                self.emit(r)
                continue
            remote = r.get('uploaded', '')
            remote_issue = ''
            if remote:
                if remote.startswith(('http://', 'https://')):
                    remote_issue = 'Atualize a lista também no documento do Google Drive: ' + remote
                else:
                    try:
                        if Path(remote).resolve() != Path(r['file']).resolve():
                            update_ingredient_section(remote, r, backup_dir / 'drive', replace_edits=replace)
                    except Exception as exc:
                        diagnostic(self.home, exc, 'atualizar cópia Drive')
                        remote_issue = (
                            'A cópia na pasta do Google Drive não mudou. Feche o Word, abra a cópia do Drive '
                            'e atualize a lista à mão: ' + remote
                        )
            r.update(
                approved=True,
                export_warning=False,
                error_kind='',
                error_detail='',
                status='uploaded' if remote else 'saved',
                remote_update_required=bool(remote_issue),
                note='Ingredientes atualizados. Cópia de segurança guardada em: '
                + backup
                + (' | ' + remote_issue if remote_issue else ''),
            )
            r.update(snapshot(r))  # the document keeps its own list style
            self.emit(r)
            if remote_issue:
                self.notice(message=remote_issue)
