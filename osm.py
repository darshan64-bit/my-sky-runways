#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Builds the list in osm/: runways whose exact ends OurAirports does not have, or has wrong, taken from OpenStreetMap.

A runway of OpenStreetMap is only used if it is the only one near the airport that points the right way and is as long as
OurAirports says. So nothing is guessed: what does not fit is left out. The files have the same columns as those in runways/.
It stops without changing anything if a source looks wrong or does not answer.

    python3 osm.py [ways.json]      the runways of OpenStreetMap are asked for when no file is given, about 70 questions in 10 minutes
"""
import csv
import io
import json
import math
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

import update

AIRPORTS = update.SOURCE.replace("runways.csv", "airports.csv")
SERVERS = ("https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter")
FOLDER = Path(__file__).resolve().parent / "osm"
STEP = 30                   # degrees asked for at once
NOT_RUNWAY = {"blast_pad", "stopway", "overrun", "clearway", "closed", "abandoned", "disused"}
AT_LEAST_WAYS = 25_000      # runways in OpenStreetMap
AT_LEAST_KEPT = 0.9         # of the list before


def get(address, data=None, most=60_000_000, wait=60):
    request = urllib.request.Request(address, data=data, headers={"User-Agent": "my-sky-runways (weekly list, github.com/darshan64-bit/my-sky-runways)"})
    with urllib.request.urlopen(request, timeout=wait) as reply:
        answer = reply.read(most + 1)
    if len(answer) > most:
        raise SystemExit("The download is far too big")
    return answer


def ask(south, west):
    """All runways of OpenStreetMap in one part of the world."""
    question = f"[out:json][timeout:170];way[aeroway=runway]({south},{west},{south + STEP},{west + STEP});out tags geom;"
    for turn in range(6):
        try:
            answer = json.loads(get(SERVERS[turn % len(SERVERS)], urllib.parse.urlencode({"data": question}).encode(), wait=200))
            if "remark" not in answer:      # a remark means: not complete
                return answer["elements"]
        except (OSError, ValueError) as error:
            print("again:", south, west, str(error)[:80], file=sys.stderr)
        time.sleep(20 * (turn + 1))
    raise SystemExit("Not updated: OpenStreetMap does not answer")


def world():
    ways = {}
    for south in range(-90, 90, STEP):
        for west in range(-180, 180, STEP):
            ways.update((way["id"], way) for way in ask(south, west))
            time.sleep(4)
    return list(ways.values())


def metres(p, q):
    return update.metres([None, *p], [None, *q])


def bearing(p, q):
    """The direction from p to q, 0 to 360, from true north."""
    return math.degrees(math.atan2(((q[1] - p[1] + 180) % 360 - 180) * math.cos(math.radians((p[0] + q[0]) / 2)), q[0] - p[0])) % 360


def apart(one, other, turn=360):
    """The angle between two directions. With turn=180 forwards and backwards are the same."""
    angle = abs(one - other) % turn
    return min(angle, turn - angle)


def cell(p):
    return round(p[0] / .1), round(p[1] / .1)


def straight(ways):
    """Runways as (end, end, names). Pieces that touch and point the same way become one."""
    lines = []
    for way in ways:
        tags, points = way.get("tags", {}), [(point["lat"], point["lon"]) for point in way.get("geometry") or () if point]
        if len(points) < 2 or points[0] == points[-1] or tags.get("area") == "yes" or tags.get("runway") in NOT_RUNWAY:
            continue
        a, b = points[0], points[-1]
        if metres(a, b) < .998 * sum(metres(p, q) for p, q in zip(points, points[1:])):
            continue
        lines.append((a, b, {name.strip().upper() for name in tags.get("ref", "").replace("-", "/").split("/") if name.strip()}))
    touching = defaultdict(list)
    for n, line in enumerate(lines):
        for end in line[:2]:
            touching[round(end[0], 3), round(end[1], 3)].append(n)
    done, whole = set(), []
    for n in range(len(lines)):
        if n in done:
            continue
        done.add(n)
        a, b, names = lines[n]
        grown = True
        while grown:
            grown = False
            for end in (a, b):
                close = {m for y in (-1, 0, 1) for x in (-1, 0, 1) for m in touching.get((round(round(end[0], 3) + y / 1000, 3), round(round(end[1], 3) + x / 1000, 3)), ())} - done
                for m in close:
                    c, d, more = lines[m]
                    if min(metres(end, c), metres(end, d)) < 5 and apart(bearing(a, b), bearing(c, d), 180) < 2:
                        a, b = max(((p, q) for p in (a, b, c, d) for q in (a, b, c, d)), key=lambda pair: metres(*pair))
                        names, grown = names | more, True
                        done.add(m)
                        break
                if grown:
                    break
        whole.append((a, b, names))
    return whole


def fits(real, length):
    """Stricter than for the other list: here a second source has to agree."""
    return abs(real - length * .3048) <= 30 + real * .05


def build(runways, airports, ways):
    """The new files as name -> text, how many runways are in them, and why others are not."""
    places = {row["ident"].strip().upper(): (update.number(row["latitude_deg"], -90, 90), update.number(row["longitude_deg"], -180, 180))
              for row in csv.DictReader(io.StringIO(airports)) if row["type"] not in ("closed", "heliport", "balloonport")}
    lines, near = straight(ways), defaultdict(list)
    for n, (a, b, _) in enumerate(lines):
        near[cell(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))].append(n)

    found, why = {}, Counter()
    for row in csv.DictReader(io.StringIO(runways)):
        airport, length = (row["airport_ident"] or "").strip().upper(), update.number(row["length_ft"], 200, 25_000)
        kind, place = update.surface(row["surface"]), places.get(airport)
        if row["closed"] == "1" or not update.AIRPORT.fullmatch(airport) or kind == "water" or not place or None in place:
            continue
        a, b = update.end(row, "le"), update.end(row, "he")
        if a and b:
            shifts = sum((one[4] or 0) * .3048 for one in (a, b))
            if not length or any(update.fits(real, length) for real in (update.metres(a, b), update.metres(a, b) + shifts)):
                continue            # the other list has it
        names = [update.NAME.fullmatch((row[side + "_ident"] or "").strip().upper()) for side in ("le", "he")]
        names = [name[0].zfill(len(name[0]) + (len(name[0]) < 3 and name[0][:1].isdigit() and not name[0][1:2].isdigit())) if name else "" for name in names]
        if not length or not all(name[:2].isdigit() for name in names):
            why["no length or no number"] += 1
            continue
        if apart(int(names[0][:2]) * 10, int(names[1][:2]) * 10) < 160:
            why["numbers that do not belong together"] += 1
            continue
        y, x = cell(place)
        fitting = []
        for n in (n for dy in (-1, 0, 1) for dx in (-1, 0, 1) for n in near.get((y + dy, x + dx), ())):
            p, q, called = lines[n]
            middle = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
            if metres(place, middle) > 3500 or not fits(metres(p, q), length):
                continue
            turned = apart(bearing(q, p), int(names[0][:2]) * 10) < apart(bearing(p, q), int(names[0][:2]) * 10)
            if turned:
                p, q = q, p
            if apart(bearing(p, q), int(names[0][:2]) * 10) > 30:
                continue
            fitting.append((n, p, q, {name.zfill(len(name) + (len(name) < 3 and not name[1:2].isdigit())) for name in called}))
        same = [one for one in fitting if one[3] == set(names)]
        # Named differently there, or one of several alike: then nobody can be sure.
        fitting = same or [one for one in fitting if not one[3]]
        if len(fitting) != 1:
            why["several alike" if fitting else "nothing that fits"] += 1
            continue
        found.setdefault(fitting[0][0], []).append((airport, names, fitting[0], length, row, kind))

    fields, total = {}, 0
    for users in found.values():
        if len(users) != 1:
            why["claimed twice"] += len(users)
            continue
        airport, names, (_, p, q, _), length, row, kind = users[0]
        real = metres(p, q)
        values = [airport, round(real / .3048), update.number(row["width_ft"], 10, 1000), kind, int(row["lighted"] == "1"), 1]
        for name, end, side in ((names[0], p, "le"), (names[1], q, "he")):
            shift = update.number(row[side + "_displaced_threshold_ft"], 1, real * 1.5)
            values += [name, f"{end[0]:.6f}".rstrip("0").rstrip("."), f"{end[1]:.6f}".rstrip("0").rstrip("."), update.number(row[side + "_elevation_ft"], -1500, 16000), shift]
        fields.setdefault(update.field((p[0] + q[0]) / 2, p[1]), []).append(",".join("" if value is None else f"{value:.0f}" if isinstance(value, float) else str(value) for value in values))
        total += 1
    return {name + ".csv": "\n".join([update.HEADER, *sorted(rows)]) + "\n" for name, rows in fields.items()}, total, why


def main():
    ways = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")) if len(sys.argv) > 1 else world()
    if len(ways) < AT_LEAST_WAYS:
        raise SystemExit(f"Not updated: only {len(ways)} runways in the answer of OpenStreetMap")
    files, total, why = build(update.download(), get(AIRPORTS).decode("utf-8"), ways)
    before = {path.name: path for path in FOLDER.glob("*.csv")}
    count = sum(path.read_text(encoding="ascii").count("\n") - 1 for path in before.values())
    if total < max(100, count * AT_LEAST_KEPT):
        raise SystemExit(f"Not updated: only {total} runways (before: {count})")
    FOLDER.mkdir(exist_ok=True)
    for name, text in files.items():
        (FOLDER / name).write_text(text, encoding="ascii", newline="\n")
    for name in before.keys() - files.keys():
        before[name].unlink()
    print(f"{total:,} runways from OpenStreetMap")
    print("Left out:", ", ".join(f"{number:,} {reason}" for reason, number in why.most_common()), file=sys.stderr)


if __name__ == "__main__":
    main()
