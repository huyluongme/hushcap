"""Front-ends. Both consume messages from a queue filled by the capture thread:

("status", str) | ("caption", Caption) | ("need_models", str) | ("error", str) | ("done", None)

"need_models" asks the user for permission to download; the window answers by setting `consent`.
"""

from __future__ import annotations

import contextlib
import os
import queue
import sys
import threading
from pathlib import Path

ASSETS = Path(__file__).resolve().parent / "assets"


def run_console(messages: queue.Queue, stop: threading.Event) -> int:
    """One live line: settled text, then tentative words in gray (ANSI)."""
    width = 140
    try:
        while True:
            kind, value = messages.get()
            if kind == "caption":
                settled, tentative = value
                tail = tentative[-60:]
                line = (settled + " ")[-(width - len(tail)):] + "\033[90m" + tail + "\033[0m"
                print("\r\033[K" + line, end="", flush=True)
            elif kind == "status":
                print(f"[hushcap] {value}", file=sys.stderr)
            elif kind in ("error", "need_models"):
                print(f"\n[hushcap] {value}", file=sys.stderr)
                return 1 if kind == "error" else 2
            elif kind == "done":
                print()
                return 0
    except KeyboardInterrupt:
        stop.set()
        print()
        return 0


def run_window(messages: queue.Queue, stop: threading.Event, consent: threading.Event,
               font_size: int = 18, opacity: float = 0.88) -> int:
    """Always-on-top caption bar. Esc closes it."""
    import tkinter as tk

    bg, fg, dim = "#111111", "#ffffff", "#9a9a9a"
    root = tk.Tk()
    root.title("hushcap")
    _set_icon(root)
    root.attributes("-topmost", True)
    with contextlib.suppress(tk.TclError):  # some window managers do not support transparency
        root.attributes("-alpha", opacity)
    screen_w = root.winfo_screenwidth()
    height = int(font_size * 2.4 * 3)
    root.geometry(f"{int(screen_w * 0.7)}x{height}+{int(screen_w * 0.15)}+40")
    root.configure(bg=bg)
    family = "Segoe UI" if os.name == "nt" else "Ubuntu"

    text = tk.Text(root, bg=bg, fg=fg, font=(family, font_size), wrap="word", bd=0,
                   padx=16, pady=10, highlightthickness=0, cursor="arrow")
    text.tag_configure("tentative", foreground=dim)
    text.tag_configure("status", foreground=dim, font=(family, font_size, "italic"))

    # first-run prompt: shown instead of the caption area until the user answers
    prompt = tk.Frame(root, bg=bg)
    prompt_label = tk.Label(prompt, bg=bg, fg=fg, font=(family, max(11, font_size - 6)),
                            justify="left", anchor="w", wraplength=int(screen_w * 0.7) - 260)
    prompt_label.pack(side="left", fill="both", expand=True, padx=16)
    buttons = tk.Frame(prompt, bg=bg)
    buttons.pack(side="right", padx=16)
    exit_code = [0]

    def draw(settled: str, tentative: str, tag: str = "tentative") -> None:
        text.config(state="normal")
        text.delete("1.0", "end")
        text.insert("end", settled[-2000:] + (" " if settled else ""))
        text.insert("end", tentative, tag)
        text.see("end")
        text.config(state="disabled")

    def close(_event=None) -> None:
        stop.set()
        consent.set()  # unblock the capture thread if it is waiting for an answer
        root.destroy()

    def accept(_event=None) -> None:
        root.unbind("<Return>")
        prompt.pack_forget()
        text.pack(fill="both", expand=True)
        draw("", "starting download...", "status")
        consent.set()

    def button(label: str, command, primary: bool = False) -> None:
        tk.Button(buttons, text=label, command=command, font=(family, 11), relief="flat", padx=14, pady=4,
                  bg="#2563eb" if primary else "#333333", fg="#ffffff", activebackground="#1d4ed8",
                  activeforeground="#ffffff", cursor="hand2").pack(side="left", padx=4)

    button("Download", accept, primary=True)
    button("Quit", close)

    def poll() -> None:
        latest = None
        while True:
            try:
                kind, value = messages.get_nowait()
            except queue.Empty:
                break
            if kind == "caption":
                latest = value
            elif kind == "status":
                draw("", value, "status")
            elif kind == "need_models":
                text.pack_forget()
                prompt_label.config(text=value)
                prompt.pack(fill="both", expand=True)
                root.bind("<Return>", accept)
            elif kind == "error":
                draw("", f"error: {value}", "status")
                exit_code[0] = 1
        if latest:
            draw(*latest)
        root.after(40, poll)

    root.bind("<Escape>", close)
    root.protocol("WM_DELETE_WINDOW", close)
    text.pack(fill="both", expand=True)
    draw("", "loading...", "status")
    poll()
    root.mainloop()
    return exit_code[0]


def _set_icon(root) -> None:
    import tkinter as tk

    with contextlib.suppress(tk.TclError, OSError):
        if os.name == "nt":
            root.iconbitmap(default=str(ASSETS / "hushcap.ico"))
        else:
            root.iconphoto(True, tk.PhotoImage(file=str(ASSETS / "hushcap.png")))
