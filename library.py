from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from engine import media_exists
from playback import BUILT_IN, EXTERNAL, Player, open_external


class Library:
    PAGE_SIZE = 9

    def __init__(self, app, page, watch, background):
        self.app, self.page, self.watch = app, page, watch
        self.player = None
        self.poll_job = None
        self.fullscreen = False
        self.seeking = False
        self.entries = None
        self.index = 0
        root = app.root
        self.query = tk.StringVar(root)
        self.creator = tk.StringVar(root, "All creators")
        self.result = tk.StringVar(root)
        ttk.Label(page, text="Library", style="Title.TLabel").pack(anchor="w", pady=(0, 10))
        filters = ttk.Frame(page)
        filters.pack(fill="x", pady=(0, 8))
        ttk.Label(filters, text="Search titles").pack(side="left", padx=(0, 6))
        ttk.Entry(filters, textvariable=self.query, width=16).pack(side="left", fill="x", expand=True)
        ttk.Button(filters, text="Clear", command=lambda: self.query.set("")).pack(side="left", padx=6)
        self.creator_choices = ttk.Combobox(filters, textvariable=self.creator, width=21, state="readonly")
        self.creator_choices.pack(side="left")
        footer = ttk.Frame(page)
        footer.pack(side="bottom", fill="x", pady=(8, 0))
        ttk.Label(footer, textvariable=self.result, style="Muted.TLabel").pack(side="left")
        self.next_button = ttk.Button(footer, text="Next ›", command=lambda: self.turn_page(1))
        self.next_button.pack(side="right")
        self.previous_button = ttk.Button(footer, text="‹ Previous", command=lambda: self.turn_page(-1))
        self.previous_button.pack(side="right", padx=6)
        panel = ttk.Frame(page)
        panel.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(panel, background=background, highlightthickness=0)
        scroll = ttk.Scrollbar(panel, orient="vertical", command=self.canvas.yview)
        scroll.pack(side="right", fill="y")
        self.canvas.configure(yscrollcommand=scroll.set, yscrollincrement=30)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.cards = ttk.Frame(self.canvas)
        grid = self.canvas.create_window(0, 0, anchor="nw", window=self.cards)
        self.canvas.bind("<Configure>", lambda event: self.canvas.itemconfigure(grid, width=event.width))
        self.cards.bind("<Configure>", lambda event: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        for column in range(3):
            self.cards.columnconfigure(column, weight=1, uniform="library")
        for variable in (self.query, self.creator):
            variable.trace_add("write", self.reset_filter)
        root.bind_all("<MouseWheel>", self.scroll, add="+")

        app.buttons(watch, [("‹ Back to Library", lambda: app.show_page(page))])
        self.title = tk.StringVar(root)
        ttk.Label(watch, textvariable=self.title, style="Title.TLabel", wraplength=700).pack(anchor="w")
        self.video = tk.Frame(watch, background="black")
        self.video.pack(fill="both", expand=True, pady=8)
        self.message = tk.StringVar(root)
        ttk.Label(watch, textvariable=self.message, style="Muted.TLabel", wraplength=700).pack(anchor="w")
        controls = ttk.Frame(watch)
        controls.pack(fill="x", pady=(5, 0))
        self.play_label = tk.StringVar(root, "Pause")
        ttk.Button(controls, textvariable=self.play_label, command=self.toggle_play).pack(side="left")
        self.position = tk.DoubleVar(root)
        seek = ttk.Scale(controls, from_=0, to=1, variable=self.position)
        seek.pack(side="left", fill="x", expand=True, padx=8)
        seek.bind("<ButtonPress-1>", lambda event: setattr(self, "seeking", True))
        seek.bind("<ButtonRelease-1>", self.seek)
        seek.bind("<KeyRelease>", self.seek)
        self.clock = tk.StringVar(root, "0:00 / 0:00")
        ttk.Label(controls, textvariable=self.clock).pack(side="left")
        ttk.Label(controls, text="Volume").pack(side="left", padx=(8, 2))
        self.volume = tk.DoubleVar(root, 80)
        ttk.Scale(controls, from_=0, to=100, length=70, variable=self.volume,
                  command=self.set_volume).pack(side="left")
        ttk.Button(controls, text="Fullscreen", command=self.toggle_fullscreen).pack(side="left", padx=(8, 0))
        root.bind("<Escape>", self.exit_fullscreen, add="+")

    def scroll(self, event):
        if self.app.page == self.page:
            self.canvas.yview_scroll(-int(event.delta / 120), "units")

    def refresh(self):
        rows = self.app.archive.library()
        if rows == self.entries:
            return
        self.entries = rows
        creators = {row["creator"]: row["creator_name"] for row in rows}
        names = {}
        for ident, name in sorted(creators.items(), key=lambda item: item[1].casefold()):
            label = name if name not in names and name != "All creators" else f"{name} [{ident}]"
            names[label] = ident
        self.creators = names
        self.creator_choices.configure(values=("All creators", *names))
        if self.creator.get() != "All creators" and self.creator.get() not in names:
            self.creator.set("All creators")
        else:
            self.render()

    def reset_filter(self, *_):
        self.index = 0
        if self.entries is not None:
            self.render()

    def turn_page(self, delta):
        self.index += delta
        self.render()

    def render(self):
        terms = self.query.get().casefold().split()
        creator = self.creators.get(self.creator.get())
        rows = [row for row in self.entries if (creator is None or row["creator"] == creator)
                and all(term in row["title"].casefold() for term in terms)]
        pages = max(1, (len(rows) + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        self.index = min(max(self.index, 0), pages - 1)
        start = self.index * self.PAGE_SIZE
        self.result.set(f"{len(rows):,} videos · Page {self.index + 1} of {pages}" if rows else "No matching archived videos")
        self.previous_button.configure(state="normal" if self.index else "disabled")
        self.next_button.configure(state="normal" if self.index + 1 < pages else "disabled")
        for card in self.cards.winfo_children():
            card.destroy()
        for offset, row in enumerate(rows[start:start + self.PAGE_SIZE]):
            card = ttk.Frame(self.cards, padding=8, style="Surface.TFrame")
            card.grid(row=offset // 3, column=offset % 3, sticky="nsew", padx=4, pady=4)
            artwork = ttk.Label(card, text="▶", anchor="center", background="#222733",
                                padding=(0, 24), cursor="hand2")
            artwork.pack(fill="x")
            artwork.bind("<Button-1>", lambda event, item=row: self.open(item))
            title = row["title"]
            caption = title if len(title) <= 85 else title[:84] + "…"
            ttk.Label(card, text=caption, background="#1b1f28",
                      wraplength=round(148 * self.app.scale)).pack(fill="x", pady=(5, 0))
            stamp = row["uploaded"] or ""
            if len(stamp) == 8 and stamp.isdecimal():
                stamp = f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:]}"
            ttk.Label(card, text=f"{row['creator_name']} · {stamp or 'Date unknown'}",
                      background="#1b1f28", foreground="#b8c0d1",
                      wraplength=round(148 * self.app.scale)).pack(anchor="w")
            actions = ttk.Frame(card, style="Surface.TFrame")
            actions.pack(fill="x")
            ttk.Button(actions, text="Play", width=5, command=lambda item=row: self.open(item)).pack(side="left")
            more = ttk.Button(actions, text="⋯", width=2)
            menu = tk.Menu(card, tearoff=False, background="#222733", foreground="white")
            menu.add_command(label=EXTERNAL, command=lambda item=row: self.open(item, True))
            more.configure(command=lambda menu=menu, more=more: menu.tk_popup(
                more.winfo_rootx(), more.winfo_rooty() + more.winfo_height()))
            more.pack(side="right")
            path = Path(row["path"])
            sidecar = next((file for extension in (".webp", ".jpg", ".png", ".jpeg")
                            if (file := path.with_suffix(extension)).is_file()), None)
            self.app.thumbnail(row["thumbnail"], lambda image, widget=artwork: widget.configure(
                image=image, text="", padding=0), cover=True, local=sidecar,
                ready=lambda widget=artwork: widget.winfo_exists())
        self.canvas.yview_moveto(0)

    def browse(self):
        path = filedialog.askopenfilename(parent=self.app.root, title="Find vlc.exe",
                                          filetypes=[("VLC executable", "vlc.exe")])
        if path and Path(path).name.casefold() != "vlc.exe":
            messagebox.showerror("Playback", "Select vlc.exe.", parent=self.app.root)
            return ""
        return path

    def open(self, row, external=False):
        settings = self.app.archive.settings()
        path = Path(row["path"])
        try:
            if not media_exists(path):
                raise RuntimeError("This archived file is missing. Check the archive drive or scan the creator to download it again.")
            if external or settings["playback"] == EXTERNAL:
                executable = Path(settings["vlc_path"])
                if not executable.is_file():
                    selection = self.browse()
                    if not selection:
                        return
                    executable = Path(selection)
                    self.app.archive.save({"vlc_path": selection})
                    self.app.options["vlc_path"].set(selection)
                open_external(executable, path)
                return
            if not self.player:
                self.player = Player(settings["vlc_path"])
            self.title.set(row["title"])
            self.app.show_page(self.watch)
            self.watch.update_idletasks()
            self.message.set("Opening video…")
            self.play_label.set("Pause")
            self.position.set(0)
            if self.poll_job is not None:
                self.app.root.after_cancel(self.poll_job)
                self.poll_job = None
            self.player.load(path, self.video.winfo_id())
            self.set_volume(self.volume.get())
            self.poll()
        except (OSError, RuntimeError, AttributeError) as error:
            self.message.set(str(error))
            messagebox.showerror("Playback", str(error), parent=self.app.root)

    def toggle_play(self):
        if not self.player or not self.player.player:
            return
        if self.player.control("media_player_is_playing"):
            self.player.control("media_player_set_pause", 1)
        else:
            self.player.control("media_player_play")

    def seek(self, event=None):
        self.seeking = False
        if self.player and self.player.player and self.player.control("media_player_is_seekable"):
            self.player.control("media_player_set_position", self.position.get())

    def set_volume(self, value):
        if self.player and self.player.player:
            self.player.control("audio_set_volume", round(float(value)))

    def toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        self.app.root.attributes("-fullscreen", self.fullscreen)

    def exit_fullscreen(self, event=None):
        if self.fullscreen:
            self.toggle_fullscreen()

    def poll(self):
        self.poll_job = None
        if not self.player or not self.player.player:
            return
        state = self.player.control("media_player_get_state")
        if state == Player.ERROR:
            self.message.set("Playback failed. Try opening this file in VLC.")
            self.play_label.set("Play")
            return
        playing = self.player.control("media_player_is_playing")
        self.play_label.set("Pause" if playing else "Play")
        self.message.set("Playback ended." if state == Player.ENDED else
                         "Opening video…" if state in (0, 1, 2) else "")
        if not self.seeking:
            self.position.set(max(0, self.player.control("media_player_get_position")))
        times = [max(0, self.player.control(name)) // 1000
                 for name in ("media_player_get_time", "media_player_get_length")]
        self.clock.set(" / ".join(f"{value // 60}:{value % 60:02}" for value in times))
        self.poll_job = self.app.root.after(250, self.poll)

    def stop(self):
        self.exit_fullscreen()
        if self.poll_job is not None:
            self.app.root.after_cancel(self.poll_job)
            self.poll_job = None
        if self.player:
            self.player.close()
            self.player = None
