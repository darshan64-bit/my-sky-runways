# My Sky runway list

Both ends of the runways of the world, with their exact place, in small files.

The list is made for small computers and web pages. It is cut into fields of 2 x 2 degrees, so a program only
fetches the few kilobytes around one place and does not have to save anything.

## How to use it

Round latitude and longitude down to an even number: that is the south-west corner of the field, and the name of
the file. Munich is at 48.35, 11.79, so its runways are in `runways/N48E010.csv`:

https://raw.githubusercontent.com/darshan64-bit/my-sky-runways/main/runways/N48E010.csv

| Column | What it is |
|---|---|
| `airport` | The code of the airport, usually the ICAO code |
| `length_ft`, `width_ft` | Length between the two ends, and width, in feet |
| `surface` | `hard`, `soft` (grass, gravel, earth), `water`, or empty when it is not known |
| `lights` | 1 if the runway has lights, 0 if not or not known |
| `fits` | 1 if the two ends are as far apart as the source says the runway is long. If it is 0, one of the two is out of date |
| `a_name`, `b_name` | What is painted at this end, like `08L` |
| `a_lat`, `a_lon`, `b_lat`, `b_lon` | The place of this end |
| `a_height_ft`, `b_height_ft` | Height above the sea |
| `a_shift_ft`, `b_shift_ft` | How far the landing zone begins behind this end. Empty when it begins at the end |

- If there is no such file, no runway is known there.
- A runway is in the file of its middle, so look into the next field too when you are close to its edge.
- The files change once a week, so please keep an answer for a day instead of asking again.

## Where it comes from

The data is from [OurAirports](https://ourairports.com/data/). Every Monday, GitHub runs [update.py](update.py). It
takes the newest version and keeps only open runways with two exact ends. Many small airfields have no exact ends
there, so they are missing in `runways/`.

For some of these, [`osm/`](osm) has the ends from [OpenStreetMap](https://www.openstreetmap.org/copyright), in files with the
same names and columns. [osm.py](osm.py) takes them only if length and direction agree with OurAirports. That folder has its
own licence.

Is something wrong or missing? Please correct it at OurAirports. The correction then arrives here by itself.

**Do not use this list for navigation or safety.**

## Licence

- **The list in `runways/`:** public domain, like the original ([CC0 1.0](LICENSE)). It comes without any guarantee.
- **The list in `osm/`:** © OpenStreetMap contributors, [ODbL 1.0](osm/LICENSE). It comes without any guarantee.
- **The scripts and the workflow:** [MIT](https://opensource.org/license/mit), Copyright (c) 2026 darshan64-bit

Made for [My Sky](https://github.com/darshan64-bit/my-sky), a website for your own ADS-B receiver.
