"""A compact port of the running-total race. All graphics are ASS paths and text."""
from pathlib import Path

from .edit import HEADER, event
from .frames import ff

# Men's World Cup finals, 1954 through 2022. Germany includes West Germany.
# https://www.rsssf.org/tablesw/worldcup.html
WINNERS = ("Germany Brazil Brazil England Brazil Germany Argentina Italy Argentina "
           "Germany Brazil France Brazil Italy Spain Germany France Argentina").split()
SOUND = Path(__file__).resolve().with_name("board.flac")


def states():
    order = sorted(set(WINNERS))
    counts = dict.fromkeys(order, 0)
    for year, winner in zip(range(1954, 2023, 4), WINNERS, strict=True):
        counts[winner] += 1
        # Insert AFTER existing ties. A team must pass a rival to take its row.
        order.remove(winner)
        at = next((i for i, t in enumerate(order) if counts[t] < counts[winner]), len(order))
        order.insert(at, winner)
        yield year, winner, order.copy(), counts.copy()


def board():
    # ponytail: 300 ms per final and a longer last hold fit a six-second fixture.
    # Retain moving rows, one token per win, the event header and the gold leader.
    ink, gold, chalk, mint = "193021", "1FC9FF", "F2FBFB", "B7E864"  # ASS BGR
    lines = [HEADER]
    before = sorted(set(WINNERS))
    for i, (year, winner, order, counts) in enumerate(states()):
        start, end = i * .3, (i+1) * .3 if i < len(WINNERS)-1 else 6

        def draw(x, y, size, color, text, old=None, layer=1):
            pos = rf"\pos({x},{y})" if old is None else rf"\move({x},{old},{x},{y},0,180)"
            style = rf"{{\an7{pos}\bord0\shad0\fs{size}\c&H{color}&}}"
            lines.append(event(start, end, style + text, layer))

        def box(x, y, w, h, color, old=None):
            draw(x, y, 1, color, rf"{{\p1}}m 0 0 l {w} 0 {w} {h} 0 {h}", old, 0)

        draw(72, 165, 46, mint, "MEN'S WORLD CUP    /    SINCE 1954")
        draw(68, 216, 92, chalk, "Who has the most?")
        box(72, 355, 878, 135, gold if i % 2 else mint)
        draw(96, 366, 101, ink, f"{year}   {winner.upper()}")
        box(72, 505, round(878 * (i + 1) / len(WINNERS)), 9, chalk)
        for row, team in enumerate(order):
            y, old = 559 + row*116, 559 + before.index(team)*116
            color = gold if counts[team] == counts[order[0]] else chalk
            if team == winner:
                box(72, y-5, 878, 95, "46542F", old-5)
            draw(92, y, 68, color, team, old)
            for k in range(counts[team]):
                box(448 + k*78, y+12, 60, 56, color, old+12)
            draw(866, y, 70, color, str(counts[team]), old)
        before = order
    return "".join(lines)


def make(folder, drawing=None):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "board.ass").write_text(drawing or board())
    ff("-f", "lavfi", "-i", "color=c=0x10251f:s=540x960:r=30:d=6", "-i", SOUND,
       "-vf", "ass=board.ass", "-c:v", "libx264", "-preset", "veryfast", "-threads", "2",
       "-c:a", "aac", "board.mp4", cwd=folder)
    return folder / "board.mp4"
