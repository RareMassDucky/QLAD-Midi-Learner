# QLAD MIDI Key Light Learner

A portable Windows app, written in Python, for learning songs on a MIDI piano. It waits for you to play the right notes, lights up keys on supported keyboards, shows them on an on-screen visualizer, and can pass your playing into Roblox through base-12 numpad sequences.

## Features

### Practice
- **Wait-for-you mode**: the song moves on only when you play the correct notes.
- **Hand selection**: practice the right hand, left hand or both, with an adjustable split note.
- **Accompaniment**: the computer can play the other hand for you.
- **Loops**: repeat any range of steps.
- **Listen mode**: hear the song first, at 25% to 200% speed.
- **Skip and back**: move through the song one step at a time.
- **Accuracy tracking**: see your accuracy and wrong note count as you play.

### Visualizer and Key Lights
- **88-key visualizer** with note trails and a preview of upcoming notes.
- **Custom colors** for target keys, pressed keys and trails.
- **Hardware key lights** for light-up keyboards (paused while sound goes to the piano).

### Sound and Tuning
- **PC speakers or piano**: play through the Windows synth or your piano's own voices.
- **15 PC instruments and 10 piano voices** (piano voices follow the Yamaha CLP-525 MIDI reference).
- **Tuning presets**: Equal, Just (C major), Pythagorean, Meantone, Werckmeister III, Creepy, Honky-tonk and Warped tape.
- **Fine control**: per-note tuning, A4 pitch, transpose, octave, second detuned string, wobble, reverb and chorus.
- **Playing response**: volume, weight scaling, delay and pedal support.

### Roblox MIDI Connect
- Sends notes, velocity and the sustain pedal (CC 64) as numpad sequences.
- Option to type only while Roblox is the focused window.

### Comfort
- System, dark and light themes.
- Always-on-top options for each window.
- Reconnects by itself when you unplug the piano and plug it back in.
- Remembers your settings and last MIDI file.

## Setup & Usage
1. Download the latest version from the **Releases** section on GitHub.
2. Launch `QLAD_Midi_Learner_v2.exe`.
3. Open the **≡ Options Panel** and select your MIDI input and output ports.
4. Click **Browse MIDI File** and load a `.mid` or `.midi` file.
5. Press **START** and play the highlighted notes.

| Key | Action |
| --- | --- |
| `Enter` | Start |
| `Space` | Skip step |
| `Left arrow` | Go back a step |

Settings are saved to `settings.ini`, next to the program.

## Running from Source

You need Windows and Python 3.12.

```bash
py -3.12 -m pip install mido python-rtmidi pydirectinput
py -3.12 src/midi_learner_v2.py
```

To build the `.exe` yourself:

```bash
py -3.12 -m pip install pyinstaller
build_v2.bat
```

The result is placed in `dist/v2/`.

## Why I Made This

I wanted a software that would allow me to practice playing the piano and do much more with it, but I couldn't find any free, open-source programs that did exactly what I wanted. Instead of settling, I decided to build my own from scratch. 

To make it as versatile as possible, I implemented as many tools and deep configuration options as I could think of. This gives you absolute control over how your instrument interacts with both the visualizer and external applications like Roblox, keeping everything fully customizable and portable.
