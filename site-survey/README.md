# Site Survey Lab

An offline, evidence-aware workspace for warehouse / industrial site surveys. Its first release is intentionally small: it combines a lightweight synthetic 3D layout, route review, and a local media inventory. It is an **independent extension** of the upstream LoD2 project; LoD2 façade inference is not indoor photogrammetry.

## Quick start (Python 3.11+)

From the repository root:

```bash
python site-survey/survey.py build site-survey/examples/demo.json --out survey-demo.html
```

Open `survey-demo.html` in a recent browser. No server, CDN, account, or dependencies required. Choose a route, use Previous / Next, and toggle simulated release. The overview, front-view sketch, and screen-reader status are driven by the same state. The included layout and all dimensions are fictional; no customer material is included.

To index photos/videos without uploading their contents:

```bash
python site-survey/survey.py inventory /path/to/private/photos --out /path/to/private/media-manifest.json
python site-survey/survey.py validate site-survey/examples/demo.json
python -m unittest discover -s site-survey/tests
```

Keep project-specific inputs, manifests, reconstructed point clouds, drawings, and outputs outside this repository. Do not publish operational route maps or identifiable site footage without authorization.

## Field workflow

1. **Capture**: overlapping photos or slow, stable video; capture distinctive corners and repeat passes; include a measured reference. Document lighting, occlusions, ceiling and sensor vantage points. Keep originals and record access permissions.
2. **Inventory**: generate SHA-256 hashes and relative file paths locally. Record date, area, scale reference and permissions separately. For video, extract overlapping sharp frames (for example via FFmpeg) in a private working folder.
3. **Reconstruct**: use a dedicated structure-from-motion tool such as [COLMAP](https://colmap.github.io/) or [PyCOLMAP](https://github.com/colmap/colmap/tree/main/python). Register frames, review separate components, inspect reprojection error and insufficient coverage. Monocular SfM generally has unknown metric scale until independently constrained. Do not merge unrelated components just because they look plausible.
4. **Align**: associate measured landmarks with an authorized CAD drawing; verify units and coordinate references. Model only supported geometry. Keep inferred and measured layers separate.
5. **Review flows**: list business steps in order, record route source and revision, distinguish manual transfer from robot movement, and model hold/release as a review scenario. Build a local review HTML with this tool; the synthetic demonstration is deliberately not a controller or a point-cloud renderer.
6. **Validate**: compare with approved route waypoints, actual equipment and installation drawings, field measurements and site tests. Record blockers, exceptions and unresolved items.

### CAD preparation and calibration

```bash
python site-survey/survey.py calibrate site-survey/examples/anchors.json --out calibration.json
python -m pip install ezdxf==1.4.5
python site-survey/survey.py dxf-audit /path/to/private/layout.dxf --out /path/to/private/dxf-audit.json
```

The calibrator fits a 2D scale, rotation and translation from at least three non-collinear paired landmarks, reporting per-anchor and optional independent holdout residuals. It does not solve full 3D registration. Never treat a zero fit residual on three synthetic points as evidence of real-world precision. The optional DXF reader inventories drawing layers/entity types, reports native unit code, and locates candidate door labels/block insertions without inventing door width, motion or physical openings.

## Layout schema (v1)

`bounds` is a rectangle in metres (`width`, `depth`). Positions use X/Z with positive X right and positive Z up in plan. `objects` are axis-aligned review blocks (x,z,w,d,h, label and a provenance value). `routes` include a name, vehicle label and at least two ordered steps, each with x, z, landmark, action, provenance and optional `requires_release`. Provenance is one of `confirmed`, `candidate`, `unverified`, `synthetic`. Even `confirmed` is an annotation from the author, not independent validation. The tool will reject malformed inputs and out-of-bounds positions, but does not check collision or clearance.

## What this does not claim

- No actual robot integration, motion planning, obstacle avoidance, safety interlocks, or lidar/vision simulation.
- The front-view sketch is geometric perspective, not a sensor output. The overview is illustrative, not a survey-grade model.
- No built-in SfM reconstruction yet. Photo/video reconstruction remains an external workflow; point-cloud and calibrated CAD imports are planned.
- No real company or customer data. Use permissioned local datasets and keep them local.
- The upstream project and its dataset have their own licensing; this extension's code and fictional example are MIT (see `LICENSE`).

## Roadmap

- [x] Local photo/video manifest; reproducible hashes
- [x] Synthetic offline layout and ordered event review
- [x] Keyboard controls and textual state summary
- [ ] Frame quality / registration summary ingestion
- [x] Planar landmark alignment and independent holdout residual report
- [x] Read-only DXF layer inventory and candidate door labels
- [ ] Full 3D point-cloud/CAD alignment and DXF block geometry import
- [ ] Multi-vehicle handover and route revision comparison
- [ ] Verified sensor geometry and clearance review, separately from visual estimates

Suggestions and bug reports welcome; never attach private client files to a public issue.
