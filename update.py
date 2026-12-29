#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Builds the list in runways/ from the newest runway list of OurAirports.

One small file for each field of 2 x 2 degrees of the world, with the exact place of both ends of every runway.
It stops without changing anything if the source looks wrong. Needs only Python itself, and little memory.

    python3 update.py [runways.csv]      the file is downloaded when none is given
"""
import csv
import io
import math
import re
import sys
import urllib.request
from pathlib import Path

SOURCE = "https://davidmegginson.github.io/ourairports-data/runways.csv"
FOLDER = Path(__file__).resolve().parent / "runways"
ENDS = ("name", "lat", "lon", "height_ft", "shift_ft")
HEADER = ",".join(["airport", "length_ft", "width_ft", "surface", "lights", "fits", *("a_" + one for one in ENDS), *("b_" + one for one in ENDS)])
FIELD = 2           # degrees

AIRPORT = re.compile(r"[A-Z0-9-]{2,10}")
NAME = re.compile(r"(0?[1-9]|[12]\d|3[0-6])[LRCSGTUW]?|N|S|E|W|N[EW]|S[EW]|[NS]{2}[EW]|[EW][NS][EW]")
HARD = re.compile(r"ASP|CON|BIT|PEM|TAR|PAV|MAC|BRI|HARD|^(COP|PER|CTE|MET)")
WATER = re.compile(r"WAT")

MAX_DOWNLOAD = 20_000_000
AT_LEAST = 10_000           # runways in a complete list
AT_LEAST_KEPT = 0.97        # of the runways in the list before


def download():
    """The source as text."""
    request = urllib.request.Request(SOURCE, headers={"User-Agent": "my-sky-runways"})
    with urllib.request.urlopen(request, timeout=60) as reply:
        data = reply.read(MAX_DOWNLOAD + 1)
    if len(data) > MAX_DOWNLOAD:
        raise SystemExit("The download is far too big")
    return data.decode("utf-8")


def number(text, least, most):
    """A number between these two, or None."""
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return value if least <= value <= most else None


def surface(text):
    """hard, soft or water. Empty when it is not known."""
    text = (text or "").strip().upper()
    if WATER.search(text):
        return "water"
    if HARD.search(text):
        return "hard"
    return "soft" if text and not text.startswith("UNK") else ""


def end(row, side):
    """One end of a runway: its name, its place, its height above the sea, and how far the landing zone is moved in."""
    name = (row[side + "_ident"] or "").strip().upper()
    lat, lon = number(row[side + "_latitude_deg"], -90, 90), number(row[side + "_longitude_deg"], -180, 180)
    if lat is None or lon is None or not lat and not lon:
        return None
    height = number(row[side + "_elevation_ft"], -1500, 16000)
    shift = number(row[side + "_displaced_threshold_ft"], 1, 8000)
    return [name.zfill(len(name) + (len(name) < 3 and name[:1].isdigit() and not name[1:2].isdigit())) if NAME.fullmatch(name) else "", lat, lon, height, shift]


def metres(a, b):
    """How far it is from one end to the other. Exact enough for a few kilometres."""
    east = ((b[2] - a[2] + 180) % 360 - 180) * 111_320 * math.cos(math.radians((a[1] + b[1]) / 2))
    return math.hypot(east, (b[1] - a[1]) * 110_900)


def fits(real, length):
    """Whether two ends so far apart can belong to a runway of this length, given in feet."""
    return abs(real - length * .3048) <= 60 + real * .12


def beyond(a, b, share):
    """A place on the line from b to a, this share of it further out than a."""
    return [a[1] + (a[1] - b[1]) * share, a[2] + (a[2] - b[2]) * share]


def field(lat, lon):
    """The name of the file: the south-west corner of the field, like N48E010."""
    south, west = (math.floor(min(value, top) / FIELD) * FIELD for value, top in ((lat, 89.9), (lon, 179.9)))
    return f"{'S' if south < 0 else 'N'}{abs(south):02}{'W' if west < 0 else 'E'}{abs(west):03}"


def build(text):
    """The new files as name -> text, and how many runways are in them and were left out."""
    fields, total, left = {}, 0, {"closed": 0, "no exact ends": 0, "impossible ends": 0}
    for row in csv.DictReader(io.StringIO(text)):
        airport = (row["airport_ident"] or "").strip().upper()
        if row["closed"] == "1" or not AIRPORT.fullmatch(airport):
            left["closed"] += 1
            continue
        a, b = end(row, "le"), end(row, "he")
        if not a or not b:
            left["no exact ends"] += 1
            continue
        real, length, width = metres(a, b), number(row["length_ft"], 200, 25_000), number(row["width_ft"], 10, 1000)
        if not 60 < real < 8000:
            left["impossible ends"] += 1
            continue
        if any(one[4] and one[4] * .3048 > real * .5 for one in (a, b)):
            a[4] = b[4] = None
        # For some airports the places are those of the landing zones, not of the ends. Then the length only fits together with both shifts.
        shifts = [(one[4] or 0) * .3048 for one in (a, b)]
        if length and not fits(real, length) and sum(shifts) and fits(real + sum(shifts), length):
            a[1:3], b[1:3] = beyond(a, b, shifts[0] / real), beyond(b, a, shifts[1] / real)
            real = metres(a, b)
        values = [airport, round(real / .3048), width, surface(row["surface"]), int(row["lighted"] == "1"), int(not length or fits(real, length))]
        for name, lat, lon, height, shift in (a, b):
            values += [name, f"{lat:.6f}".rstrip("0").rstrip("."), f"{lon:.6f}".rstrip("0").rstrip("."), height, shift]
        line = ",".join("" if value is None else f"{value:.0f}" if isinstance(value, float) else str(value) for value in values)
        fields.setdefault(field((a[1] + b[1]) / 2, a[2]), []).append(line)
        total += 1
    return {name + ".csv": "\n".join([HEADER, *sorted(lines)]) + "\n" for name, lines in fields.items()}, total, left


def main():
    text = Path(sys.argv[1]).read_text(encoding="utf-8") if len(sys.argv) > 1 else download()
    files, total, left = build(text)

    before = {path.name: path.read_text(encoding="ascii") for path in FOLDER.glob("*.csv")}
    count = sum(text.count("\n") - 1 for text in before.values())
    if total < max(AT_LEAST, count * AT_LEAST_KEPT):
        raise SystemExit(f"Not updated: only {total} runways (before: {count})")

    FOLDER.mkdir(exist_ok=True)
    changed = 0
    for name, text in files.items():
        old = before.pop(name, "")
        if text != old:
            changed += len(set(text.splitlines()) - set(old.splitlines()) - {HEADER})
            (FOLDER / name).write_text(text, encoding="ascii", newline="\n")
    for name in before:
        (FOLDER / name).unlink()
    print(f"{total:,} runways, {changed:,} new or changed")
    print("Left out:", ", ".join(f"{number:,} {why}" for why, number in left.items()), file=sys.stderr)


if __name__ == "__main__":
    main()
