"""Small building blocks used by every window: the app icon, scaled sizes, cached icons, cards and
text boxes, and the Ctrl+ / Ctrl− text size."""

import sys
import tkinter as tk
from tkinter import ttk
from typing import Any

from PIL import Image, ImageTk

from receitas.storage.recovery import diagnostic
from receitas.system import compositor
from receitas.system.desktop import icon_file, set_windows_icon
from receitas.ui import app_icon, assets
from receitas.ui.state import AppBase

# One spacing scale for the whole app, in pixels at 100 % (``space()`` scales them for the screen).
SPACE = {'xs': 4, 'sm': 8, 'md': 12, 'lg': 16, 'xl': 24, 'xxl': 32}


class TextBox(tk.Text):
    """A text area that knows its rounded field (``container``) and whether it is read-only."""

    container: ttk.Frame
    bar: ttk.Scrollbar | None = None
    readonly: bool = False


class WidgetsMixin(AppBase):
    """Small building blocks: icon, scaled sizes, spacing, cards, text boxes, text size."""

    def install_icon(self) -> None:
        """The program's icon on every window, in the colours of the theme (``recolor_icon`` follows it).

        On Windows the ``.ico`` is set first, as the icon of any window; each one then gets its own,
        drawn at the sizes the title bar and the taskbar use, when it is shown (``dress_window``).
        """
        self._logos: dict[int, ImageTk.PhotoImage] = {}
        self.icon_tones = app_icon.tones(self.colors)
        # Only small ones (each place takes the one it needs); the Mac's Dock shows one, large.
        sizes = [256] if sys.platform == 'darwin' else [64, 48, 32, 24, 16]
        if self.px(100) > 125 and sys.platform != 'darwin':
            sizes.insert(0, 128)
        self.window_icons = [ImageTk.PhotoImage(self._window_icon(s), master=self.root) for s in sizes]
        try:
            self.root.iconphoto(True, *self.window_icons)
        except tk.TclError as exc:
            diagnostic(self.home, exc, 'ícone (imagem)')
        self.icon_path = icon_file() if sys.platform == 'win32' else None
        if self.icon_path is not None:
            try:
                self.root.iconbitmap(default=str(self.icon_path))
            except tk.TclError as exc:
                diagnostic(self.home, exc, 'ícone do Windows')
            self.dress_window(self.root)
            # The main window and every dialog, guide and editor window get it the moment they appear.
            for window_class in ('Tk', 'Toplevel'):
                self.root.bind_class(window_class, '<Map>', lambda e: self.dress_window(e.widget), add='+')
        if sys.platform == 'win32':
            # Title bars match the theme: set while each window is still out of sight (ui/present),
            # so a dark window never shows a white bar on top, not even for one frame.
            for window_class in ('Tk', 'Toplevel'):
                self.root.bind_class(window_class, '<Map>', lambda e: self.frame_theme(e.widget), add='+')

    def _window_icon(self, size: int) -> Image.Image:
        draw = app_icon.for_dock if sys.platform == 'darwin' else app_icon.picture
        return draw(size, self.icon_tones)

    def recolor_icon(self) -> None:
        """Another theme: the same pictures, repainted, so every place that shows one follows at once."""
        tones = app_icon.tones(self.colors)
        if tones == getattr(self, 'icon_tones', tones):
            return  # the same colours, or no icon yet (the first style, before the window is built)
        self.icon_tones = tones
        for size, logo in self._logos.items():
            logo.paste(app_icon.picture(size, tones))
        for photo in self.window_icons:
            photo.paste(self._window_icon(photo.width()))
        try:
            self.root.iconphoto(True, *self.window_icons)  # and the windows still to come
        except tk.TclError:
            pass
        for window in self.open_windows():
            if self.icon_path is not None:
                self.dress_window(window)
            elif window is not self.root:
                try:
                    window.iconphoto(False, *self.window_icons)
                except tk.TclError:
                    pass

    def app_logo(self, size: int) -> ImageTk.PhotoImage:
        """The program's icon for the inside of a window, sharp at this screen's scale."""
        size = self.px(size)
        if size not in self._logos:
            self._logos[size] = ImageTk.PhotoImage(app_icon.picture(size, self.icon_tones), master=self.root)
        return self._logos[size]

    def open_windows(self) -> list[tk.Tk | tk.Toplevel]:
        """The main window and every other one open now."""
        found: list[tk.Tk | tk.Toplevel] = []
        stack: list[tk.Misc] = [self.root]
        while stack:
            window = stack.pop()
            try:
                stack.extend(window.winfo_children())
            except tk.TclError:
                continue
            if isinstance(window, (tk.Tk, tk.Toplevel)):
                found.append(window)
        return found

    def frame_theme(self, window: tk.Misc, repaint: bool = False) -> bool:
        """Draw this window's title bar dark in the dark theme, light otherwise (Windows)."""
        if not isinstance(window, (tk.Tk, tk.Toplevel)):
            return False
        dark = bool(getattr(self, 'dark_mode', False))
        if getattr(window, '_dark_frame', None) == dark:
            return True
        try:
            if not window.winfo_ismapped():
                return False  # Windows makes its frame when it is shown: <Map> comes back here
            handle = int(window.wm_frame(), 16)
        except (tk.TclError, ValueError):
            return False
        if not compositor.dark_frame(handle, dark):
            return False
        setattr(window, '_dark_frame', dark)  # noqa: B010 - a mark on a Tk window, not a real attribute
        if repaint:
            compositor.repaint_frame(handle)
        return True

    def frame_theme_all(self) -> None:
        """After switching between light and dark: every open window's title bar follows."""
        if sys.platform != 'win32':
            return
        for window in self.open_windows():
            self.frame_theme(window, repaint=True)

    def dress_window(self, window: tk.Misc) -> None:
        """Put the icon on one window's title bar and taskbar button (Windows); harmless to repeat."""
        if self.icon_path is None or not isinstance(window, (tk.Tk, tk.Toplevel)):
            return
        tones = self.icon_tones
        worn = getattr(window, '_icon_tones', None)
        if worn == tones:
            return
        try:
            if worn is None:
                window.iconbitmap(str(self.icon_path))
            # Windows creates the window's frame when it is first shown; until then only Tk's icon is set.
            done = set_windows_icon(
                int(window.wm_frame(), 16),
                ' '.join(tones),
                lambda size: (
                    app_icon.picture(size, tones)
                    .transpose(Image.Transpose.FLIP_TOP_BOTTOM)
                    .tobytes('raw', 'BGRA')
                ),
            )
            setattr(window, '_icon_tones', tones if done else None)  # noqa: B010 - a mark on a Tk window
        except (tk.TclError, ValueError, OSError):
            pass

    # --- drawing helpers -------------------------------------------------
    def px(self, value: float) -> int:
        """Scale a size for high-resolution screens."""
        return max(1, round(value * getattr(self, 'ui_scale', 1.0)))

    def space(self, size: str) -> int:
        """A step of the spacing scale (``'xs'`` 4 … ``'xxl'`` 32), scaled for the screen."""
        return self.px(SPACE[size])

    def icon(
        self,
        name: str,
        size: int = 18,
        color: str | None = None,
        key: Any = None,
        background: str | None = None,
    ) -> ImageTk.PhotoImage:
        """A cached PhotoImage icon in the current theme colours.

        With ``background`` (the colour it always sits on) it is made opaque, which Windows paints
        much faster in places that are repainted often, such as the recipe cards.
        """
        color = color or self.colors['ink']
        size = self.px(size)
        cache_key = (name, size, color, background)
        if cache_key not in self._icon_cache:
            img = assets.icon(name, size, color)
            if background:
                img = assets.flatten(img, background)
            self._icon_cache[cache_key] = ImageTk.PhotoImage(img, master=self.root)
        return self._icon_cache[cache_key]

    def button_icon(self, name: str, size: int = 18, color: str | None = None) -> Any:
        """An icon for a button, with its own muted copy for when the button is disabled.

        Without that copy, Windows draws a disabled button's picture itself, grey and "etched"
        (a 3D emboss that looks broken next to the app's flat colours). With it, the picture just
        fades to the same muted colour as the disabled text.
        """
        return (self.icon(name, size, color), 'disabled', self.icon(name, size, self.colors['disabled_ink']))

    # Inner padding of every rounded container, all on the spacing scale (``SPACE``).
    CARD_PADDING: dict[str, int | tuple[int, int]] = {
        'Card.TFrame': SPACE['lg'],
        'CardSelected.TFrame': SPACE['lg'],
        'CardHover.TFrame': SPACE['lg'],
        'Hero.TFrame': SPACE['xl'],
        'Field.TFrame': SPACE['sm'],
        'FieldFocus.TFrame': SPACE['sm'],
        'ReadonlyField.TFrame': SPACE['sm'],
        'Inset.TFrame': SPACE['md'],
        'Toast.TFrame': (SPACE['lg'], SPACE['md']),
        'Look.TFrame': (SPACE['lg'], SPACE['sm']),
        'Ready.TFrame': (SPACE['lg'], SPACE['sm']),
        'Attention.TFrame': (SPACE['lg'], SPACE['sm']),
        'Queued.TFrame': (SPACE['lg'], SPACE['sm']),
    }

    def card(self, parent: tk.Misc, style: str = 'Card.TFrame', padding: Any = None) -> ttk.Frame:
        """A rounded container; ttk frames take padding per widget, so it is set here."""
        pad = self.CARD_PADDING.get(style, 12) if padding is None else padding
        pad = tuple(self.px(p) for p in pad) if isinstance(pad, tuple) else self.px(pad)
        return ttk.Frame(parent, style=style, padding=pad)

    def apply_text_style(self, t: tk.Text) -> None:
        c = self.colors
        readonly = getattr(t, 'readonly', False)
        t.configure(
            font=self.bodyfont,
            bg=c['field'] if not readonly else c['surface_alt'],
            fg=c['ink'],
            insertbackground=c['ink'],
            selectbackground=c['select'],
            selectforeground=c['ink'],
            highlightthickness=0,
            borderwidth=0,
            relief='flat',
        )
        container = getattr(t, 'container', None)
        if container is not None:
            container.configure(style='ReadonlyField.TFrame' if readonly else 'Field.TFrame')
        bar = getattr(t, 'bar', None)
        if bar is not None:  # its track takes the box's own colour
            bar.configure(style=f'{"Inset" if readonly else "Field"}.Vertical.TScrollbar')
        t.tag_configure('evidence', background=c['highlight'], foreground=c['ink'])
        t.tag_configure('placeholder', foreground=c['muted'])

    def polish_text(self, t: TextBox) -> TextBox:
        self.text_widgets.append(t)
        self.apply_text_style(t)
        t.bind(
            '<Destroy>',
            lambda e: self.text_widgets.remove(t) if e.widget is t and t in self.text_widgets else None,
            add='+',
        )
        return t

    def textbox(
        self, parent: tk.Misc, height: int = 4, readonly: bool = False, scroll: bool = True
    ) -> TextBox:
        """A multi-line text area inside a rounded field (focus shows an accent border)."""
        container = self.card(parent, 'Field.TFrame')
        t = TextBox(
            container, wrap='word', height=height, width=1, padx=self.px(6), pady=self.px(4), undo=True
        )
        t.container = container
        t.readonly = readonly
        if scroll:
            sb = t.bar = ttk.Scrollbar(container, command=t.yview)
            sb.pack(side='right', fill='y')
            t.configure(yscrollcommand=sb.set)
        t.pack(side='left', fill='both', expand=True)
        container.pack(fill='both', expand=True)
        if not readonly:
            t.bind('<FocusIn>', lambda e: container.configure(style='FieldFocus.TFrame'), add='+')
            t.bind('<FocusOut>', lambda e: container.configure(style='Field.TFrame'), add='+')
        return self.polish_text(t)

    TEXT_SIZES = (11, 12, 14, 16, 18)

    def change_text_size(self, step: int) -> None:
        """Ctrl+ and Ctrl− : bigger or smaller letters right away (saved like in Configurações)."""
        sizes = self.TEXT_SIZES
        current = self.settings.get('font_size', 12)
        index = min(range(len(sizes)), key=lambda i: abs(sizes[i] - current))
        new = sizes[max(0, min(len(sizes) - 1, index + step))]
        if new == current:
            return
        self.settings['font_size'] = new
        try:
            self.store.save(self.settings, self.local_keys)
        except OSError:
            pass  # still applied for now; Configurações will try to save again
        self.style()
        self.adjust_access_size()
        labels = {11: 'pequenas', 12: 'normais', 14: 'grandes', 16: 'muito grandes', 18: 'enormes'}
        self.toast(f'Letras {labels[new]}', 'info')

    def adjust_access_size(self) -> None:
        size = self.settings.get('font_size', 12)
        if size >= 15:
            width = min(self.root.winfo_screenwidth() - 50, max(self.root.winfo_width(), 1180))
            height = min(self.root.winfo_screenheight() - 70, max(self.root.winfo_height(), 780))
            self.root.geometry(f'{width}x{height}')
