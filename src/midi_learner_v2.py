"""MIDI Key Light Learner v2.

    pip install mido python-rtmidi pydirectinput
    python midi_learner_v2.py
"""
import configparser
import ctypes
import heapq
import itertools
import math
import os
import queue
import sys
import threading
import time
import tkinter as tk
from collections import deque
from tkinter import filedialog, messagebox, ttk

import mido

try:
    import pydirectinput
    pydirectinput.PAUSE = 0
    # The corner fail-safe can abort a sequence halfway and garble it.
    # The "only when Roblox is focused" option protects other windows instead.
    pydirectinput.FAILSAFE = False
except Exception:
    pydirectinput = None

try:
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("qlad.midilearner.led.2")
except Exception:
    pass

APP_DIR = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
CONFIG_FILE = os.path.join(APP_DIR, "settings.ini")
LOW, HIGH = 21, 108
NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
HANDS = ["Both hands", "Right hand", "Left hand"]
THEMES = ["system", "dark", "light"]

COLOR_PRESETS = {
    "Red": "#ff4757", "Lavender": "#e0b0ff", "Purple": "#9b59b6", "Blue": "#3498db",
    "Green": "#2ecc71", "Orange": "#e67e22", "Yellow": "#f1c40f", "Pink": "#ff69b4", "Cyan": "#1abc9c",
}

# name: (default, minimum, maximum) or default. Old settings.ini files still load.
DEFAULTS = {
    "theme_mode": "system", "always_on_top": False, "viz_always_on_top": False,
    "roblox_always_on_top": False, "enable_audio": True, "enable_weight": True,
    "enable_pedal": True, "enable_hw_lights": True, "volume_level": (100, 0, 200),
    "weight_level": (100, 1, 200), "delay_level": (0, 0, 500), "input_port": "",
    "output_port": "", "target_color": "Red", "pressed_color": "Purple",
    "trail_color": "Lavender", "hand": "Both hands", "split_note": (60, 36, 84),
    "accompany": True, "listen_speed": (100, 25, 200), "show_upcoming": True,
    "show_trails": True, "roblox_focus_only": True, "last_file": "",
    # sound and tuning
    "sound_target": "PC speakers", "instrument": "Grand Piano", "piano_voice": "Grand Piano 1",
    "a4_hz": (440, 415, 466), "transpose": (0, -12, 12), "octave": (0, -3, 3),
    "ghost_on": False, "ghost_cents": (-25, -80, 80), "wobble": (0, 0, 50),
    "wobble_speed": (10, 1, 60), "reverb": (40, 0, 127), "chorus": (0, 0, 127),
}
DEFAULTS.update({f"tune_{i}": (0, -100, 100) for i in range(12)})

TARGETS = ["PC speakers", "Piano"]
INSTRUMENTS = {  # General MIDI programs, for the Windows synth
    "Grand Piano": 0, "Bright Piano": 1, "Honky-tonk": 3, "Electric Piano": 4, "Harpsichord": 6,
    "Celesta": 8, "Music Box": 10, "Vibraphone": 11, "Church Organ": 19, "Accordion": 21,
    "Nylon Guitar": 24, "Strings": 48, "Choir": 52, "Flute": 73, "Synth Pad": 89,
}
PIANO_VOICES = {  # bank MSB, LSB, program from Yamaha's CLP-525 MIDI Reference
    "Grand Piano 1": (108, 0, 0), "Grand Piano 2": (108, 3, 0), "Grand Piano 3": (108, 2, 1),
    "E.Piano 1": (108, 0, 5), "E.Piano 2": (108, 0, 4), "Harpsichord": (108, 0, 6),
    "Vibraphone": (108, 0, 11), "Pipe Organ": (108, 1, 19), "Jazz Organ": (108, 0, 16),
    "Strings": (108, 0, 48),
}
CREEPY = [5, 22, -8, 15, 28, -5, 18, 10, -12, 8, 25, -10]
# name: (cents for C..B, second string cents or None, wobble cents)
TUNINGS = {
    "Normal (equal)": ([0] * 12, None, 0),
    "Just (C major)": ([0, 12, 4, 16, -14, -2, -10, 2, 14, -16, -4, -12], None, 0),
    "Pythagorean": ([0, 14, 4, -6, 8, -2, 12, 2, 16, 6, -4, 10], None, 0),
    "Meantone": ([0, -24, -7, 10, -14, 3, -21, -3, -27, -10, 7, -17], None, 0),
    "Werckmeister III": ([0, -10, -8, -6, -10, -2, -12, -4, -8, -12, -4, -8], None, 0),
    "Creepy": (CREEPY, -28, 0),
    "Honky-tonk": ([0] * 12, 22, 0),
    "Warped tape": ([0] * 12, None, 25),
}
NOTE_CHANNELS = [0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12]  # one per note name (9 = drums)
GHOST = 13
CHANNELS = NOTE_CHANNELS + [GHOST]


def note_name(note):
    return f"{NAMES[note % 12]}{note // 12 - 1}"


def read_config(path):
    values = {k: (v[0] if isinstance(v, tuple) else v) for k, v in DEFAULTS.items()}
    config = configparser.ConfigParser(interpolation=None)
    try:
        config.read(path, encoding="utf-8")
        section = config["Settings"]
    except Exception:
        return values
    for key, default in DEFAULTS.items():
        if key not in section:
            continue
        try:
            if isinstance(default, bool):
                values[key] = section.getboolean(key)
            elif isinstance(default, tuple):
                values[key] = max(default[1], min(default[2], section.getint(key)))
            else:
                values[key] = section[key]
        except ValueError:
            pass
    for key, allowed in (("theme_mode", THEMES), ("hand", HANDS), ("target_color", COLOR_PRESETS),
                         ("pressed_color", COLOR_PRESETS), ("trail_color", COLOR_PRESETS),
                         ("sound_target", TARGETS), ("instrument", INSTRUMENTS),
                         ("piano_voice", PIANO_VOICES)):
        if values[key] not in allowed:
            values[key] = DEFAULTS[key]
    return values


def write_config(path, values):
    config = configparser.ConfigParser(interpolation=None)
    config["Settings"] = {k: str(values[k]) for k in DEFAULTS}
    with open(path, "w", encoding="utf-8") as f:
        config.write(f)


def load_steps(path, window=0.06):
    """[(seconds, {note: (velocity, length)})], one entry per chord. Drums are ignored."""
    now, open_notes, notes = 0.0, {}, []
    for msg in mido.MidiFile(path):
        now += msg.time
        if msg.type not in ("note_on", "note_off") or msg.channel == 9 or not LOW <= msg.note <= HIGH:
            continue
        key = (msg.channel, msg.note)
        if key in open_notes:
            start, velocity = open_notes.pop(key)
            notes.append((start, msg.note, velocity, max(0.05, now - start)))
        if msg.type == "note_on" and msg.velocity > 0:
            open_notes[key] = (now, msg.velocity)
    notes += [(start, key[1], v, 0.5) for key, (start, v) in open_notes.items()]
    steps = []
    for start, note, velocity, length in sorted(notes):
        # measured from the FIRST note of the chord, so fast runs stay separate steps
        if not steps or start - steps[-1][0] > window:
            steps.append((start, {}))
        steps[-1][1][note] = (velocity, length)
    return steps


class Trainer:
    """Wait-for-you practice. No window code, so it can be tested on its own."""
    EARLY = 0.5  # a key hit this many seconds before a step appears still counts

    def __init__(self, play, clock=time.monotonic):
        self.play, self.clock = play, clock  # play(note, velocity, delay, length)
        self.steps = []
        self.hand, self.split, self.accompany = "Both hands", 60, True
        self.loop = None          # (first index, last index)
        self.running = self.finished = False
        self.index = 0
        self.fresh = {}
        self.good = self.wrong = 0

    def mine(self, note):
        return self.hand == "Both hands" or (note >= self.split) == (self.hand == "Right hand")

    def need(self, index=None):
        index = self.index if index is None else index
        if not 0 <= index < len(self.steps):
            return set()
        return {n for n in self.steps[index][1] if self.mine(n)}

    def bounds(self):
        first, last = self.loop or (0, len(self.steps) - 1)
        first = max(0, min(first, len(self.steps) - 1))
        return first, max(first, min(last, len(self.steps) - 1))

    def start(self):
        if not self.steps:
            return
        first, last = self.bounds()
        if not any(self.need(i) for i in range(first, last + 1)):
            return
        if not first <= self.index <= last or self.finished:
            self.index, self.good, self.wrong = first, 0, 0
        self.running, self.finished, self.fresh = True, False, {}
        self.settle(self.steps[self.index][0])

    def settle(self, since):
        """Move past steps that have nothing for your hand, playing them for you."""
        first, last = self.bounds()
        if self.loop and not any(self.need(i) for i in range(first, last + 1)):
            self.running, self.index = False, first  # nothing for this hand in the loop
            return
        while self.index <= last and not self.need():
            self.accompaniment(self.index, since)
            self.index += 1
        if self.index <= last:
            return
        if self.loop:
            self.index = first
            self.settle(self.steps[first][0])
        else:
            self.running, self.finished, self.index = False, True, 0

    def accompaniment(self, index, since):
        if not self.accompany:
            return
        start, notes = self.steps[index]
        for note, (velocity, length) in notes.items():
            if not self.mine(note):
                self.play(note, velocity, max(0.0, start - since), length)

    def press(self, note, held):
        if not self.running or not self.mine(note):
            return
        self.fresh[note] = self.clock()
        if note in self.need():
            self.good += 1
        else:
            self.wrong += 1
        self.check(held)

    def check(self, held):
        need = self.need()
        if self.running and need and need <= held and need <= set(self.fresh):
            for note in need:
                del self.fresh[note]
            self.advance()

    def release(self, note):
        self.fresh.pop(note, None)

    def advance(self):
        since = self.steps[self.index][0]
        self.accompaniment(self.index, since)
        self.index += 1
        self.settle(since)
        cutoff = self.clock() - self.EARLY
        self.fresh = {n: t for n, t in self.fresh.items() if t >= cutoff}

    def skip(self):
        if self.running:
            self.fresh = {}
            self.advance()

    def back(self):
        first = self.bounds()[0]
        previous = [i for i in range(first, self.index) if self.need(i)]
        if previous:
            self.index, self.fresh = previous[-1], {}

    def reset(self):
        self.running = self.finished = False
        self.index, self.fresh, self.good, self.wrong = 0, {}, 0, 0

    def accuracy(self):
        total = self.good + self.wrong
        return 100 if not total else round(100 * self.good / total)


class Audio:
    """Plays through the Windows synth or the piano, with tuning, on its own thread.

    Each note name gets its own channel, so each one can be tuned separately.
    """

    def __init__(self, send=None, cfg=None):
        self.cfg = cfg or {k: (v[0] if isinstance(v, tuple) else v) for k, v in DEFAULTS.items()}
        self.handle = None
        self.custom_send = send   # used by tests
        self.piano_send = None    # set while the sound goes to the piano
        self.heap, self.order = [], itertools.count()
        self.condition = threading.Condition()
        self.voices = {}          # (tag, key) -> [(channel, note), ...]
        self.counts, self.sent = {}, {}
        self.alive = True
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def open(self):
        with self.condition:
            if self.handle or self.custom_send:
                return True
            try:
                handle = ctypes.c_void_p()
                if ctypes.windll.winmm.midiOutOpen(ctypes.byref(handle), -1, 0, 0, 0):
                    return False
                self.handle = handle
                self.sent = {}
                return True
            except Exception:
                return False

    def short(self, packed):
        if self.piano_send:
            self.piano_send(packed)
        elif self.custom_send:
            self.custom_send(packed)
        elif self.handle:
            ctypes.windll.winmm.midiOutShortMsg(self.handle, packed)

    def out(self, status, one, two=0):
        self.short(status | (one << 8) | (two << 16))

    def use_piano(self, send):
        """send(packed) routes sound to the piano; None goes back to the PC."""
        with self.condition:
            if send == self.piano_send:
                return
            self.silence()
            if self.piano_send:   # leave the piano in tune, with its keys working
                for channel in CHANNELS:
                    self.out(0xE0 | channel, 0, 64)
                    self.out(0xB0 | channel, 91, 40)
                    self.out(0xB0 | channel, 93, 0)
                    self.out(0xB0 | channel, 0, 108)
                    self.out(0xB0 | channel, 32, 0)
                    self.out(0xC0 | channel, 0)
                self.out(0xB0, 122, 127)
            self.piano_send, self.sent = send, {}
            if send:
                self.out(0xB0, 122, 0)  # local control off: you only hear the tuned sound
            self.refresh()

    def send(self, status, one, two, delay=0.0, tag="live"):
        with self.condition:
            item = (time.monotonic() + delay, next(self.order), tag, status, one, two)
            heapq.heappush(self.heap, item)
            self.condition.notify()

    def stop_voice(self, key):
        for voice in self.voices.pop(key, []):
            self.counts[voice] -= 1
            if not self.counts[voice]:
                del self.counts[voice]
                self.out(0x80 | voice[0], voice[1])

    def play(self, tag, status, one, two):
        if status == 0x90 and two:
            self.stop_voice((tag, one))
            self.refresh()
            cfg = self.cfg
            note = max(0, min(127, one + cfg["transpose"] + 12 * cfg["octave"]))
            voices = [(NOTE_CHANNELS[note % 12], note, two)]
            if cfg["ghost_on"]:
                voices.append((GHOST, note, max(1, two * 3 // 4)))
            for channel, pitch, velocity in voices:
                self.counts[channel, pitch] = self.counts.get((channel, pitch), 0) + 1
                self.out(0x90 | channel, pitch, velocity)
            self.voices[tag, one] = [v[:2] for v in voices]
        elif status in (0x80, 0x90):
            self.stop_voice((tag, one))
        else:
            for channel in CHANNELS:
                self.out(status | channel, one, two)

    def refresh(self):
        """Send whatever tuning or sound setting changed."""
        if not (self.handle or self.custom_send or self.piano_send):
            return
        cfg = self.cfg
        if self.piano_send:
            voice = PIANO_VOICES[cfg["piano_voice"]]
        else:
            voice = (0, 0, INSTRUMENTS[cfg["instrument"]])
        master = 1200 * math.log2(cfg["a4_hz"] / 440)
        now = time.monotonic()
        for i, channel in enumerate(CHANNELS):
            if self.sent.get((channel, "voice")) != voice:
                self.out(0xB0 | channel, 0, voice[0])
                self.out(0xB0 | channel, 32, voice[1])
                self.out(0xC0 | channel, voice[2])
                self.sent[channel, "voice"] = voice
            for number, key in ((91, "reverb"), (93, "chorus")):
                if self.sent.get((channel, number)) != cfg[key]:
                    self.out(0xB0 | channel, number, cfg[key])
                    self.sent[channel, number] = cfg[key]
            cents = master + (cfg["ghost_cents"] if channel == GHOST else cfg[f"tune_{i}"])
            cents += cfg["wobble"] * math.sin(2 * math.pi * cfg["wobble_speed"] / 10 * now + i)
            bend = max(0, min(16383, 8192 + round(cents * 8192 / 200)))  # range +-200 cents
            if self.sent.get((channel, "bend"), 8192) != bend:
                self.out(0xE0 | channel, bend & 127, bend >> 7)
                self.sent[channel, "bend"] = bend

    def run(self):
        last = 0.0
        with self.condition:
            while self.alive:
                now = time.monotonic()
                while self.heap and self.heap[0][0] <= now:
                    self.play(*heapq.heappop(self.heap)[2:])
                if now - last >= 0.03:
                    last = now
                    self.refresh()
                self.condition.wait(min(0.03, max(0, self.heap[0][0] - now)) if self.heap else 0.03)

    def silence(self, tag=None):
        """Drop queued events and stop sounding notes (all, or one kind)."""
        with self.condition:
            self.heap = [e for e in self.heap if tag and e[2] != tag]
            heapq.heapify(self.heap)
            for key in [k for k in self.voices if not tag or k[0] == tag]:
                self.stop_voice(key)
            if not tag:
                for channel in CHANNELS:
                    self.out(0xB0 | channel, 64, 0)
                    self.out(0xB0 | channel, 123, 0)

    def close(self):
        self.use_piano(None)
        self.silence()
        with self.condition:
            self.alive = False
            self.condition.notify()
        self.thread.join(timeout=1)
        if self.handle:
            try:
                ctypes.windll.winmm.midiOutClose(self.handle)
            except Exception:
                pass
            self.handle = None


ROBLOX_KEYS = ["num0", "numpad1", "numpad2", "numpad3", "numpad4", "numpad5",
               "numpad6", "numpad7", "numpad8", "numpad9", "subtract", "add"]
ROBLOX_SCANCODES = [0x52, 0x4F, 0x50, 0x51, 0x4B, 0x4C, 0x4D, 0x47, 0x48, 0x49, 0x4A, 0x4E]


def roblox_note(on, note, velocity):
    return ["multiply"] + [ROBLOX_KEYS[v] for v in
                           (note // 12, note % 12, velocity // 12, velocity % 12, int(on), 0)]


def roblox_pedal(value):
    return ["multiply"] + [ROBLOX_KEYS[v] for v in (143 // 12, 143 % 12, value // 12, value % 12)]


def roblox_focused():
    try:
        user32 = ctypes.windll.user32
        title = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(user32.GetForegroundWindow(), title, 256)
        return title.value.strip() == "Roblox"
    except Exception:
        return False


class Roblox:
    """Types the numpad sequences on a separate thread so playing never lags."""

    def __init__(self, press=None, focused=roblox_focused):
        if press is None and pydirectinput:
            pydirectinput.KEYBOARD_MAPPING.update(zip(ROBLOX_KEYS, ROBLOX_SCANCODES))
            pydirectinput.KEYBOARD_MAPPING["multiply"] = 0x37
            press = pydirectinput.press
        self.press, self.focused = press, focused
        self.connected, self.focus_only = False, True
        self.down, self.owed = set(), set()  # notes on in Roblox / releases still to send
        self.pedal_down = False
        self.queue = queue.Queue()
        self.error = ""
        threading.Thread(target=self.run, daemon=True).start()

    def allowed(self):
        return not self.focus_only or self.focused()

    def type(self, keys):
        try:
            for key in keys:
                self.press(key)
        except Exception as e:
            self.error = f"Keystroke error: {e}"

    def handle(self, kind, a, b):
        if kind == "on" and self.connected and self.allowed():
            self.type(roblox_note(True, a, b))
            self.down.add(a)
            self.owed.discard(a)
        elif kind == "off" and a in self.down:
            self.owed.add(a)
        elif kind == "pedal" and self.connected and self.allowed():
            self.type(roblox_pedal(a))
            self.pedal_down = a >= 64
        elif kind == "release_all":
            self.owed |= self.down
        self.flush()

    def flush(self):
        """Releases wait until Roblox is focused again, so notes never stay stuck."""
        if (self.owed or (self.pedal_down and not self.connected)) and self.allowed():
            for note in sorted(self.owed):
                self.type(roblox_note(False, note, 0))
                self.down.discard(note)
            self.owed.clear()
            if self.pedal_down and not self.connected:
                self.type(roblox_pedal(0))
                self.pedal_down = False

    def run(self):
        while True:
            try:
                event = self.queue.get(timeout=0.1)
            except queue.Empty:
                self.flush()
                continue
            self.handle(*event)
            self.queue.task_done()

    def note(self, on, note, velocity=0):
        if self.press:
            self.queue.put(("on" if on else "off", note, velocity))

    def pedal(self, value):
        if self.press and self.connected:
            self.queue.put(("pedal", value, 0))

    def connect(self, yes):
        self.connected = yes
        if not yes and self.press:
            self.queue.put(("release_all", 0, 0))


class Midi:
    """Reads the piano on its own thread and routes sound and Roblox right away."""

    def __init__(self, cfg, audio, roblox):
        self.cfg, self.audio, self.roblox = cfg, audio, roblox
        self.lock = threading.Lock()
        self.out_lock = threading.RLock()
        self.inport = self.outport = None
        self.in_name = self.out_name = ""
        self.events = deque()   # for the window thread
        self.lit = set()
        self.alive = True
        threading.Thread(target=self.run, daemon=True).start()

    def open(self, in_name, out_name):
        errors = []
        with self.lock:
            if in_name != self.in_name or not self.inport:
                self.close_port("inport")
                self.in_name = in_name
                if in_name:
                    try:
                        self.inport = mido.open_input(in_name)
                    except Exception as e:
                        errors.append(f"Input: {e}")
        with self.out_lock:
            if out_name != self.out_name or not self.outport:
                self.unlight()
                self.close_port("outport")
                self.out_name = out_name
                if out_name:
                    try:
                        self.outport = mido.open_output(out_name)
                    except Exception as e:
                        errors.append(f"Output: {e}")
        return errors

    def close_port(self, attribute):
        port = getattr(self, attribute)
        if port:
            try:
                port.close()
            except Exception:
                pass
        setattr(self, attribute, None)

    def light(self, wanted):
        """Make exactly these keys lit on a light-up keyboard."""
        with self.out_lock:
            if not self.outport or wanted == self.lit:
                return
            try:
                for note in self.lit - wanted:
                    self.outport.send(mido.Message("note_off", note=note))
                for note in wanted - self.lit:
                    self.outport.send(mido.Message("note_on", note=note, velocity=1))
                self.lit = set(wanted)
            except Exception:
                self.lit = set()

    def send_raw(self, packed):
        length = 2 if packed & 0xF0 == 0xC0 else 3
        with self.out_lock:
            if self.outport:
                try:
                    self.outport.send(mido.Message.from_bytes(list(packed.to_bytes(3, "little"))[:length]))
                except Exception:
                    pass

    def unlight(self):  # caller holds out_lock
        for note in self.lit:
            try:
                self.outport.send(mido.Message("note_off", note=note))
            except Exception:
                pass
        self.lit = set()

    def route(self, msg):
        cfg = self.cfg
        delay = cfg["delay_level"] / 1000
        if msg.type == "note_on" and msg.velocity > 0:
            self.roblox.note(True, msg.note, msg.velocity)
            if cfg["enable_audio"]:
                velocity = msg.velocity * (cfg["weight_level"] / 100 if cfg["enable_weight"] else 1)
                velocity *= cfg["volume_level"] / 100
                if cfg["volume_level"]:
                    self.audio.send(0x90, msg.note, max(1, min(127, int(velocity))), delay)
            self.events.append(("on", msg.note))
        elif msg.type in ("note_on", "note_off"):
            self.roblox.note(False, msg.note)
            self.audio.send(0x80, msg.note, 0, delay)  # always, so nothing can stick
            self.events.append(("off", msg.note))
        elif msg.type == "control_change":
            pedal = msg.control in (64, 66, 67)
            if pedal and not cfg["enable_pedal"]:
                return
            if msg.control == 64:
                self.roblox.pedal(msg.value)
            if cfg["enable_audio"]:
                self.audio.send(0xB0, msg.control, msg.value, delay)

    def run(self):
        while self.alive:
            with self.lock:
                if self.inport:
                    try:
                        for msg in self.inport.iter_pending():
                            self.route(msg)
                    except Exception:
                        self.close_port("inport")
            time.sleep(0.002)

    def close(self):
        self.alive = False
        with self.lock:
            self.close_port("inport")
        with self.out_lock:
            self.unlight()
            self.close_port("outport")


def windows_theme():
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
        return "light" if winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 1 else "dark"
    except Exception:
        return "dark"


def dark_title_bar(window, dark):
    try:
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id()) or window.winfo_id()
        value = ctypes.c_int(int(dark))
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass


class Visualizer:
    WHITE, BLACK, TOP, HEIGHT, ROW = 21, 12, 310, 450, 26
    WIDTH = 52 * 21 + 20  # room for all 52 white keys

    def __init__(self, app):
        self.app = app
        self.window = tk.Toplevel(app.root)
        self.window.title("MIDI Piano Visualizer")
        self.window.geometry(f"{self.WIDTH}x{self.HEIGHT}")
        self.window.resizable(False, False)
        self.window.attributes("-topmost", app.cfg["viz_always_on_top"])
        dark_title_bar(self.window, True)
        self.canvas = tk.Canvas(self.window, width=self.WIDTH, height=self.HEIGHT,
                                bg="#0f0f11", highlightthickness=0)
        self.canvas.pack()
        self.keys, self.colors, self.trails, self.floating = {}, {}, {}, []
        self.preview = None
        self.draw_keyboard()
        self.animate()

    def draw_keyboard(self):
        x, black = 10, []
        for note in range(LOW, HIGH + 1):
            if note % 12 in (1, 3, 6, 8, 10):
                black.append((note, x - self.BLACK // 2))  # centred on the gap
            else:
                self.keys[note] = (self.canvas.create_rectangle(
                    x, self.TOP, x + self.WHITE - 1, self.HEIGHT, outline="#b5b5b5"), x, x + self.WHITE - 1, False)
                if note % 12 == 0:
                    self.canvas.create_text(x + 10, self.HEIGHT - 10, text=note_name(note),
                                            fill="#888888", font=("Arial", 7))
                x += self.WHITE
        for note, left in black:  # drawn last, so they stay on top
            self.keys[note] = (self.canvas.create_rectangle(
                left, self.TOP, left + self.BLACK, self.TOP + 85, outline="#050505"), left, left + self.BLACK, True)
        self.canvas.create_rectangle(0, self.TOP - 4, self.WIDTH, self.TOP, fill="#1a1a1a", outline="")

    def draw_upcoming(self, upcoming, color):
        self.canvas.delete("upcoming")
        for row, notes in enumerate(upcoming):
            bottom = self.TOP - 8 - row * self.ROW
            for note in notes:
                _, x1, x2, _ = self.keys[note]
                self.canvas.create_rectangle(x1 + 1, bottom - self.ROW + 6, x2 - 1, bottom, tags="upcoming",
                                             fill=color if row == 0 else "", outline=color, width=2)
                if row == 0:
                    self.canvas.create_text((x1 + x2) / 2, bottom - self.ROW - 4, text=note_name(note),
                                            fill="#ffffff", font=("Arial", 8, "bold"), tags="upcoming")

    def animate(self):
        if not self.window.winfo_exists():
            return
        cfg, pressed = self.app.cfg, self.app.held | self.app.listening
        targets = self.app.targets()
        target, hit, trail = (COLOR_PRESETS[cfg[k]] for k in ("target_color", "pressed_color", "trail_color"))

        upcoming = self.app.upcoming() if cfg["show_upcoming"] else []
        if (upcoming, target) != self.preview:
            self.draw_upcoming(upcoming, target)
            self.preview = (upcoming, target)

        for note in [n for n in self.trails if n not in pressed or not cfg["show_trails"]]:
            self.floating.append(self.trails.pop(note))
        if cfg["show_trails"]:
            for note in pressed:
                if note not in self.keys:
                    continue
                if note in self.trails:
                    x1, y1, x2, y2 = self.canvas.coords(self.trails[note])
                    self.canvas.coords(self.trails[note], x1, max(-5, y1 - 5), x2, y2)
                else:
                    _, x1, x2, _ = self.keys[note]
                    self.trails[note] = self.canvas.create_rectangle(
                        x1 + 4, self.TOP - 12, x2 - 4, self.TOP - 4, fill=trail, outline="")
        alive = []
        for item in self.floating:
            self.canvas.move(item, 0, -5)
            if self.canvas.coords(item)[3] > 0:
                alive.append(item)
            else:
                self.canvas.delete(item)
        self.floating = alive

        for note, (rect, _, _, is_black) in self.keys.items():
            color = (hit if note in pressed else target if note in targets
                     else "#1e1e24" if is_black else "#fcfcfc")
            if self.colors.get(note) != color:
                self.canvas.itemconfig(rect, fill=color)
                self.colors[note] = color
        self.window.after(16, self.animate)


class App:
    def __init__(self, root, audio=None, roblox=None):
        self.root = root
        self.cfg = read_config(CONFIG_FILE)
        self.vars = {}
        self.audio = audio or Audio(cfg=self.cfg)
        self.audio.cfg = self.cfg
        self.roblox = roblox or Roblox()
        self.roblox.focus_only = self.cfg["roblox_focus_only"]
        self.midi = Midi(self.cfg, self.audio, self.roblox)
        self.trainer = Trainer(self.play_note)
        self.held, self.listening = set(), set()
        self.listen_queue, self.listen_at, self.listen_clock = deque(), 0.0, 0.0
        self.path = ""
        self.visualizer = self.roblox_window = None
        self.last_port_check = 0.0
        self.shown = None

        root.title("MIDI Key Light Learner")
        root.geometry("640x740")
        icon = os.path.join(getattr(sys, "_MEIPASS", APP_DIR), "app_icon.ico")
        if os.path.exists(icon):
            try:
                root.iconbitmap(icon)
            except tk.TclError:
                pass
        self.options_open = False
        self.build()
        self.apply_setting()
        self.apply_theme()
        self.refresh_ports()
        self.open_ports()
        if self.cfg["last_file"] and os.path.isfile(self.cfg["last_file"]):
            self.load(self.cfg["last_file"])
        root.protocol("WM_DELETE_WINDOW", self.close)
        for key, action in (("<space>", self.skip), ("<Left>", self.back), ("<Return>", self.start)):
            root.bind(key, lambda e, a=action: self.shortcut(e, a))
        self.timer = root.after(5, self.tick)

    @staticmethod
    def shortcut(event, action):
        """Space, Enter and Left arrow, unless you are typing or using a control."""
        kind = event.widget.winfo_class() if hasattr(event.widget, "winfo_class") else ""
        if kind in ("Tk", "Frame", "Label", "Labelframe"):
            action()

    # ---------- settings plumbing ----------
    def var(self, key):
        if key not in self.vars:
            value = self.cfg[key]
            kind = tk.BooleanVar if isinstance(value, bool) else tk.IntVar if isinstance(value, int) else tk.StringVar
            self.vars[key] = kind(value=value)
            self.vars[key].trace_add("write", lambda *_, k=key: self.changed(k))
        return self.vars[key]

    def changed(self, key):
        try:
            self.cfg[key] = self.vars[key].get()
        except tk.TclError:
            return
        self.apply_setting(key)

    def apply_setting(self, key=None):
        cfg = self.cfg
        if key in (None, "always_on_top"):
            self.root.attributes("-topmost", cfg["always_on_top"])
        if key == "viz_always_on_top" and self.alive(self.visualizer):
            self.visualizer.window.attributes("-topmost", cfg["viz_always_on_top"])
        if key == "roblox_always_on_top" and self.roblox_window and self.roblox_window.winfo_exists():
            self.roblox_window.attributes("-topmost", cfg["roblox_always_on_top"])
        if key in (None, "enable_audio"):
            if cfg["enable_audio"]:
                self.audio.open()
            else:
                self.audio.silence()
        if key == "roblox_focus_only":
            self.roblox.focus_only = cfg[key]
        if key in (None, "hand", "split_note", "accompany"):
            trainer = self.trainer
            trainer.hand, trainer.split, trainer.accompany = cfg["hand"], cfg["split_note"], cfg["accompany"]
            trainer.fresh = {}
            if key and trainer.running:
                trainer.settle(trainer.steps[trainer.index][0])
        if key in ("input_port", "output_port"):
            self.open_ports()
        if key in ("sound_target", "enable_audio"):
            self.route_sound()

    # ---------- window (same layout as the original app) ----------
    def check(self, parent, key, text, row, column):
        tk.Checkbutton(parent, text=text, variable=self.var(key)).grid(row=row, column=column, sticky="w", padx=6)

    def scale(self, parent, key, label, row, column=0, length=150):
        _, low, high = DEFAULTS[key]
        tk.Label(parent, text=label).grid(row=row, column=column, sticky="e", padx=4)
        tk.Scale(parent, from_=low, to=high, orient="horizontal", variable=self.var(key), length=length,
                 bd=1, highlightthickness=0).grid(row=row, column=column + 1, sticky="w")

    def combo(self, parent, key, label, values, row, column=0, width=17):
        tk.Label(parent, text=label).grid(row=row, column=column, sticky="e", padx=4, pady=2)
        box = ttk.Combobox(parent, textvariable=self.var(key), values=list(values), state="readonly", width=width)
        box.grid(row=row, column=column + 1, sticky="w", pady=2)
        return box

    def button(self, parent, text, color, command, width=10, fg="white"):
        widget = tk.Button(parent, text=text, bg=color, fg=fg, width=width, font=("Arial", 9, "bold"),
                           command=command, takefocus=0)
        widget.keep_color = True
        return widget

    def build(self):
        self.top_bar = tk.Frame(self.root, bg="#2c3e50", height=40)
        self.top_bar.keep_color = True
        self.top_bar.pack(fill="x", side="top")
        self.top_bar.pack_propagate(False)
        self.options_button = tk.Button(self.top_bar, text="≡ Options Panel", bg="#34495e", fg="white",
                                        font=("Arial", 10, "bold"), bd=0, padx=12, command=self.toggle_options)
        self.options_button.keep_color = True
        self.options_button.pack(side="left", fill="y")

        self.drawer = tk.Frame(self.root)
        self.drawer.drawer = True
        tabs = tk.Frame(self.drawer)
        tabs.pack(fill="x", padx=15, pady=(6, 2))
        self.pages, self.tabs = {}, {}
        for name in ("General", "Practice", "Tune", "Colors"):
            tab = tk.Button(tabs, text=name, bd=0, padx=14, pady=2, takefocus=0,
                            command=lambda n=name: self.show_page(n))
            tab.keep_color = True
            tab.pack(side="left", padx=2)
            self.tabs[name] = tab
            self.pages[name] = tk.Frame(self.drawer)
        self.build_general(self.pages["General"])
        self.build_practice(self.pages["Practice"])
        self.build_tune(self.pages["Tune"])
        self.build_colors(self.pages["Colors"])
        self.show_page("General")

        main = self.main = tk.Frame(self.root)
        main.pack(fill="both", expand=True)
        tk.Button(main, text="Browse MIDI File", command=self.browse).pack(pady=10)
        self.file_label = tk.Label(main, text="No file selected", font=("Arial", 9, "italic"))
        self.file_label.muted = True
        self.file_label.pack(pady=2)
        self.status = tk.Label(main, text="Status: Ready", font=("Arial", 13, "bold"))
        self.status.pack(pady=10)
        self.progress = tk.Label(main, text="Step: 0 / 0", font=("Arial", 10))
        self.progress.pack()
        self.notes_label = tk.Label(main, text="", font=("Arial", 18, "bold"))
        self.notes_label.pack()
        self.button(main, "🎹 Open Visualizer", "#9b59b6", self.open_visualizer, 20).pack(pady=8)
        self.button(main, "🎮 Roblox MIDI Connect", "#e67e22", self.open_roblox, 22).pack(pady=8)
        row = tk.Frame(main)
        row.pack(side="bottom", pady=25)
        self.button(row, "START", "green", self.start).pack(side="left", padx=15)
        self.button(row, "SKIP STEP", "orange", self.skip, 12, "black").pack(side="left", padx=15)
        self.button(row, "RESET", "red", self.reset).pack(side="left", padx=15)

    def build_general(self, page):
        checks = tk.Frame(page)
        checks.pack()
        for i, (key, text) in enumerate((
                ("enable_audio", "🔊 Audio Engine"), ("enable_weight", "⚖️ Weight Scaling"),
                ("enable_pedal", "🎛️ Pedal Support"), ("enable_hw_lights", "💡 HW Lights Support"),
                ("always_on_top", "Always on Top"), ("viz_always_on_top", "Visualizer Always on Top"))):
            self.check(checks, key, text, i // 3, i % 3)
        sliders = tk.Frame(page)
        sliders.pack(pady=4)
        self.scale(sliders, "volume_level", "Vol:", 0, 0, 90)
        self.scale(sliders, "weight_level", "Weight:", 0, 2, 90)
        self.scale(sliders, "delay_level", "Delay (ms):", 0, 4, 90)
        ports = tk.Frame(page)
        ports.pack(pady=4)
        self.port_boxes = {
            "input_port": self.combo(ports, "input_port", "Input Port:", [], 0, width=40),
            "output_port": self.combo(ports, "output_port", "Output Port:", [], 1, width=40),
        }
        row = tk.Frame(page)
        row.pack(pady=4)
        self.theme_button = tk.Button(row, command=self.cycle_theme, font=("Arial", 9), takefocus=0)
        self.theme_button.keep_color = True
        self.theme_button.pack(side="left", padx=6)
        self.button(row, "💾 Save", "#2ecc71", self.save, 8).pack(side="left", padx=6)

    def build_practice(self, page):
        grid = tk.Frame(page)
        grid.pack(pady=4)
        self.combo(grid, "hand", "You play:", HANDS, 0)
        tk.Label(grid, text="Right hand starts at note:").grid(row=0, column=2, padx=4)
        tk.Spinbox(grid, from_=36, to=84, textvariable=self.var("split_note"), width=5).grid(row=0, column=3)
        self.check(grid, "accompany", "Computer plays the other hand", 1, 0)
        grid.grid_slaves(row=1, column=0)[0].grid(columnspan=2)
        self.check(grid, "show_upcoming", "Show upcoming notes", 1, 2)
        self.check(grid, "show_trails", "Note trails", 1, 3)
        loop = tk.Frame(page)
        loop.pack(pady=6)
        self.loop_on = tk.BooleanVar(value=False)
        self.loop_from, self.loop_to = tk.StringVar(value="1"), tk.StringVar(value="8")
        tk.Checkbutton(loop, text="Loop steps", variable=self.loop_on, command=self.set_loop).pack(side="left")
        tk.Entry(loop, textvariable=self.loop_from, width=6).pack(side="left", padx=4)
        tk.Label(loop, text="to").pack(side="left")
        tk.Entry(loop, textvariable=self.loop_to, width=6).pack(side="left", padx=4)
        for variable in (self.loop_from, self.loop_to):
            variable.trace_add("write", lambda *_: self.set_loop())
        speed = tk.Frame(page)
        speed.pack()
        self.scale(speed, "listen_speed", "Listen speed %:", 0, 0, 220)
        row = tk.Frame(page)
        row.pack(pady=8)
        self.button(row, "▶ LISTEN", "#3498db", self.listen).pack(side="left", padx=8)
        self.button(row, "◀ BACK", "#7f8c8d", self.back).pack(side="left", padx=8)
        tk.Label(page, text="Keys: Enter = start, Space = skip, Left arrow = back").pack()

    def build_tune(self, page):
        top = tk.Frame(page)
        top.pack()
        self.combo(top, "sound_target", "Sound goes to:", TARGETS, 0, 0, 14)
        self.combo(top, "instrument", "PC instrument:", INSTRUMENTS, 0, 2, 14)
        tk.Label(top, text="Tuning preset:").grid(row=1, column=0, sticky="e", padx=4)
        self.tuning_name = tk.StringVar(value="choose...")
        preset = ttk.Combobox(top, textvariable=self.tuning_name, values=list(TUNINGS), state="readonly", width=14)
        preset.grid(row=1, column=1, sticky="w")
        preset.bind("<<ComboboxSelected>>", lambda e: self.use_tuning(self.tuning_name.get()))
        self.combo(top, "piano_voice", "Piano voice:", PIANO_VOICES, 1, 2, 14)
        notes = tk.Frame(page)
        notes.pack(pady=4)
        for i, name in enumerate(NAMES):
            tk.Scale(notes, from_=100, to=-100, variable=self.var(f"tune_{i}"), length=70, width=11,
                     sliderlength=14, bd=1, highlightthickness=0, showvalue=False).grid(row=0, column=i, padx=9)
            tk.Label(notes, textvariable=self.var(f"tune_{i}"), width=4).grid(row=1, column=i)
            tk.Label(notes, text=name, font=("Arial", 9, "bold")).grid(row=2, column=i)
        grid = tk.Frame(page)
        grid.pack()
        for i, (key, label) in enumerate((
                ("a4_hz", "A4 (Hz):"), ("transpose", "Transpose:"), ("octave", "Octave:"),
                ("ghost_cents", "2nd string:"), ("wobble", "Wobble:"), ("wobble_speed", "Speed:"),
                ("reverb", "Reverb:"), ("chorus", "Chorus:"))):
            self.scale(grid, key, label, i // 3, i % 3 * 2, 95)
        self.button(grid, "Reset tuning", "#7f8c8d", self.reset_tuning, 12).grid(row=2, column=4, columnspan=2)
        tk.Checkbutton(page, text="Second detuned string", variable=self.var("ghost_on")).pack(pady=2)

    def build_colors(self, page):
        grid = tk.LabelFrame(page, text="🎨 Visualizer Custom Colors", font=("Arial", 9, "bold"))
        grid.pack(padx=15, pady=10)
        for i, (key, text) in enumerate((("target_color", "Target Keys:"), ("pressed_color", "Pressed Keys:"),
                                         ("trail_color", "Note Trails:"))):
            self.combo(grid, key, text, COLOR_PRESETS, i)

    def show_page(self, name):
        for other, page in self.pages.items():
            page.pack_forget()
            self.tabs[other].config(bg="#16a085" if other == name else "#7f8c8d", fg="white")
        self.pages[name].pack(fill="x", padx=15, pady=(0, 6))

    def toggle_options(self):
        self.options_open = not self.options_open
        if self.options_open:
            self.refresh_ports()
            self.drawer.pack(fill="x", before=self.main)
            self.options_button.config(bg="#16a085", text="✕ Close Options")
        else:
            self.drawer.pack_forget()
            self.options_button.config(bg="#34495e", text="≡ Options Panel")
        self.fit()

    def fit(self):
        """Grow the window if the open panel needs more room than usual."""
        self.root.update_idletasks()
        self.root.geometry(f"640x{max(740, self.root.winfo_reqheight()) if self.options_open else 740}")

    def use_tuning(self, name):
        cents, ghost, wobble = TUNINGS[name]
        for i, value in enumerate(cents):
            self.var(f"tune_{i}").set(value)
        self.var("ghost_on").set(ghost is not None)
        if ghost is not None:
            self.var("ghost_cents").set(ghost)
        self.var("wobble").set(wobble)

    def reset_tuning(self):
        for key in ("a4_hz", "transpose", "octave", "ghost_cents", "wobble_speed", "reverb", "chorus"):
            self.var(key).set(DEFAULTS[key][0])
        self.tuning_name.set("Normal (equal)")
        self.use_tuning("Normal (equal)")

    def route_sound(self):
        """Point the audio engine at the piano or the PC."""
        piano = bool(self.cfg["sound_target"] == "Piano" and self.cfg["enable_audio"] and self.midi.outport)
        self.audio.use_piano(self.midi.send_raw if piano else None)

    def palette(self):
        mode = self.cfg["theme_mode"]
        dark = (windows_theme() if mode == "system" else mode) == "dark"
        if dark:
            return dark, ("#1e1e1e", "#ffffff", "#aaaaaa", "#2d2d2d", "#3d3d3d")
        return dark, ("#f9f9f9", "#000000", "gray", "#ecf0f1", "#ffffff")

    def paint(self, widget, bg, colors):
        _, fg, muted, drawer, field = colors
        if getattr(widget, "drawer", False):
            bg = drawer
        kind = widget.winfo_class()
        if not getattr(widget, "keep_color", False) and not kind.startswith("TC"):
            if kind in ("Frame", "Toplevel", "Tk"):
                widget.config(bg=bg)
            elif kind in ("Label", "Labelframe"):
                widget.config(bg=bg, fg=muted if getattr(widget, "muted", False) else fg)
            elif kind == "Checkbutton":
                widget.config(bg=bg, fg=fg, activebackground=bg, activeforeground=fg, selectcolor=field,
                              highlightthickness=0)
            elif kind == "Scale":
                widget.config(bg=bg, fg=fg, troughcolor=field, activebackground=bg)
            elif kind in ("Entry", "Spinbox"):
                widget.config(bg=field, fg=fg, insertbackground=fg, highlightbackground=bg)
        for child in widget.winfo_children():
            if not isinstance(child, tk.Toplevel):
                self.paint(child, bg, colors)

    def apply_theme(self):
        dark, colors = self.palette()
        self.paint(self.root, colors[0], colors)
        mode = self.cfg["theme_mode"]
        text, color, fg = {"system": ("Theme: System Sync", "#3498db", "white"),
                           "dark": ("Theme: Forced Dark", "#f1c40f", "black"),
                           "light": ("Theme: Forced Light", "#7f8c8d", "white")}[mode]
        self.theme_button.config(text=text, bg=color, fg=fg)
        dark_title_bar(self.root, dark)

    def cycle_theme(self):
        self.cfg["theme_mode"] = THEMES[(THEMES.index(self.cfg["theme_mode"]) + 1) % len(THEMES)]
        self.apply_theme()
        if self.roblox_window and self.roblox_window.winfo_exists():
            self.roblox_window.destroy()
            self.open_roblox()

    @staticmethod
    def alive(visualizer):
        return bool(visualizer and visualizer.window.winfo_exists())

    def open_visualizer(self):
        if self.alive(self.visualizer):
            self.visualizer.window.lift()
        else:
            self.visualizer = Visualizer(self)

    def open_roblox(self):
        if self.roblox_window and self.roblox_window.winfo_exists():
            self.roblox_window.lift()
            return
        window = self.roblox_window = tk.Toplevel(self.root)
        window.title("Roblox MIDI Connect")
        window.resizable(False, False)
        window.attributes("-topmost", self.cfg["roblox_always_on_top"])
        dark, colors = self.palette()
        dark_title_bar(window, dark)
        frame = tk.Frame(window, padx=16, pady=16)
        frame.pack()
        tk.Label(frame, text="Roblox Engine Controller", font=("Arial", 11, "bold")).pack(pady=4)
        tk.Checkbutton(frame, text="Keep Window Always on Top",
                        variable=self.var("roblox_always_on_top")).pack(anchor="w")
        tk.Checkbutton(frame, text="Only type while Roblox is focused",
                        variable=self.var("roblox_focus_only")).pack(anchor="w")
        state = tk.Label(frame, font=("Arial", 10, "italic"))
        state.pack(pady=8)

        def refresh():
            on = self.roblox.connected
            state.config(text="Status: Connected & Streaming" if on else "Status: Disconnected",
                         fg="#2ecc71" if on else "orange")
            connect.config(state="disabled" if on else "normal")
            disconnect.config(state="normal" if on else "disabled")

        def set_connected(yes):
            if yes and not self.roblox.press:
                messagebox.showerror("Roblox", "Install pydirectinput:  pip install pydirectinput", parent=window)
                return
            self.roblox.connect(yes)
            refresh()

        connect = tk.Button(frame, text="Connect to Roblox", bg="#2ecc71", fg="white", width=20,
                            command=lambda: set_connected(True))
        connect.pack(pady=3)
        disconnect = tk.Button(frame, text="Disconnect Engine", bg="#e74c3c", fg="white", width=20,
                               command=lambda: set_connected(False))
        disconnect.pack(pady=3)
        connect.keep_color = disconnect.keep_color = True
        self.paint(window, colors[0], colors)
        refresh()

    # ---------- ports and files ----------
    def refresh_ports(self):
        try:
            names = {"input_port": mido.get_input_names(), "output_port": mido.get_output_names()}
        except Exception as e:
            self.status.config(text=f"MIDI problem: {e}")
            return
        for key, box in self.port_boxes.items():
            box["values"] = names[key]
            if not self.cfg[key] and names[key]:
                # prefer a real instrument over Windows' own synth
                real = [n for n in names[key] if "microsoft" not in n.lower()]
                self.var(key).set((real or names[key])[0])

    def open_ports(self):
        self.audio.use_piano(None)  # reset the old port before changing it
        errors = self.midi.open(self.cfg["input_port"], self.cfg["output_port"])
        self.route_sound()
        if errors:
            self.status.config(text=errors[0][:70])

    def check_ports(self):
        """Reconnect by itself after the cable is pulled out and put back."""
        try:
            present = mido.get_input_names()
        except Exception:
            return
        name = self.cfg["input_port"]
        if self.midi.inport and name not in present:
            with self.midi.lock:
                self.midi.close_port("inport")
                with self.midi.out_lock:
                    self.midi.close_port("outport")
                    self.midi.lit = set()
            self.held.clear()
            self.route_sound()
            self.audio.silence()
            self.status.config(text="Piano unplugged. Waiting for it...")
        elif not self.midi.inport and name in present:
            self.open_ports()
            if self.midi.inport:
                self.status.config(text="Piano connected.")

    def browse(self):
        path = filedialog.askopenfilename(filetypes=[("MIDI files", "*.mid *.midi")])
        if path:
            self.load(path)

    def load(self, path):
        try:
            steps = load_steps(path)
            if not steps:
                raise ValueError("No piano notes in this file.")
        except Exception as e:
            messagebox.showerror("Error", f"Could not load MIDI:\n{e}")
            return
        self.reset()
        self.trainer.steps, self.path = steps, path
        self.var("last_file").set(path)
        self.file_label.config(text=os.path.basename(path))
        self.loop_on.set(False)
        self.loop_to.set(str(min(8, len(steps))))
        self.set_loop()
        self.status.config(text="Status: MIDI Loaded.")

    def save(self):
        try:
            write_config(CONFIG_FILE, self.cfg)
            messagebox.showinfo("Success", "Settings saved successfully!")
        except OSError as e:
            messagebox.showerror("Error", f"Failed to save settings:\n{e}")

    # ---------- practice and listening ----------
    def set_loop(self):
        loop = None
        if self.loop_on.get():
            try:
                first, last = sorted((int(self.loop_from.get()), int(self.loop_to.get())))
                loop = (max(0, first - 1), max(0, last - 1))
            except ValueError:
                pass
        trainer = self.trainer
        trainer.loop = loop
        if trainer.running:
            first, last = trainer.bounds()
            if not any(trainer.need(i) for i in range(first, last + 1)):
                trainer.running = False
                return
            if not first <= trainer.index <= last:
                trainer.index = first
            trainer.settle(trainer.steps[trainer.index][0])

    def play_note(self, note, velocity, delay, length):
        if not self.cfg["enable_audio"] or not self.cfg["volume_level"]:
            return
        velocity = max(1, min(127, velocity * self.cfg["volume_level"] // 100))
        self.audio.send(0x90, note, velocity, delay, "song")
        self.audio.send(0x80, note, 0, delay + length, "song")

    def start(self):
        if not self.trainer.steps:
            messagebox.showwarning("Warning", "Please load a MIDI file first.")
            return
        if self.trainer.running:
            return
        self.stop_listening()
        self.trainer.start()
        self.status.config(text="Status: Playing..." if self.trainer.running
                           else "Status: nothing for that hand here.")

    def listen(self):
        if self.listen_queue or self.listening:
            self.stop_listening()
            self.status.config(text="Status: Stopped listening.")
            return
        if not self.trainer.steps:
            messagebox.showwarning("Warning", "Please load a MIDI file first.")
            return
        first, last = self.trainer.bounds()
        if self.trainer.running:
            first = self.trainer.index
        self.trainer.running = False
        self.audio.silence("song")
        steps = self.trainer.steps[first:last + 1]
        origin = steps[0][0]
        events = []
        for index, (start, notes) in enumerate(steps, first):
            events.append((start - origin, 1, "step", index, None))
            for note, (velocity, length) in notes.items():
                events.append((start - origin, 2, "on", note, velocity))
                events.append((start - origin + length, 0, "off", note, None))
        self.listen_queue = deque(sorted(events, key=lambda e: e[:2]))
        self.listen_at, self.listen_clock = 0.0, time.monotonic()
        self.status.config(text="Status: Listening (press LISTEN to stop)")

    def stop_listening(self):
        self.listen_queue.clear()
        self.listening.clear()
        self.audio.silence("song")

    def run_listening(self, now):
        if not self.listen_queue:
            return
        self.listen_at += (now - self.listen_clock) * self.cfg["listen_speed"] / 100
        self.listen_clock = now
        while self.listen_queue and self.listen_queue[0][0] <= self.listen_at:
            _, _, kind, value, velocity = self.listen_queue.popleft()
            if kind == "step":
                self.trainer.index = value
            elif kind == "on":
                self.listening.add(value)
                if self.cfg["enable_audio"] and self.cfg["volume_level"]:
                    loud = max(1, min(127, velocity * self.cfg["volume_level"] // 100))
                    self.audio.send(0x90, value, loud, 0, "song")
            else:
                self.listening.discard(value)
                self.audio.send(0x80, value, 0, 0, "song")
        if not self.listen_queue:
            self.trainer.index = 0
            self.status.config(text="Status: Ready")

    def skip(self):
        self.trainer.skip()

    def back(self):
        self.trainer.back()

    def reset(self):
        self.stop_listening()
        self.trainer.reset()
        self.status.config(text="Status: Ready")

    def targets(self):
        return self.trainer.need() if self.trainer.running else set()

    def upcoming(self):
        trainer = self.trainer
        if not trainer.running:
            return []
        last = trainer.bounds()[1]
        found = []
        for index in range(trainer.index, last + 1):
            need = trainer.need(index)
            if need:
                found.append(sorted(need))
            if len(found) == 9:
                break
        return found

    # ---------- main loop ----------
    def pump(self):
        trainer = self.trainer
        while self.midi.events:
            kind, note = self.midi.events.popleft()
            if kind == "on":
                self.held.add(note)
                trainer.press(note, self.held)
            else:
                self.held.discard(note)
                trainer.release(note)
        now = time.monotonic()
        self.run_listening(now)
        lights = self.cfg["enable_hw_lights"] and not self.audio.piano_send
        self.midi.light(self.targets() if lights else set())
        if now - self.last_port_check > 2:
            self.last_port_check = now
            self.check_ports()

        state = (trainer.index, len(trainer.steps), trainer.running, trainer.finished,
                 trainer.good, trainer.wrong, frozenset(self.targets()))
        if state != self.shown:
            self.shown = state
            total = len(trainer.steps)
            number = trainer.index + 1 if total and (trainer.running or self.listen_queue) else 0
            text = f"Step: {number} / {total}"
            if trainer.good or trainer.wrong:
                text += f"     Accuracy: {trainer.accuracy()}%     Wrong notes: {trainer.wrong}"
            self.progress.config(text=text)
            self.notes_label.config(text="  ".join(note_name(n) for n in sorted(self.targets())))
            if trainer.finished:
                self.status.config(text=f"Status: Finished! 🎉  {trainer.accuracy()}% accurate")
        if self.roblox.error:
            self.status.config(text=self.roblox.error[:70])
            self.roblox.error = ""

    def tick(self):
        try:
            self.pump()
        finally:
            self.timer = self.root.after(5, self.tick)

    def close(self):
        self.root.after_cancel(self.timer)
        self.roblox.connect(False)
        deadline = time.monotonic() + 1
        while self.roblox.queue.unfinished_tasks and time.monotonic() < deadline:
            time.sleep(0.01)
        self.audio.close()   # first, so it can reset the piano
        self.midi.close()
        try:
            write_config(CONFIG_FILE, self.cfg)
        except OSError:
            pass
        self.root.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    App(window)
    window.mainloop()