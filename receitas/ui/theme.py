"""Colours, fonts and text-widget styling for light, dark and high-contrast themes."""

import base64
import pkgutil
import sys
import tkinter as tk
from pathlib import Path
from tkinter import font as tkfont
from tkinter import ttk

# Light theme palette (dark and high-contrast palettes are defined in style()).
BG = '#fff8f4'
INK = '#392b38'
MUTED = '#756471'
ACCENT = '#9b4770'
PALE = '#f5e2ea'


# Preferred interface fonts per platform; the first installed one wins.
FONT_CANDIDATES = {
    'win32': ('Segoe UI', 'Tahoma', 'Arial'),
    'darwin': ('SF Pro Text', 'Helvetica Neue', 'Helvetica', 'Arial'),
    'linux': ('Inter', 'Cantarell', 'Noto Sans', 'Ubuntu', 'DejaVu Sans', 'Liberation Sans'),
}


def pick_font_family(root, platform=None):
    """Return a font family that exists on this computer (never a missing Windows-only font)."""
    platform = platform or sys.platform
    key = 'win32' if platform.startswith('win') else 'darwin' if platform == 'darwin' else 'linux'
    try:
        installed = {f.lower(): f for f in tkfont.families(root)}
    except tk.TclError:
        installed = {}
    for name in FONT_CANDIDATES[key]:
        if name.lower() in installed:
            return installed[name.lower()]
    return tkfont.nametofont('TkDefaultFont', root=root).actual('family')


class ThemeMixin:
    def install_icon(self):
        # The image is embedded inside the zipapp, independent of the working directory.
        try:
            data = pkgutil.get_data('receitas', 'icon.png')
            if data:
                self.app_icon = tk.PhotoImage(data=base64.b64encode(data).decode('ascii'))
                self.root.iconphoto(True, self.app_icon)
                if sys.platform == 'win32':
                    ico = Path(sys.argv[0]).resolve().with_name('Receitas.ico')
                    if ico.is_file():
                        self.root.iconbitmap(default=str(ico))
                self.header_icon = self.app_icon.subsample(8, 8)
        except (OSError, tk.TclError):
            pass

    def style(self):
        size = max(10, min(16, int(self.settings.get('font_size', 11))))
        contrast = self.settings.get('high_contrast', False)
        dark = self.settings.get('theme') == 'dark'
        if dark:
            bg, ink, muted, accent, pale = (
                ('#17131b', '#fff5fc', '#e4cadb', '#ffafdb', '#39283a')
                if contrast
                else ('#241e27', '#f9edf4', '#ceb8c7', '#f4a9d0', '#3d2d3e')
            )
            surface = '#302634'
            border = '#76556d' if contrast else '#594456'
            primary = '#8d3e6b'
            active = '#50364e'
            pressed = '#66435f'
            disabled = '#342d37'
            thumb = '#8c7187'
            trough = '#302633'
            tab = '#302633'
            select = '#65435d'
            warning = '#4c3529'
            error = '#4e2e39'
            success = '#29423b'
            highlight = '#314b3b'
            note = '#ffc28f'
        else:
            bg, ink, muted, accent, pale = (
                ('#ffffff', '#211823', '#453540', '#74204c', '#eed6e3')
                if contrast
                else ('#faf6f3', INK, '#6c5a67', '#9b4770', '#f2e4eb')
            )
            surface = '#ffffff'
            border = '#98778c' if contrast else '#e1d4db'
            primary = accent
            active = '#e9cedd'
            pressed = '#d9adc5'
            disabled = '#eee9ec'
            thumb = '#a6849a' if contrast else '#d5bfcc'
            trough = '#f0e8ed'
            tab = '#eee5e9'
            select = '#e9c7da'
            warning = '#fff0d8'
            error = '#fce1df'
            success = '#e8f2e7'
            highlight = '#e7f1dc'
            note = '#965129'
        self.palette = (bg, ink, muted, accent, pale)
        self.surface = surface
        self.border = border
        self.highlight = highlight
        self.root.configure(bg=bg)
        if not hasattr(self, 'font_family'):
            self.font_family = pick_font_family(self.root)
        if not hasattr(self, 'bodyfont'):
            self.bodyfont = tkfont.Font(root=self.root, family=self.font_family, size=size)
            self.headingfont = tkfont.Font(
                root=self.root, family=self.font_family, size=size + 1, weight='bold'
            )
            self.titlefont = tkfont.Font(
                root=self.root, family=self.font_family, size=size + 8, weight='bold'
            )
        else:
            self.bodyfont.configure(size=size)
            self.headingfont.configure(size=size + 1)
            self.titlefont.configure(size=size + 8)
        for name in ('TkDefaultFont', 'TkTextFont', 'TkMenuFont', 'TkHeadingFont'):
            tkfont.nametofont(name, root=self.root).configure(family=self.font_family, size=size)
        st = ttk.Style(self.root)
        st.theme_use('clam')
        st.configure(
            '.',
            font=self.bodyfont,
            background=bg,
            foreground=ink,
            fieldbackground=surface,
            bordercolor=border,
            lightcolor=bg,
            darkcolor=bg,
            troughcolor=trough,
            selectbackground=select,
            selectforeground=ink,
        )
        st.configure('TFrame', background=bg)
        st.configure('TLabel', background=bg, foreground=ink)
        st.configure('Title.TLabel', font=self.titlefont, foreground=accent)
        st.configure('Section.TLabel', font=self.headingfont)
        st.configure('Sub.TLabel', foreground=muted)
        st.configure('Warning.TLabel', foreground=note)
        st.configure('Credit.TLabel', font=self.headingfont, foreground=accent)
        st.configure(
            'TButton',
            width=0,
            padding=(10, 5),
            background=pale,
            borderwidth=1,
            relief='flat',
            bordercolor=pale,
            lightcolor=pale,
            darkcolor=pale,
        )
        st.map(
            'TButton',
            background=[('disabled', disabled), ('pressed', pressed), ('active', active)],
            foreground=[('disabled', muted)],
            bordercolor=[('focus', accent)],
        )
        st.configure(
            'Primary.TButton',
            background=primary,
            foreground='white',
            bordercolor=primary,
            lightcolor=primary,
            darkcolor=primary,
        )
        st.map(
            'Primary.TButton',
            background=[('disabled', disabled), ('pressed', '#6f284c'), ('active', '#84375d')],
            foreground=[('disabled', muted), ('!disabled', 'white')],
            bordercolor=[('focus', accent)],
        )
        st.configure(
            'Treeview',
            rowheight=max(31, size * 3),
            background=surface,
            fieldbackground=surface,
            borderwidth=1,
            bordercolor=border,
            foreground=ink,
        )
        st.map('Treeview', background=[('selected', select)], foreground=[('selected', ink)])
        st.configure(
            'Horizontal.TProgressbar',
            background=accent,
            troughcolor=pale,
            thickness=8,
            borderwidth=0,
            lightcolor=accent,
            darkcolor=accent,
        )
        st.configure('TNotebook', background=bg, borderwidth=0)
        st.configure('TNotebook.Tab', padding=(10, 6), background=tab, foreground=ink)
        st.map('TNotebook.Tab', background=[('selected', pale)], foreground=[('selected', accent)])
        for kind in ('TEntry', 'TCombobox', 'TSpinbox'):
            st.configure(
                kind,
                padding=6,
                fieldbackground=surface,
                foreground=ink,
                bordercolor=border,
                lightcolor=surface,
                darkcolor=surface,
                arrowcolor=accent,
                arrowsize=14,
                insertcolor=ink,
            )
            st.map(
                kind,
                fieldbackground=[('readonly', surface), ('disabled', disabled)],
                foreground=[('disabled', muted), ('readonly', ink)],
                bordercolor=[('focus', accent)],
                selectbackground=select,
                selectforeground=ink,
                background=[('active', active), ('!active', pale)],
            )
        for kind in ('TCheckbutton', 'TRadiobutton'):
            st.configure(
                kind,
                background=bg,
                foreground=ink,
                indicatorbackground=surface,
                indicatorforeground=accent,
                indicatormargin=4,
            )
            st.map(
                kind,
                background=[('active', pale)],
                foreground=[('disabled', muted)],
                indicatorbackground=[('selected', primary), ('!selected', surface)],
                indicatorforeground=[('selected', 'white'), ('!selected', accent)],
            )
        st.configure('TMenubutton', padding=(9, 5), background=pale, borderwidth=0, arrowcolor=accent)
        st.map('TMenubutton', background=[('active', active), ('disabled', disabled)])
        for axis in ('Vertical', 'Horizontal'):
            st.configure(
                axis + '.TScrollbar',
                width=15 if not contrast else 18,
                arrowsize=12,
                background=thumb,
                troughcolor=trough,
                bordercolor=trough,
                lightcolor=thumb,
                darkcolor=thumb,
                arrowcolor=muted,
                relief='flat',
                borderwidth=0,
            )
            st.map(axis + '.TScrollbar', background=[('pressed', accent), ('active', pressed)])
            st.layout(
                axis + '.TScrollbar',
                [
                    (
                        axis + '.Scrollbar.trough',
                        {
                            'sticky': 'nswe',
                            'children': [(axis + '.Scrollbar.thumb', {'sticky': 'nswe', 'expand': True})],
                        },
                    )
                ],
            )
        st.configure('TPanedwindow', background=bg)
        st.configure('Sash', sashthickness=7, gripcount=0)
        for key, value in [
            ('font', self.bodyfont),
            ('background', surface),
            ('foreground', ink),
            ('selectBackground', select),
            ('selectForeground', ink),
        ]:
            self.root.option_add('*TCombobox*Listbox.' + key, value)
        for key, value in [
            ('background', surface),
            ('foreground', ink),
            ('activeBackground', select),
            ('activeForeground', ink),
            ('disabledForeground', muted),
        ]:
            self.root.option_add('*Menu.' + key, value)
        for t in self.text_widgets[:]:
            if t.winfo_exists():
                self.apply_text_style(t)
            else:
                self.text_widgets.remove(t)
        if hasattr(self, 'tree'):
            for tag, color in [
                ('warning', warning),
                ('review', warning),
                ('error', error),
                ('save_error', error),
                ('upload_error', error),
                ('approved', success),
                ('uploaded', success),
                ('saved', success),
            ]:
                self.tree.tag_configure(tag, background=color, foreground=ink)
            self.source.tag_configure('evidence', background=highlight, foreground=ink)
            self.menu.configure(
                background=surface,
                foreground=ink,
                activebackground=select,
                activeforeground=ink,
                disabledforeground=muted,
            )

    def apply_text_style(self, t):
        bg, ink, muted, accent, pale = self.palette
        t.configure(
            font=self.bodyfont,
            bg=self.surface,
            fg=ink,
            insertbackground=ink,
            selectbackground=pale,
            selectforeground=ink,
            highlightthickness=1,
            highlightbackground=self.border,
            highlightcolor=accent,
        )

    def polish_text(self, t):
        self.text_widgets.append(t)
        self.apply_text_style(t)
        t.bind(
            '<Destroy>',
            lambda e: self.text_widgets.remove(t) if e.widget is t and t in self.text_widgets else None,
            add='+',
        )
        return t

    def textbox(self, parent):
        t = tk.Text(
            parent,
            wrap='word',
            height=4,
            width=1,
            font=(self.font_family, 11),
            bg='white',
            fg=INK,
            relief='flat',
            padx=8,
            pady=8,
            undo=True,
        )
        sb = ttk.Scrollbar(parent, command=t.yview)
        sb.pack(side='right', fill='y')
        t.pack(side='left', fill='both', expand=True)
        t.configure(yscrollcommand=sb.set)
        return self.polish_text(t)

    def adjust_access_size(self):
        size = self.settings.get('font_size', 11)
        if size >= 14:
            width = min(self.root.winfo_screenwidth() - 50, max(self.root.winfo_width(), 1050))
            height = min(self.root.winfo_screenheight() - 70, max(self.root.winfo_height(), 720))
            self.root.geometry(f'{width}x{height}')
