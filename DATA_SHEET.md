# Data sheet

## What it is

| | |
|---|---|
| Name | LoD2 buildings with inferred openings, Munich, block 690_5334 |
| Extent | E 690000-692000, N 5334000-5336000 (EPSG:25832), the old town and what surrounds it |
| Buildings | 5,497, every one of the survey's file whose middle lies in the block |
| Openings | 316,542: 311,046 windows, 5,496 doors, by rule, confidence 0.3 |
| Wall colours | 622 buildings, read from photos |
| OpenStreetMap layer | 1,597 of these buildings again: 4,983 shop fronts beside a shop of the map, 922 mouths of passages |
| Format | CityJSON 2.0, one closed `Solid` a building, `lod` "2" |

## How it was made

1. Bodies, storeys, roof kinds and functions come from the survey's LoD2 and are not changed.
2. A building gets a class from its function, storeys, eave and roof (`openings_class`): house, mid, old, late, office, civic, church, shed, open (a roof on posts).
3. Rows of windows hang from the eave, columns keep a pitch, both by class. Houses that touch and are equally high share one look.
4. Doors stand on the longest free wall on a street, by the survey's land use; the terrain (DGM1) gives their foot.
5. A wall to a neighbour stays blank as high as the neighbour stands before it.
6. Shop fronts in the base layer stand only where the survey calls the building a business house. Those beside a shop of OpenStreetMap, and passages
   through houses, are in the layer of their own.

Bridges, and roofs on posts, keep their bodies and have no openings.

## Fields of an opening

| Field | Values |
|---|---|
| `type` | `Window`, `Door`; `ClosureSurface` for the mouth of a passage |
| `kind` | `casement1`, `casement2`, `casement3` (leaves), `cross` (tall, with a transom), `office`, `cellar`, `french` (down to the floor), `stair`, `church`, `shop`; `door`, `door_tall`, `garage`; `passage` |
| `storey` | row from the lowest, 0 first; -1 in the cellar |
| `source` | `rule`; `photo`; `rule, beside a shop of OpenStreetMap`; `OpenStreetMap, height by rule`; `OpenStreetMap, height read from a photo` |
| `confidence` | 0.3 for what a rule places; for `photo` that of the reading; 0.7 for a passage, whose place the map names |
| `osm` | in the OpenStreetMap layer, the elements an opening comes from |

The confidence is a label for the kind of source, not a measured probability. An opening read from a photo has no `storey`.

A building with a colour has `wall_colour` (sRGB), `wall_colour_source` (`photo`) and `wall_colour_confidence`: the share of the wall seen in the photos
that has this tone.

## How right it is

A drawn window counts as right if the middle of a real one is within 0.6 m on the wall. Shares are means over walls. "By chance" is the share of places
among the windows of a wall that would count as right, wherever a window were put.

| Measured on | Walls | Real / drawn windows | Real ones found | Drawn ones right | Right by chance |
|---|---|---|---|---|---|
| a hundred fronts elsewhere in Munich | 100 | 1,760 / 1,681 | 47 % | 49 % | 15 % |
| TUM2TWIN, walls in this block | 80 | 667 / 688 | 10 % | 12 % | 18 % |
| TUM2TWIN, class `civic` (schools, institutes, authorities), 11 houses | 71 | 529 / 579 | 11 % | 13 % | 17 % |
| TUM2TWIN, class `mid`, 4 houses | 9 | 138 / 109 | 4 % | 6 % | 25 % |

What this means:

- **The rule works on the kind of house it was set on and nowhere else that was measured.** The hundred fronts are post-war walk-ups elsewhere in Munich,
  read from photos. The rules were set on these same fronts, so even that figure is not an independent one. The photos and the readings are
  not part of this release.
- [TUM2TWIN](https://tum2t.win) (CC BY 4.0) models the windows of the TUM campus one by one; no rule was set on it. Its buildings are older or larger, with
  taller windows closer together. The rule fails there: its rows fall between the real ones, which is worse than chance. The number of windows it gets
  about right in sum, not wall by wall: the median wall is off by 33 %.
- The old town itself, most of this block, was never measured, nor were doors.

### Where the numbers of the rules come from

For the class `mid` they were measured on the hundred fronts; for all other classes they are assumptions. The same medians, taken again by one program from
the windows of the hundred fronts and of the four houses of class `mid` in TUM2TWIN:

| Metres | Used | Hundred fronts | TUM2TWIN |
|---|---|---|---|
| sill of the top row under the eave | 2.35 | 2.47 | 3.31 |
| storey height | 2.90 | 2.91 | 3.21 |
| eave height that is no storey | 1.60 | 1.77 | 1.45 |
| from window to window | 3.30 | 3.05 | 1.99 |
| length of wall for a column | 3.40 | 3.52 | 2.45 |
| from the end of the wall to the first window | 1.60 | 2.05 | 1.85 |
| window width, quartiles | 1.05 to 1.35 | 1.09 to 1.84 | 0.98 to 1.10 |
| window height, quartiles | 1.30 to 1.60 | 1.40 to 1.68 | 1.67 to 2.25 |

They are different houses. On the campus the windows are taller, stand closer together and begin 0.8 m lower under the eave. With the TUM2TWIN
numbers the share of right windows rises from 6 % to 40 % on those four houses, from which they were taken, and falls from 51 % to 7 % on the
walk-ups. Four houses are too few to set a class by, so the numbers of the hundred fronts stay. What this shows: the class `mid` holds two kinds of houses, and
this data is weak on the older one.

## Are the bodies valid?

| Layer | Bodies | Valid by [val3dity](https://github.com/tudelft3d/val3dity) | The same bodies without openings | Made wrong by openings | CityJSON schema ([cjval](https://github.com/cityjson/cjval)) |
|---|---|---|---|---|---|
| base | 5,497 | 5,442 | 5,443 | 12 | valid |
| osm | 1,597 | 1,567 | 1,565 | 3 | valid |

val3dity 2.7.0, standard tolerances. Bodies that are wrong without openings too came so from the survey. `validation/validation.json` names every one with its error codes.

## What is missing or wrong

- Whether a certain window exists: do not use this data to count the windows of a house, to compute its daylight or heat, or to judge it in any way.
- Landmarks. Churches, the Residenz or the town halls get the same rules as any other house and do not look like themselves.
- Balconies, dormers, cornices, textures, the inside of passages, and the colours of all other walls and of the roofs.
- Openings in roofs.
- Neighbours beyond the edge of the block are known only where the survey's file has them; a wall to such a neighbour can have windows.

## Photos

Photos gave results to this data; the photos are not part of it. `data/photo/readings.json` and `data/osm/passages.json` have every single result:

- The plaster colour of 622 buildings: the commonest tone of the upper wall, set against the white window frames in the same light. Walls that came out
  violet or bluer than any plaster, as under a cloudy sky, were moved towards grey. The colours were looked over by eye and never compared with a paint chart.
- The height of 32 passages, of some also arch and width, good to about 0.2 m: 58 mouths in the OpenStreetMap layer.
- No opening of this block was read from a photo.

Averages from such photos are in the rules too: the numbers of the class `mid` above, and the usual width and height of passages in `gateways.yaml`. The
program reads only the files that `data/build.json` names.

## Sources

| Source | Provider | Licence | Used for |
|---|---|---|---|
| LoD2 building models | Bayerische Vermessungsverwaltung | CC BY 4.0 | bodies, functions, storeys |
| DGM1 terrain model | Bayerische Vermessungsverwaltung | CC BY 4.0 | foot of doors |
| ALKIS Tatsächliche Nutzung | Bayerische Vermessungsverwaltung | CC BY 4.0 | which walls stand on a street |
| OpenStreetMap (Geofabrik extract Oberbayern) | OpenStreetMap contributors | ODbL 1.0 | shops, passages (layer of its own) |
| TUM2TWIN, Wysocki et al. (2025), arXiv:2505.07396 | Technical University of Munich and partners | CC BY 4.0 | measuring only |
