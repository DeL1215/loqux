"""The portrait `loqux run` and `loqux chat` show when they start."""
from __future__ import annotations

import os
import shutil
from typing import TextIO

from . import __version__

# One character per cell, from dark to light: A-G is the crest, 1-7 the helmet, a-g the marble.
_PORTRAIT = """\
              EEEEDEDEEEE
          EDDDCEDCFDDCCCDDCD
       EEDDDEFFFEFEFECAAAAAB
     EDCDEDEFFEEEEEEAAA
   CEEDEDEE55667766421   556
  CEEEED5566656677777777766663
  EDDE466766434576656664665544
 EEDE47544454545667654dcccbbab2
CEEE5445455666654dddededbceefc1
CEE3435457333cddddcbcbcdedcfdcd
DE435436663decdecccdeggffggeda
EF2434454aaaaaabdggfdccbaaded
DF1334443eabcccdffggggdccegb
CF11233344aacdggfeefffgffgga
DD11112411bdcdfffffefffedce
   123311afggbbcdeeeeddecb
   32   adfggfbaabcefgebb
    babbbefggggdabbbcddd
   dcbbaddefgggfeaba
    bcbceddfggffcbabb
     befffddgfedefdaabd
      fggggdffdeggffefgf
        fgggggfggggggfe
           efffffffe"""
_INK = ".:+xoO@"   # what is printed for each of the seven tones
_TONES = {
    "ABCDEFG": ((11, 26, 74), (21, 48, 138), (36, 80, 204), (63, 116, 255), (111, 155, 255), (165, 194, 255), (226, 235, 255)),
    "1234567": ((13, 19, 31), (24, 35, 58), (38, 56, 87), (59, 82, 120), (91, 117, 153), (143, 165, 192), (211, 222, 234)),
    "abcdefg": ((28, 34, 43), (58, 68, 82), (102, 115, 133), (151, 164, 181), (195, 205, 217), (230, 235, 242), (255, 255, 255)),
}
_CELLS = {cell: (ink, rgb) for cells, colors in _TONES.items() for cell, ink, rgb in zip(cells, _INK, colors, strict=True)}
_SLOGAN = "The fast way to build voice agents"
_SLOGAN_COLOR = (111, 155, 255)
_RESET = "\033[0m"


def _code(kind: int, rgb: tuple[int, ...], truecolor: bool) -> str:
    """The escape code for a text (38) or background (48) color; the nearest of 256 colors without truecolor."""
    if truecolor:
        return "\033[{};2;{};{};{}m".format(kind, *rgb)
    if max(rgb) - min(rgb) < 32:   # grays have a finer scale of their own
        return f"\033[{kind};5;{232 + min(23, sum(rgb) // 3 // 10)}m"
    r, g, b = (0 if v < 48 else 1 if v < 115 else (v - 35) // 40 for v in rgb)
    return f"\033[{kind};5;{16 + 36 * r + 6 * g + b}m"


def _paint(cell: str, color: bool, truecolor: bool) -> str:
    if cell == " ":
        return (_RESET if color else "") + " "
    ink, rgb = _CELLS[cell]
    if not color:
        return ink
    shade = _code(48, tuple(int(v * 0.42) for v in rgb), True) if truecolor else ""   # 256 colors are too few for it
    return _code(38, rgb, truecolor) + shade + ink


def show_banner(out: TextIO) -> None:
    """Print the portrait, unless the output is not a terminal or is too narrow. NO_COLOR turns the colors off."""
    rows = _PORTRAIT.splitlines()
    width = max(map(len, rows))
    needed = width + len(_SLOGAN) + 6   # 6: the spaces around the portrait
    if not out.isatty() or os.environ.get("TERM") == "dumb" or shutil.get_terminal_size().columns < needed:
        return
    color = not os.environ.get("NO_COLOR")
    truecolor = os.name == "nt" or os.environ.get("COLORTERM") in ("truecolor", "24bit")
    if color and os.name == "nt":
        os.system("")   # makes older Windows consoles understand color codes
    middle = len(rows) // 2
    slogan = f"{_code(38, _SLOGAN_COLOR, truecolor)}{_SLOGAN}{_RESET}" if color else _SLOGAN
    text = {middle - 1: f"Loqux {__version__}", middle: slogan}
    print(file=out)
    for i, row in enumerate(rows):
        line = "".join(_paint(cell, color, truecolor) for cell in row.ljust(width)) + (_RESET if color else "")
        print(f"  {line}    {text.get(i, '')}".rstrip(), file=out)
    print(file=out)
