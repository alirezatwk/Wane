# wane

A terminal countdown timer that starts as a full circle and quietly wanes to nothing.
No digits ticking down — just a shape getting smaller until it's gone.

```
      ▄▄██████▄▄              ▄▄███                   ▄▄███                   ▄▄███
   ▄██████████████▄        ▄███████                ▄███████                ▄███████
  ██████████████████      █████████               █████████               █████████
 ████████████████████    ██████████              ██████████              ▀█████████
██████████████████████  ███████████             ███████████                  ▀▀████
██████████████████████  ████████████▄▄▄▄        ████████████                     ▀██
██████████████████████  █████████████████████▄  ███████████
 ████████████████████    ████████████████████    █████████
  ██████████████████      ██████████████████      ███████▀
   ▀██████████████▀        ▀██████████████▀        ▀█████
      ▀▀██████▀▀              ▀▀██████▀▀              ▀▀
```

The gap opens at twelve o'clock and sweeps round like a hand. You can tell at a
glance how much is left without reading anything, which is the whole point.

## Install

```sh
pipx install wane          # or: pip install --user wane
```

No dependencies beyond the standard library. Requires Python 3.9+ and a POSIX
terminal (Linux, macOS, BSD, WSL).

Straight from a checkout:

```sh
pip install -e .
```

## Use

```sh
wane                     # a twenty-five minute circle
wane 8m --bell           # eight minutes, then a beep
wane 1h30m -s ring       # an hour and a half, drawn as an arc
wane 45m -l draft        # labelled, for when several are open
wane 5m -x --exec 'mpv ~/chime.ogg'
```

Durations are read the way you'd write them: `90s`, `25m`, `1h30m`, `1h30`,
`25:00`, `1:30:00`, or a bare `25` for minutes.

### Keys

| Key | |
|---|---|
| `space` / `p` | pause or resume |
| `r` | back to a full circle |
| `+` / `-` | add or drop a minute |
| `d` | show or hide the time remaining |
| `s` | cycle through the styles |
| `q` / `esc` | quit |

The hints show themselves for a few seconds after any keypress, then get out of
the way.

### Styles

`-s wedge` (the default) empties the disc like a pie chart. `-s shrink` pulls the
whole circle inwards. `-s ring` does the same as `wedge` but hollow, which is
quieter in the corner of your eye.

### Options

```
-s, --style {wedge,shrink,ring}   how the circle empties
-t, --theme {dusk,ember,forest,mono}
-c, --color HEX                   one fixed colour instead of a theme
-l, --label TEXT                  a caption above the circle
-d, --digits                      also show the time remaining
    --direction {cw,ccw}          which way the edge sweeps
    --size F                      share of the window to fill (default 0.86)
    --aspect F                    widen the circle if your cells are narrow
    --bg HEX                      background to blend against
    --color-mode {auto,truecolor,256,none}
    --no-hints                    never show the key hints
    --fps N                       redraw ceiling (default 10)

-b, --bell                        ring the terminal bell when time is up
-n, --notify                      post a desktop notification
    --exec CMD                    run a shell command
-x, --exit-on-finish              exit instead of waiting to be dismissed
```

By default the timer waits on a slowly breathing ring once it's spent, so you
notice it even if you looked away. `r` starts it again; `q` closes it.

## How it draws a circle

Terminal cells are about twice as tall as they are wide, so a naive circle comes
out as an oval. `wane` splits every cell into two stacked pixels with `▀`, using
the foreground colour for the top half and the background colour for the bottom
one. Those pixels are close enough to square that a circle looks like a circle.

Edges are anti-aliased without super-sampling. Every boundary — the rim, the two
straight edges of the wedge, the inside of a ring — becomes an approximate signed
distance in pixels, and that distance becomes a coverage value blending the fill
towards the background. It costs one `sqrt` and one `atan2` per pixel and stays
smooth at sizes where the whole disc is forty pixels across.

To know what to blend *towards*, `wane` asks the terminal for its background
colour on startup (OSC 11) and falls back to a dark grey if it stays quiet. Empty
pixels are left genuinely transparent, so a translucent terminal still shows
through.

Frames are only recomposed when something would actually look different. A
two-hour timer moves its edge by a fraction of a pixel per second, so `wane`
quantises the remaining fraction to sub-pixel steps and skips the redraw
otherwise — it sends roughly one frame every few seconds and sits idle in
`select` in between.

`NO_COLOR` is honoured, and terminals without truecolour fall back to the 256
palette or to plain block characters.

## Development

```sh
python -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/python -m pytest
.venv/bin/python -m pytest -m "not slow"    # skip the pseudo-terminal runs
.venv/bin/python -m ruff check .
```

The suite includes end-to-end runs against a real pseudo-terminal, covering raw
mode, signals and the restore path — the parts most likely to leave a terminal in
a mess. They're marked `slow` because they have to wait on real time.

## Notes

POSIX only for now: it uses `termios`, `select` and `SIGWINCH` directly. A
Windows backend would slot in behind `wane/terminal.py`, but none is written, so
nothing here claims to work there.

## License

MIT
