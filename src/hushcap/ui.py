"""Front-ends: the caption window (Tk) and plain console output.

Both read the message queue filled by `hushcap.app.CaptureSession` (see that module for the protocol)
and control the session with `session.send(...)`.
"""

from __future__ import annotations

import contextlib
import os
import queue
import re
import subprocess
import sys
import threading
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from hushcap import settings as settings_store
from hushcap.app import CaptureSession, State
from hushcap.settings import Settings, transcript_dir_setting
from hushcap.transcript import Segment, write_segments

ASSETS = Path(__file__).resolve().parent / "assets"
FAMILY = "Segoe UI"  # replaced by the first installed font of FONTS when the window starts
FONTS = ("Segoe UI",) if os.name == "nt" else (
    "Ubuntu Sans", "Ubuntu", "Cantarell", "Noto Sans", "DejaVu Sans", "Liberation Sans", "Helvetica")
MAX_CHARS = 60_000  # scrollback kept in the window; older text is dropped from the display only
THEMES = {
    "dark": {"bg": "#111111", "fg": "#ffffff", "dim": "#9a9a9a", "bar": "#1b1b1b", "bar_fg": "#8f8f8f"},
    "light": {"bg": "#f7f7f7", "fg": "#111111", "dim": "#6b7280", "bar": "#e8e8e8", "bar_fg": "#555555"},
}
GREEN, AMBER, RED = "#22c55e", "#f59e0b", "#ef4444"


# --- console -------------------------------------------------------------------------------------

def run_console(session: CaptureSession, messages: queue.Queue) -> int:
    """Finalized captions are printed as lines; the line being spoken updates in place (gray tail)."""
    width, last_state = 140, None
    try:
        while True:
            kind, value = messages.get()
            if kind == "final":
                print("\r\033[K" + value.text, flush=True)
            elif kind == "caption":
                live, tentative = value
                tail = tentative[-60:]
                line = (live + " ")[-(width - len(tail)):] + "\033[90m" + tail + "\033[0m"
                print("\r\033[K" + line, end="", flush=True)
            elif kind == "state" and value != last_state:
                last_state = value
                text = "paused" if value.paused else f"listening to {value.source}" if value.listening else ""
                if value.recording:
                    text += f" | saving transcript: {value.transcript}"
                if text:
                    print(f"\r\033[K[hushcap] {text}", file=sys.stderr)
            elif kind == "status":
                print(f"[hushcap] {value}", file=sys.stderr)
            elif kind in ("error", "need_models"):
                print(f"\n[hushcap] {value}", file=sys.stderr)
                return 1 if kind == "error" else 2
            elif kind == "done":
                print()
                return 0
    except KeyboardInterrupt:
        print()
        return 0


# --- window --------------------------------------------------------------------------------------

def _enable_dpi_awareness() -> None:
    """Crisp text on scaled Windows displays (otherwise Windows bitmap-stretches the whole window)."""
    if os.name == "nt":
        with contextlib.suppress(Exception):
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)


def _pick_font_family(root) -> str:
    from tkinter import font as tkfont

    installed = set(tkfont.families(root))
    return next((f for f in FONTS if f in installed), "TkDefaultFont")


class Area(NamedTuple):
    x: int
    y: int
    w: int
    h: int
    primary: bool = False

    def contains(self, px: int, py: int) -> bool:
        return self.x <= px < self.x + self.w and self.y <= py < self.y + self.h


_MONITOR = re.compile(r"^\s*\d+:\s+\+(\*?)\S*\s+(\d+)/\d+x(\d+)/\d+\+(-?\d+)\+(-?\d+)", re.M)


def parse_monitors(xrandr_output: str) -> list[Area]:
    """Monitors from `xrandr --listactivemonitors` (" 0: +*DP-1 2560/597x1440/336+0+0  DP-1")."""
    return [Area(int(x), int(y), int(w), int(h), star == "*")
            for star, w, h, x, y in _MONITOR.findall(xrandr_output)]


def _monitors() -> list[Area]:
    """X11 / XWayland: one X screen spans all monitors, and Tk cannot tell them apart."""
    if os.name == "nt" or sys.platform == "darwin":
        return []
    try:
        out = subprocess.run(["xrandr", "--listactivemonitors"], capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return []
    return parse_monitors(out.stdout)


def work_area(root, near: tuple[int, int] | None = None) -> Area:
    """The monitor to place windows on: the one containing `near`, else the primary one, else the
    one under the mouse pointer. Windows: Tk's screen size is already the primary monitor."""
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    monitors = _monitors()
    px, py = root.winfo_pointerxy()
    if not monitors:
        if os.name != "nt" and sw > 2 * sh:  # no xrandr, but clearly several monitors side by side
            w = min(sw, sh * 16 // 9)
            x = min(max(0, px - w // 2), sw - w) if px >= 0 else 0
            return Area(x, 0, w, sh)
        return Area(0, 0, sw, sh, True)
    around = [m for m in monitors if near and m.contains(*near)]
    primary = [m for m in monitors if m.primary]
    under = [m for m in monitors if m.contains(px, py)]
    return (around or primary or under or monitors)[0]


def _set_icon(root) -> None:
    import tkinter as tk

    with contextlib.suppress(tk.TclError, OSError):
        if os.name == "nt":
            root.iconbitmap(default=str(ASSETS / "hushcap.ico"))
        else:
            root.iconphoto(True, tk.PhotoImage(file=str(ASSETS / "hushcap.png")))


class CaptionWindow:
    """Always-on-top caption bar with a right-click menu, status bar, scrollback and settings."""

    def __init__(self, session: CaptureSession, messages: queue.Queue, settings: Settings,
                 consent: threading.Event):
        import tkinter as tk
        from tkinter import font as tkfont

        self.tk = tk
        self.session, self.messages, self.consent = session, messages, consent
        self.settings = settings
        self.segments: list[Segment] = []  # finalized text of this session ("Save transcript...")
        self.state: State | None = None
        self.status = "loading..."
        self.status_color: str | None = None
        self.live = ("", "")
        self.exit_code = 0
        self._finished = False
        self._status_serial = 0
        self._poll_id: str | None = None

        global FAMILY
        _enable_dpi_awareness()
        # className sets WM_CLASS, so Linux docks match hushcap.desktop (StartupWMClass) and its icon
        self.root = root = tk.Tk(className="hushcap")
        root.title("hushcap")
        _set_icon(root)
        FAMILY = _pick_font_family(root)
        self.font = tkfont.Font(family=FAMILY, size=settings.font_size)
        self.small = tkfont.Font(family=FAMILY, size=9)

        self.body = tk.Frame(root)
        self.body.pack(fill="both", expand=True)
        self.text = tk.Text(self.body, font=self.font, wrap="word", bd=0, padx=16, pady=8,
                            highlightthickness=0, cursor="arrow", height=1, width=1)
        self.text.pack(fill="both", expand=True)
        self.text.mark_set("live", "1.0")
        self.text.mark_gravity("live", "left")
        self.text.config(state="disabled")

        self.bar = tk.Frame(root)
        self.bar.pack(fill="x", side="bottom")
        self.dot = tk.Label(self.bar, text="●", font=self.small)
        self.dot.pack(side="left", padx=(12, 4))
        self.status_label = tk.Label(self.bar, font=self.small, anchor="w")
        self.status_label.pack(side="left", fill="x", expand=True)
        self.rec_label = tk.Label(self.bar, font=self.small, fg=RED)
        self.rec_label.pack(side="right", padx=12)

        self.prompt = tk.Frame(self.body)
        self.prompt_label = tk.Label(self.prompt, font=(FAMILY, 11), justify="left", anchor="w")
        self.prompt_label.pack(side="left", fill="both", expand=True, padx=16)
        # wrap to the real width: the prompt can arrive before the window is mapped (XWayland), when
        # winfo_width() is still 1, and the user may resize the window afterwards
        self.prompt.bind("<Configure>", lambda e: self.prompt_label.configure(
            wraplength=max(200, e.width - self.buttons.winfo_reqwidth() - 80)))
        buttons = tk.Frame(self.prompt)
        buttons.pack(side="right", padx=16)
        for label, command, primary in (("Download", self._accept_download, True), ("Quit", self.close, False)):
            tk.Button(buttons, text=label, command=command, font=(FAMILY, 11), relief="flat", padx=14, pady=4,
                      bg="#2563eb" if primary else "#444444", fg="#ffffff", activebackground="#1d4ed8",
                      activeforeground="#ffffff", cursor="hand2").pack(side="left", padx=4)
        self.buttons = buttons

        self._build_menu()
        self._bind_keys()
        root.protocol("WM_DELETE_WINDOW", self.close)
        self._apply_look()
        self._place(use_saved=True)
        self._render_live()

    # --- lifecycle -----------------------------------------------------------------------------

    def run(self) -> int:
        self._poll()
        self.root.mainloop()
        return self.exit_code

    def close(self, _event=None) -> None:
        with contextlib.suppress(Exception):
            if self.root.state() == "normal":
                settings_store.update(geometry=self.root.geometry())
        if self._poll_id:
            self.root.after_cancel(self._poll_id)
        self.session.stop()
        self.consent.set()  # unblock the session if it is waiting for the download answer
        self.root.destroy()

    # --- menu and keys -------------------------------------------------------------------------

    def _build_menu(self) -> None:
        tk = self.tk
        self.var_source = tk.StringVar(value=self.settings.source)
        self.var_record = tk.BooleanVar(value=self.settings.save_transcripts)
        self.var_top = tk.BooleanVar(value=self.settings.always_on_top)
        menu = self.menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="Pause", accelerator="Space", command=self.toggle_pause)
        sources = tk.Menu(menu, tearoff=0)
        sources.add_radiobutton(label="System audio (what you hear)", value="system", variable=self.var_source,
                                command=lambda: self._switch_source("system"))
        sources.add_radiobutton(label="Microphone", value="microphone", variable=self.var_source,
                                command=lambda: self._switch_source("microphone"))
        menu.add_cascade(label="Source", menu=sources)
        menu.add_separator()
        menu.add_command(label="Save transcript...", accelerator="Ctrl+S", command=self.save_transcript)
        menu.add_checkbutton(label="Save transcripts automatically", variable=self.var_record,
                             command=self._toggle_recording)
        menu.add_command(label="Clear display", accelerator="Ctrl+L", command=self.clear)
        menu.add_separator()
        menu.add_checkbutton(label="Always on top", variable=self.var_top, command=self._toggle_top)
        menu.add_command(label="Settings...", accelerator="Ctrl+,", command=self.open_settings)
        menu.add_separator()
        menu.add_command(label="Quit", accelerator="Esc", command=self.close)
        # closing the menu without a pointer grab (see _popup): when another application takes the
        # focus, or on a click into the caption window
        for m in (menu, sources):
            m.bind("<FocusOut>", lambda e: self.root.after(100, self._unpost_if_unfocused), add="+")
        # bound once on the toplevel: every widget inside has it in its bindtags. Binding the children
        # too ran the handler twice per click, and on Windows (tk_popup blocks until the menu closes)
        # the menu opened a second time right after the first one was closed.
        self.root.bind("<Button-3>", self._popup)
        self.root.bind("<Button-1>", self._unpost, add="+")

    def _bind_keys(self) -> None:
        r = self.root
        r.bind("<Escape>", self.close)
        r.bind("<space>", lambda e: self.toggle_pause())
        for seq in ("<Control-plus>", "<Control-equal>", "<Control-KP_Add>"):
            r.bind(seq, lambda e: self.change_font(+2))
        for seq in ("<Control-minus>", "<Control-KP_Subtract>"):
            r.bind(seq, lambda e: self.change_font(-2))
        r.bind("<Control-s>", lambda e: self.save_transcript())
        r.bind("<Control-l>", lambda e: self.clear())
        r.bind("<Control-comma>", lambda e: self.open_settings())
        r.bind("<End>", lambda e: self.text.see("end"))

    def _popup(self, event) -> None:
        paused = bool(self.state and self.state.paused)
        self.menu.entryconfigure(0, label="Resume" if paused else "Pause")
        try:
            self.menu.tk_popup(event.x_root, event.y_root)
        finally:
            # On X11, tk_popup grabs pointer and keyboard so that a click outside closes the menu. Under
            # Wayland that grab only sees X windows, and while it lasts no focus change reaches us, so
            # a click into a native Wayland app would leave the menu open. Without the grab, the
            # FocusOut and <Button-1> bindings of _build_menu close it instead. (Windows: a native
            # menu, tk_popup returns once it is closed.)
            self.menu.grab_release()

    def _unpost(self, _event=None) -> None:
        if self.menu.winfo_ismapped():
            self.root.tk.call("::tk::MenuUnpost", "")  # also resets Tk's menu state (and any grab)

    def _unpost_if_unfocused(self) -> None:
        """Close the popup menu once the focus has left hushcap (moving into the Source submenu
        keeps it inside)."""
        try:
            focused = self.root.focus_get()
        except KeyError:  # focus on a Tk-internal widget of ours
            return
        if focused is None:
            self._unpost()

    # --- actions -------------------------------------------------------------------------------

    def toggle_pause(self) -> None:
        self.session.send("toggle_pause")

    def _switch_source(self, kind: str) -> None:
        if kind != self.settings.source:
            self._save_settings(replace(self.settings, source=kind, device=""))

    def _toggle_recording(self) -> None:
        self._save_settings(replace(self.settings, save_transcripts=self.var_record.get()))

    def _toggle_top(self) -> None:
        self._save_settings(replace(self.settings, always_on_top=self.var_top.get()))

    def change_font(self, delta: int) -> None:
        self._save_settings(replace(self.settings, font_size=self.settings.font_size + delta))

    def clear(self) -> None:
        """Clear the display only; transcripts (saved or in memory) are not affected."""
        with self._editing():
            self.text.delete("1.0", "end")
            self.text.mark_set("live", "1.0")
        self._render_live()

    def save_transcript(self) -> None:
        from tkinter import filedialog, messagebox

        if not self.segments:
            self._set_status("nothing to save yet", transient=True)
            return
        folder = self.settings.transcript_path()
        with self._not_topmost():
            path = filedialog.asksaveasfilename(
                parent=self.root, title="Save transcript", defaultextension=".txt",
                initialdir=str(folder) if folder.is_dir() else str(Path.home()),
                initialfile=f"hushcap-{datetime.now():%Y-%m-%d_%H-%M}.txt",
                filetypes=[("Text with timestamps", "*.txt"), ("SubRip subtitles", "*.srt")])
            if not path:
                return
            try:
                write_segments(Path(path), self.segments)
            except OSError as e:
                messagebox.showerror("hushcap", f"Could not save the transcript:\n{e}", parent=self.root)
                return
        self._set_status(f"transcript saved: {path}", transient=True)

    def open_settings(self) -> None:
        SettingsDialog(self)

    # --- settings ------------------------------------------------------------------------------

    def _save_settings(self, new: Settings) -> None:
        """Apply settings to the running app and store them."""
        new, old = new.validated(), self.settings
        self.settings = new
        with contextlib.suppress(OSError):
            settings_store.save(new)
        self.var_source.set(new.source)
        self.var_record.set(new.save_transcripts)
        self.var_top.set(new.always_on_top)
        if (new.source, new.device) != (old.source, old.device):
            self.session.send("source", new.source, new.device)
        if (new.save_transcripts, new.transcript_path(), new.write_srt) != \
                (old.save_transcripts, old.transcript_path(), old.write_srt):
            self.session.send("transcripts", new.save_transcripts, new.transcript_path(), new.write_srt)
        self.font.configure(size=new.font_size)
        self._apply_look()
        if new.position != old.position:
            self._place(use_saved=False)
        elif (new.lines, new.font_size) != (old.lines, old.font_size):
            self._resize_height()
        if new.threads != old.threads:
            self._set_status("the CPU threads setting applies the next time hushcap starts", transient=True)
        self._render_live()

    def _apply_look(self) -> None:
        c = THEMES[self.settings.theme]
        r = self.root
        r.attributes("-topmost", self.settings.always_on_top)
        with contextlib.suppress(self.tk.TclError):  # transparency is not supported everywhere
            r.attributes("-alpha", self.settings.opacity)
        for w in (r, self.body, self.prompt, self.buttons):
            w.configure(bg=c["bg"])
        self.text.configure(bg=c["bg"], fg=c["fg"], selectbackground="#2563eb", selectforeground="#ffffff",
                            inactiveselectbackground="#2563eb")
        self.prompt_label.configure(bg=c["bg"], fg=c["fg"])
        self.text.tag_configure("tentative", foreground=c["dim"])
        self.text.tag_configure("placeholder", foreground=c["dim"], font=(FAMILY, self.settings.font_size, "italic"))
        for w in (self.bar, self.status_label, self.dot, self.rec_label):
            w.configure(bg=c["bar"])
        self.status_label.configure(fg=c["bar_fg"])
        self._update_bar()

    def _content_height(self) -> int:
        bar = self.small.metrics("linespace") + 6
        return self.font.metrics("linespace") * self.settings.lines + 2 * 8 + 4 + bar

    def _resize_height(self) -> None:
        self.root.update_idletasks()
        w, x, y = self.root.winfo_width(), self.root.winfo_x(), self.root.winfo_y()
        self.root.geometry(f"{w}x{self._content_height()}+{x}+{y}")

    def _place(self, use_saved: bool) -> None:
        r = self.root
        saved = self.settings.geometry
        if use_saved and saved and self._on_screen(saved):
            r.geometry(saved)
            return
        area = work_area(r)
        w, h = int(area.w * 0.7), self._content_height()
        y = area.y + (40 if self.settings.position == "top" else max(0, area.h - h - 90))
        r.geometry(f"{w}x{h}+{area.x + (area.w - w) // 2}+{y}")

    def _on_screen(self, geometry: str) -> bool:
        m = re.fullmatch(r"(\d+)x(\d+)([+-]-?\d+)([+-]-?\d+)", geometry)
        if not m:
            return False
        w, x, y = int(m.group(1)), int(m.group(3)), int(m.group(4))
        vw, vh = self.root.winfo_vrootwidth(), self.root.winfo_vrootheight()
        return -w // 2 < x < vw - 50 and 0 <= y < vh - 30

    # --- rendering -----------------------------------------------------------------------------

    @contextlib.contextmanager
    def _editing(self):
        self.text.config(state="normal")
        try:
            yield
        finally:
            self.text.config(state="disabled")

    @contextlib.contextmanager
    def _not_topmost(self):
        self.root.attributes("-topmost", False)
        try:
            yield
        finally:
            self.root.attributes("-topmost", self.settings.always_on_top)

    def _at_bottom(self) -> bool:
        # hidden (download prompt) or not mapped yet: yview() is meaningless, nothing is scrolled up
        return not self.text.winfo_ismapped() or self.text.yview()[1] >= 0.999

    def _has_history(self) -> bool:
        return self.text.compare("live", ">", "1.0")

    def _add_final(self, text: str) -> None:
        follow = self._at_bottom()
        with self._editing():
            self.text.delete("live", "end")
            piece = (" " if self._has_history() else "") + text
            self.text.insert("live", piece)
            self.text.mark_set("live", f"live + {len(piece)} chars")
            self._trim()
        self._render_live(follow)

    def _trim(self) -> None:
        counted = self.text.count("1.0", "live", "chars")
        size = int(counted[0]) if counted else 0
        if size > MAX_CHARS:
            cut = self.text.search(" ", f"1.0 + {size - MAX_CHARS} chars", "live") or f"1.0 + {size - MAX_CHARS} chars"
            self.text.delete("1.0", f"{cut} + 1 chars")

    def _render_live(self, follow: bool | None = None) -> None:
        follow = self._at_bottom() if follow is None else follow
        live, tentative = self.live
        if not self.settings.show_tentative:
            tentative = ""
        with self._editing():
            self.text.delete("live", "end")
            if live or tentative:
                sep = " " if self._has_history() else ""
                if live:
                    self.text.insert("end", sep + live)
                    sep = " "
                if tentative:
                    self.text.insert("end", sep + tentative, "tentative")
            elif not self._has_history() and self.status:
                self.text.insert("end", self.status, "placeholder")
        if follow:
            self.text.see("end")

    def _set_status(self, text: str, color: str | None = None, transient: bool = False) -> None:
        """Status line text. Errors (color) stay until audio flows again; transient notes expire."""
        self.status, self.status_color = text, color
        if transient:
            self._status_serial += 1
            serial = self._status_serial
            self.root.after(6000, lambda: self._status_serial == serial and self._set_status(""))
        self._update_bar()
        if not self._has_history() and self.live == ("", ""):
            self._render_live()

    def _update_bar(self) -> None:
        c = THEMES[self.settings.theme]
        st = self.state
        if st and st.paused:
            dot, color, text = "❚❚", AMBER, "Paused - press Space to resume"
        elif st and st.listening:
            dot, color, text = "●", GREEN, f"Listening: {st.source}"
        else:
            dot, color, text = "●", c["bar_fg"], ""
        if self.status:
            text = self.status
        if not self._at_bottom():
            text += "   |   scrolled up - press End to follow"
        self.dot.configure(text=dot, fg=self.status_color or color)
        self.status_label.configure(text=text)
        rec = st and st.recording
        self.rec_label.configure(text=f"● REC  {Path(st.transcript).name}" if rec else "")

    # --- message loop --------------------------------------------------------------------------

    def _accept_download(self, _event=None) -> None:
        self.root.unbind("<Return>")
        self.prompt.pack_forget()
        self.text.pack(fill="both", expand=True)
        self._set_status("starting download...")
        self.consent.set()

    def _poll(self) -> None:
        caption = None
        while True:
            try:
                kind, value = self.messages.get_nowait()
            except queue.Empty:
                break
            if kind == "caption":
                caption = value
            elif kind == "final":
                self.segments.append(value)
                self.live = ("", self.live[1])
                self._add_final(value.text)
            elif kind == "state":
                self.state = value
                if value.listening or not self.status_color:  # running now: drop "loading..." etc.
                    self.status, self.status_color = "", None
                self._update_bar()
            elif kind == "status":
                self._set_status(value)
            elif kind == "need_models":
                self.text.pack_forget()
                self.prompt_label.configure(text=value)
                self.prompt.pack(fill="both", expand=True)
                self.root.bind("<Return>", self._accept_download)
            elif kind == "error":
                self.exit_code = 1
                self._set_status(f"error: {value}", RED)
            elif kind == "done":
                self._finished = True
                if self.exit_code == 0:
                    self._set_status("finished")
        if caption is not None:
            self.live = tuple(caption)
            self._render_live()
        self._update_bar()
        self._poll_id = self.root.after(40, self._poll)


class SettingsDialog:
    """Modal settings window. Changes are applied live and saved when the user clicks Save."""

    def __init__(self, window: CaptionWindow):
        import tkinter as tk
        from tkinter import ttk

        self.window, self.tk = window, tk
        s = window.settings
        top = self.top = tk.Toplevel(window.root)
        top.title("hushcap settings")
        top.transient(window.root)
        top.resizable(False, False)
        top.attributes("-topmost", True)
        style = ttk.Style(top)
        if style.theme_use() == "default" and "clam" in style.theme_names():  # Linux Tk's default looks dated
            style.theme_use("clam")
        pad = {"padx": 10, "pady": 4}

        self.v = {
            "source": tk.StringVar(value=s.source),
            "device": tk.StringVar(value=s.device or "Default"),
            "font_size": tk.IntVar(value=s.font_size),
            "lines": tk.IntVar(value=s.lines),
            "opacity": tk.IntVar(value=round(s.opacity * 100)),
            "position": tk.StringVar(value=s.position.capitalize()),
            "theme": tk.StringVar(value=s.theme.capitalize()),
            "show_tentative": tk.BooleanVar(value=s.show_tentative),
            "always_on_top": tk.BooleanVar(value=s.always_on_top),
            "save_transcripts": tk.BooleanVar(value=s.save_transcripts),
            "transcript_dir": tk.StringVar(value=str(s.transcript_path())),
            "write_srt": tk.BooleanVar(value=s.write_srt),
            "threads": tk.IntVar(value=s.threads),
        }
        v = self.v
        frame = ttk.Frame(top, padding=12)
        frame.pack(fill="both", expand=True)

        audio = ttk.LabelFrame(frame, text="Audio", padding=8)
        audio.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Radiobutton(audio, text="System audio (what you hear)", value="system", variable=v["source"],
                        command=self._refresh_devices).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Radiobutton(audio, text="Microphone", value="microphone", variable=v["source"],
                        command=self._refresh_devices).grid(row=1, column=0, columnspan=2, sticky="w")
        ttk.Label(audio, text="Device").grid(row=2, column=0, sticky="w", **pad)
        self.device_box = ttk.Combobox(audio, textvariable=v["device"], state="readonly", width=44)
        self.device_box.grid(row=2, column=1, sticky="ew", **pad)
        self._refresh_devices(keep=True)

        look = ttk.LabelFrame(frame, text="Display", padding=8)
        look.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        rows = [
            ("Font size", ttk.Spinbox(look, from_=8, to=72, increment=1, textvariable=v["font_size"], width=6)),
            ("Lines", ttk.Spinbox(look, from_=1, to=12, increment=1, textvariable=v["lines"], width=6)),
            ("Opacity (%)", ttk.Spinbox(look, from_=30, to=100, increment=5, textvariable=v["opacity"], width=6)),
            ("New window at", ttk.Combobox(look, textvariable=v["position"], values=["Top", "Bottom"],
                                           state="readonly", width=10)),
            ("Theme", ttk.Combobox(look, textvariable=v["theme"], values=["Dark", "Light"], state="readonly",
                                   width=10)),
        ]
        for i, (label, widget) in enumerate(rows):
            ttk.Label(look, text=label).grid(row=i, column=0, sticky="w", **pad)
            widget.grid(row=i, column=1, sticky="w", **pad)
        ttk.Checkbutton(look, text="Show the newest words while they are still being revised (gray)",
                        variable=v["show_tentative"]).grid(row=5, column=0, columnspan=2, sticky="w", **pad)
        ttk.Checkbutton(look, text="Always on top", variable=v["always_on_top"]).grid(
            row=6, column=0, columnspan=2, sticky="w", **pad)

        rec = ttk.LabelFrame(frame, text="Transcripts", padding=8)
        rec.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        ttk.Checkbutton(rec, text="Save transcripts automatically (one file per session)",
                        variable=v["save_transcripts"]).grid(row=0, column=0, columnspan=3, sticky="w", **pad)
        ttk.Label(rec, text="Folder").grid(row=1, column=0, sticky="w", **pad)
        ttk.Entry(rec, textvariable=v["transcript_dir"], width=40).grid(row=1, column=1, sticky="ew", **pad)
        ttk.Button(rec, text="Browse...", command=self._browse).grid(row=1, column=2, **pad)
        ttk.Checkbutton(rec, text="Also write .srt subtitles", variable=v["write_srt"]).grid(
            row=2, column=0, columnspan=3, sticky="w", **pad)
        ttk.Label(rec, wraplength=460, justify="left", foreground="#666666",
                  text="Only finalized captions are written, never audio. Recording a conversation may "
                       "require the consent of the people in it.").grid(row=3, column=0, columnspan=3,
                                                                       sticky="w", **pad)

        perf = ttk.LabelFrame(frame, text="Performance", padding=8)
        perf.grid(row=3, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(perf, text="CPU threads (applies after restart)").grid(row=0, column=0, sticky="w", **pad)
        ttk.Spinbox(perf, from_=1, to=16, increment=1, textvariable=v["threads"], width=6).grid(
            row=0, column=1, sticky="w", **pad)

        buttons = ttk.Frame(frame)
        buttons.grid(row=4, column=0, sticky="e")
        ttk.Button(buttons, text="Cancel", command=top.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(buttons, text="Save", command=self._save).pack(side="right")
        top.bind("<Escape>", lambda e: top.destroy())
        top.bind("<Return>", lambda e: self._save())
        self._place()
        top.grab_set()
        top.focus_force()

    def _place(self) -> None:
        """Below the caption bar if it fits, else centered on its monitor; never off screen
        (some window managers center a tall dialog on a top-of-screen parent, cutting it off)."""
        top, root = self.top, self.window.root
        top.update_idletasks()
        w, h = top.winfo_reqwidth(), top.winfo_reqheight()
        x = root.winfo_rootx() + (root.winfo_width() - w) // 2
        area = work_area(root, near=(root.winfo_rootx() + root.winfo_width() // 2, root.winfo_rooty() + 5))
        y = root.winfo_rooty() + root.winfo_height() + 12
        if y + h > area.y + area.h:
            y = area.y + (area.h - h) // 2
        x = min(max(area.x, x), area.x + area.w - w)
        y = max(area.y, min(y, area.y + area.h - h))
        top.geometry(f"+{x}+{y}")

    def _refresh_devices(self, keep: bool = False) -> None:
        from hushcap.audio import list_devices

        try:
            names = list_devices(self.v["source"].get())
        except Exception:  # no audio backend available: only the default device can be used
            names = []
        self.device_box.configure(values=["Default", *names])
        if not keep or self.v["device"].get() not in ("Default", *names):
            self.v["device"].set("Default")

    def _browse(self) -> None:
        from tkinter import filedialog

        folder = filedialog.askdirectory(parent=self.top, initialdir=self.v["transcript_dir"].get(),
                                         title="Folder for transcripts")
        if folder:
            self.v["transcript_dir"].set(folder)

    def _save(self) -> None:
        v = self.v

        def number(name: str, fallback):
            try:
                return v[name].get()
            except self.tk.TclError:  # empty or non-numeric spinbox
                return fallback

        s = self.window.settings
        device = v["device"].get()
        new = replace(
            s,
            source=v["source"].get(),
            device="" if device == "Default" else device,
            font_size=number("font_size", s.font_size),
            lines=number("lines", s.lines),
            opacity=number("opacity", round(s.opacity * 100)) / 100,
            position=v["position"].get().lower(),
            theme=v["theme"].get().lower(),
            show_tentative=v["show_tentative"].get(),
            always_on_top=v["always_on_top"].get(),
            save_transcripts=v["save_transcripts"].get(),
            transcript_dir=transcript_dir_setting(v["transcript_dir"].get()),
            write_srt=v["write_srt"].get(),
            threads=number("threads", s.threads),
        )
        self.top.destroy()
        self.window._save_settings(new)
