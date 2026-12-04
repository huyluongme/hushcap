"""Front-ends. Both consume messages from a queue filled by the capture thread:
("status", str) | ("caption", Caption) | ("error", str) | ("done", None)."""

from __future__ import annotations

import contextlib
import os
import queue
import sys
import threading


def run_console(messages: queue.Queue, stop: threading.Event) -> int:
    """One live line: settled text, then tentative words in gray (ANSI)."""
    width = 140
    try:
        while True:
            kind, value = messages.get()
            if kind == "caption":
                settled, tentative = value
                line = (settled + " ")[-(width - min(len(tentative), 60)):] + "\033[90m" + tentative[-60:] + "\033[0m"
                print("\r\033[K" + line, end="", flush=True)
            elif kind == "status":
                print(f"[hushcap] {value}", file=sys.stderr)
            elif kind == "error":
                print(f"\n[hushcap] error: {value}", file=sys.stderr)
                return 1
            elif kind == "done":
                print()
                return 0
    except KeyboardInterrupt:
        stop.set()
        print()
        return 0


def run_window(messages: queue.Queue, stop: threading.Event, font_size: int = 18,
               opacity: float = 0.88) -> int:
    """Always-on-top caption bar. Esc closes it."""
    import tkinter as tk

    root = tk.Tk()
    root.title("hushcap")
    root.attributes("-topmost", True)
    with contextlib.suppress(tk.TclError):  # some window managers do not support transparency
        root.attributes("-alpha", opacity)
    screen_w = root.winfo_screenwidth()
    height = int(font_size * 2.4 * 3)
    root.geometry(f"{int(screen_w * 0.7)}x{height}+{int(screen_w * 0.15)}+40")
    root.configure(bg="#111111")
    family = "Segoe UI" if os.name == "nt" else "Ubuntu"
    text = tk.Text(root, bg="#111111", fg="#ffffff", font=(family, font_size), wrap="word", bd=0,
                   padx=16, pady=10, highlightthickness=0, cursor="arrow")
    text.pack(fill="both", expand=True)
    text.tag_configure("tentative", foreground="#9a9a9a")
    text.tag_configure("status", foreground="#9a9a9a", font=(family, font_size, "italic"))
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
        root.destroy()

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
            elif kind == "error":
                draw("", f"error: {value}", "status")
                exit_code[0] = 1
        if latest:
            draw(*latest)
        root.after(40, poll)

    root.bind("<Escape>", close)
    root.protocol("WM_DELETE_WINDOW", close)
    draw("", "loading...", "status")
    poll()
    root.mainloop()
    return exit_code[0]
