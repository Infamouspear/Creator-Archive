"""Local playback using the Windows LibVLC 3 runtime."""

import ctypes as c
import os
import subprocess
from pathlib import Path

BUILT_IN = "Play in Creator Archive"
EXTERNAL = "Open in VLC"
VLC_LOCATIONS = tuple(Path(os.environ[key]) / "VideoLAN" / "VLC"
                      for key in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)")
                      if os.environ.get(key))


def open_external(executable, media):
    subprocess.Popen([str(executable), "--", str(media)], cwd=executable.parent, close_fds=True)


class Player:
    ENDED = 6
    ERROR = 7

    def __init__(self, executable):
        bundled = Path(__file__).resolve().parent / "vlc-runtime"
        selected = (Path(executable).parent,) if executable else ()
        self.dll = None
        for folder in (bundled, *selected, *VLC_LOCATIONS):
            library = folder / "libvlc.dll"
            if not library.is_file():
                continue
            try:
                self.dll = c.CDLL(str(library))
                break
            except OSError:
                continue
        if self.dll is None:
            raise RuntimeError("The built-in player needs the 64-bit VLC runtime. Install VLC or browse to its location in Settings.")
        self.bindings = {}
        pointer = c.c_void_p
        for name, result, args in (
            ("new", pointer, (c.c_int, c.POINTER(c.c_char_p))),
            ("release", None, (pointer,)),
            ("media_new_path", pointer, (pointer, c.c_char_p)),
            ("media_release", None, (pointer,)),
            ("media_player_new_from_media", pointer, (pointer,)),
            ("media_player_release", None, (pointer,)),
            ("media_player_set_hwnd", None, (pointer, pointer)),
            ("media_player_play", c.c_int, (pointer,)),
            ("media_player_set_pause", None, (pointer, c.c_int)),
            ("media_player_is_playing", c.c_int, (pointer,)),
            ("media_player_stop", None, (pointer,)),
            ("media_player_get_state", c.c_int, (pointer,)),
            ("media_player_get_position", c.c_float, (pointer,)),
            ("media_player_set_position", None, (pointer, c.c_float)),
            ("media_player_get_time", c.c_int64, (pointer,)),
            ("media_player_get_length", c.c_int64, (pointer,)),
            ("media_player_is_seekable", c.c_int, (pointer,)),
            ("audio_set_volume", c.c_int, (pointer, c.c_int)),
        ):
            function = getattr(self.dll, "libvlc_" + name)
            function.restype = result
            function.argtypes = args
            self.bindings[name] = function
        options = (c.c_char_p * 4)(b"--no-video-title-show", b"--no-osd", b"--ignore-config",
                                   b"--avcodec-hw=none")
        self.instance = self.bindings["new"](len(options), options)
        if not self.instance:
            raise RuntimeError("The built-in player could not start LibVLC.")
        self.player = None

    def load(self, path, window):
        self.stop()
        media = self.bindings["media_new_path"](self.instance, str(path).encode("utf-8"))
        if not media:
            raise RuntimeError("VLC could not open this archive file.")
        try:
            self.player = self.bindings["media_player_new_from_media"](media)
        finally:
            self.bindings["media_release"](media)
        if not self.player:
            raise RuntimeError("VLC could not create a player for this file.")
        self.control("media_player_set_hwnd", window)
        if self.control("media_player_play") != 0:
            self.stop()
            raise RuntimeError("VLC could not start playback for this file.")

    def control(self, name, *args):
        return self.bindings[name](self.player, *args)

    def stop(self):
        if self.player:
            self.control("media_player_stop")
            self.control("media_player_release")
            self.player = None

    def close(self):
        self.stop()
        self.bindings["release"](self.instance)
