# RobotTwin Lab | 机器人数字孪生实验室

**An evidence-aware, local-first portfolio project for industrial site surveys, geometry review, and synthetic robot fleet simulation.**

RobotTwin Lab is Qiliang Yu's ongoing industrial digital-twin portfolio extension of Jingyao Zhou’s original Munich LoD2 inference project (preserved below). The indoor survey and robot workflow modules are separate contributions; they do not depend on inferred city façades. The extension includes a reproducible local media inventory, synthetic 3D layout/door examples, ordered robot-event review and a self-contained HTML builder with keyboard controls. It now also includes selected DXF door-span transforms, route-event evidence comparison, COLMAP text-model and ASCII PLY quality reports, and independent scale/holdout checks. These are review adapters, not full 3D reconstruction or a clearance decision.

- [Offline history replay v0.6 — open offline](site-survey/fleet/replay.html): local JSON/CSV histories, manual map transform, timestamped positions and stale/offline states.
- [Fleet simulator v0.5 — open offline](site-survey/fleet/index.html): synthetic multi-AGV playback, shared-resource reservation, queue/overlap analysis, and JSON export.
- [Quick start and field workflow](site-survey/README.md)
- [Synthetic example HTML (download and open)](site-survey/examples/demo.html)
- [Prioritized open-source integration roadmap](site-survey/INTEGRATIONS.md)
- [Original upstream repository](https://github.com/jingyaoGithub/munich-lod2-openings)

```bash
python site-survey/survey.py build site-survey/examples/demo.json --out survey-demo.html
python -m unittest discover -s site-survey/tests
node --test site-survey/fleet/test-fleet.cjs
```

本 Fork 保留原作者项目、署名和原有数据授权；RobotTwin Lab 是俞麒亮持续迭代的工业数字孪生作品集扩展，不是对上游代码的原创声明。现新增虚构多车场景、资源时间调度及可解释的队列分析。当前公开示例使用虚构布局及路线；照片/视频重建、点云对齐、CAD 解析与真实传感器模拟的完整集成尚在路线图阶段。所有真实客户数据应保存在授权的本地工作空间，不提交公开仓库。

**Important:** this is a review prototype, not approved robot navigation, a calibrated survey, actual sensor data or a safety system. The upstream dataset and code retain their [original licenses](LICENSE.md); the independent extension is [MIT](site-survey/LICENSE).

---
# LoD2 buildings with inferred openings: Munich, old town

5,497 buildings on 2 x 2 km of the centre of Munich as CityJSON. The bodies are those of the Bavarian survey (LoD2). Their
316,542 windows and doors are **placed by rule, not observed**.

They make a street look inhabited; they do not say where a window is. On post-war walk-ups elsewhere in Munich 49 % of the drawn windows
stand where a real one does. On the buildings of the TUM campus that lie in this block it is 12 %, where chance alone would give 18 %. The
houses of the old town were never measured.

![The Marienplatz from the sample file](img/preview.png)

So this is LoD2 with inferred openings, not LoD3: every opening says so in its `source` and `confidence`. 622 buildings also carry the colour of
their plaster, read from photos.

## Files

| Path | What | Licence |
|---|---|---|
| `data/sample_marienplatz.city.json` | 60 buildings round the Marienplatz, to look at first (1.1 MB) | CC BY 4.0 |
| `data/base/<tile>.city.json` | all buildings, four tiles of 1 km (97 MB) | CC BY 4.0 |
| `data/osm/<tile>.city.json` | the 1,597 buildings whose openings need OpenStreetMap: shop fronts, mouths of passages | ODbL 1.0 |
| `data/osm/extract.geojson`, `passages.json` | what was taken from OpenStreetMap, and heights of its passages read from photos | ODbL 1.0 |
| `data/photo/readings.json` | what was read from photos: results, no photo | CC BY 4.0 |
| `src/`, `tests/` | the program that made the data | MIT |
| `validation/` | what the checks said | CC BY 4.0 |

`DATA_SHEET.md` says how the openings were made, how right they are and what is missing.

## Use

Open a file in a CityJSON viewer, for instance [ninja](https://ninja.cityjson.org), or in QGIS with the CityJSON Loader plugin.
Coordinates are ETRS89 / UTM 32N (EPSG:25832), heights DHHN2016 (EPSG:7837).

A wall with openings is a `WallSurface` with holes. Each hole is filled by a `Window` or `Door` surface that names its wall as `parent`:

```json
{"type": "Window", "parent": 3, "kind": "casement2", "storey": 2, "source": "rule", "confidence": 0.3}
```

To use the OpenStreetMap layer, take its buildings in the place of those with the same id. This does it, and the result is under both licences:

```
python -m lod2_openings overlay data/base/690_5334.city.json data/osm/690_5334.city.json --out both.city.json
```

## Build it yourself

Python 3.11 or newer. Download from [geodaten.bayern.de](https://geodaten.bayern.de/opengeodata/) the LoD2 tile `690_5334.gml`, the four DGM1 tiles
`690_5334.tif` to `691_5335.tif` and the land use (Tatsächliche Nutzung) of the city of Munich, then:

```
pip install -e .[check,test]
python -m lod2_openings build --lod2 690_5334.gml --dgm1 690_5334.tif 690_5335.tif 691_5334.tif 691_5335.tif --land-use tn_09162.zip --osm data/osm/extract.geojson --photo data/photo/readings.json data/osm/passages.json --bbox 690000 5334000 692000 5336000 --out data
python -m lod2_openings check data/base/690_5334.city.json --val3dity path/to/val3dity
```

The same files give the same buildings and openings. `data/build.json` has the checksums of the inputs. Other tiles of Bavaria have the same form; the
rules were set on houses in Munich and tried nowhere else.

## Credit

Datenquelle: Bayerische Vermessungsverwaltung – www.geodaten.bayern.de, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), edited: windows, doors and
wall colours added. OpenStreetMap layer: © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright),
[ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/).

This is a private project, free of charge. None of the providers named here made, checked or endorsed it. Everything is offered as it is, without warranty of any
kind, as far as the law allows; the licences say the same at length.
