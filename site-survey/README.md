# RobotTwin Lab — Site Survey & Fleet Review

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


**Repeated-bay ambiguity:** two visually identical bays can give the same width, scale and near-zero fitted residual even when the cloud is translated to the wrong opening. The included synthetic regression deliberately moves the fit one bay (6 m); both candidates preserve an independent width, but the wrong one misses an independently withheld, uniquely identifiable corner by 6 m. Use separately identified fixed landmarks outside repeating geometry and report holdout positional residuals, not just fit RMS or widths. A missing position holdout is unknown, not zero. Keep named anchor IDs, component/point references, drawing revision, target coordinates, residuals and provenance in the private project record. Set review tolerances with the field owner. Keep three outcomes distinct: measured-distance scale, independent plan-position evidence, and elevation (not assessed by this 2D fit). A floor component's alignment establishes no position or height for disconnected reconstructions. For future geometric refinement, see the [Open3D ICP guide](https://www.open3d.org/docs/release/tutorial/t_pipelines/t_icp_registration.html); a low ICP residual is not a uniquely identified physical location. [CloudCompare point-pair alignment](https://www.cloudcompare.org/doc/wiki/index.php?title=Align) is a useful independent cross-check.

### Reproducible evidence checks (v0.2)

Create a fresh **directory outside this public checkout** (replace `/tmp/survey-lab-example` with a private/local path on Windows). All bundled examples below are fictional; no real survey data is included.

```bash
python site-survey/examples/synthetic_doors.py /tmp/survey-lab-example
python site-survey/survey.py dxf-doors /tmp/survey-lab-example/fictional-opening.dxf --selection /tmp/survey-lab-example/fictional-opening-selection.json --out /tmp/survey-lab-example/door-report.json
python site-survey/survey.py route-compare site-survey/examples/route-comparison.json --out /tmp/survey-lab-example/route-report.json
python site-survey/survey.py geometry-qc site-survey/examples/synthetic-colmap --expected-images 3 --out /tmp/survey-lab-example/colmap-report.json
python site-survey/survey.py geometry-qc site-survey/examples/synthetic-cloud.ply --reference site-survey/examples/synthetic-scale.json --out /tmp/survey-lab-example/ply-report.json
python -m unittest discover -s site-survey/tests
node --test site-survey/tests/review_state.test.cjs
```

- **Selected CAD opening:** pass the explicitly selected LINE handle and, when applicable, the modelspace INSERT handle containing that direct LINE; nested/array blocks are not supported. The adapter applies the INSERT matrix, header unit conversion and explicit plan rotation/translation. Identity is 0 degrees and [0,0] metres. The synthetic expected span is **3.2 m** with transformed endpoints approximately [8,21] and [4.8,21]. Supported drawing units: mm, cm, m, in, ft. For unknown units an explicit `unit_override` is mandatory (try the generator with `--unitless` in a fresh directory); known header conflicts are rejected. Door height, automation and clearance are deliberately unknown. A selected line is only a candidate drawn span, not verified clear width; no automatic door discovery.
- **Route evidence:** expected and observed are independently supplied event arrays with unique expected occurrence IDs (give repeated visits distinct IDs), kind, provenance and evidence references. Door events include distinct `from`/`to` sides. Reports identify missing and repeated events, sequence edits, reversed adjacent edges, wrong event kinds and reversed door directions. The synthetic example omits door-enter and reverses door-exit; the report catches both. Evidence gaps are separate from sequence matches. Missing evidence does not establish that the real robot skipped a door; no actual route, signal timing or safety acceptance is inferred.
- **Geometry QC:** read-only [COLMAP text format](https://colmap.github.io/format.html) (one model directory) and [ASCII PLY 1.0](https://sites.cc.gatech.edu/projects/large_models/ply.html) vertices. The COLMAP report lists camera/registered-image counts, optional registration fraction (supply a known image total), XYZ bounds in native coordinates, pixel reprojection and point-track consistency. The PLY report counts finite and nonfinite XYZ and reports native bounds; it does not inspect mesh connectivity. Both report unknown scale by default. An optional reference JSON supplies independently measured distances with two corresponding native XYZ endpoints and independent evidence; holdout distances are kept out of the fit and reported separately. In the synthetic scale example, fit scale is 0.5 m per unit and the holdout error is 0.2 m. This checks scale only, not registration, coverage, reconstruction accuracy, or clearance.
- **Dependencies:** only the existing optional ezdxf requirement is needed for DXF. COLMAP and PLY report readers use Python standard library, do not launch COLMAP, and do not render or reconstruct a point cloud. Export a COLMAP model as text or PLY as ASCII externally first; binaries and disconnected component merging are not implemented. Do not copy private geometry or reports into this public checkout.

## Offline browser route-envelope review (v0.3)

Open [browser-audit/demo.html](browser-audit/demo.html) locally; SAT.js and RBush are bundled and used for broad/narrow geometry screening. Adjust body dimensions and margin, review straight swept rectangles, conservative turn circles, candidate door side margins, fixed vs movable/unknown obstacles, and illustrative single-task times. Run `node site-survey/browser-audit/test-route.cjs`. The view remains a planning review, not actual motion control or a clearance certificate.

## Point-cloud / CAD registration (v0.4)

[Offline registration](registration/README.md) includes actual SVD estimation, DXF line/block preview, keyboard/CSV landmarks, separate position/scale/elevation checks, and [a fictional two-bay demo](registration/demo.html). It does not contain customer data or imply survey-grade accuracy.

## Synthetic fleet simulator (v0.5)

Open [fleet/index.html](fleet/index.html) locally (no server, external assets or account).
Set 1–4 vehicles, jobs, speed, dwell and release interval; compare uncoordinated simultaneous demand with deterministic shared-resource reservations.
The 3D-style orbital Canvas view, timeline, accessible fleet-state table and JSON export share one computed schedule.
Metrics are defined in [fleet/README.md](fleet/README.md), with explicit limits: no physical collision guarantee, no real fleet adapter, no calibrated geometry.

```bash
node --test site-survey/fleet/test-fleet.cjs
```

## Offline equipment history replay (v0.6)

Open [fleet/replay.html](fleet/replay.html) offline. Use the fictional sample, or import an explicitly authorized local JSON/CSV export. The viewer validates timestamps and frames, shows last known pose, cargo and action, identifies never-seen or stale data, and accepts an independently specified manual map transform. No interpolation or production connections; no file content leaves the browser. See [schema and limits](fleet/README.md#offline-history-replay-v06).

```bash
node --test site-survey/fleet/test-replay.cjs site-survey/fleet/test-replay-view.cjs
```

## Layout schema (v1)

`bounds` is a rectangle in metres (`width`, `depth`). Positions use X/Z with positive X right and positive Z up in plan. `objects` are axis-aligned review blocks (x,z,w,d,h, label and a provenance value). `routes` include a name, vehicle label and at least two ordered steps, each with x, z, landmark, action, provenance and optional `requires_release`. Provenance is one of `confirmed`, `candidate`, `unverified`, `synthetic`. Even `confirmed` is an annotation from the author, not independent validation. The original build command rejects malformed inputs and out-of-bounds positions; the separate browser route-envelope review provides model overlap screening, not verified clearance.

## What this does not claim

- No actual robot integration, motion planning, obstacle avoidance, safety interlocks, or lidar/vision simulation.
- The front-view sketch is geometric perspective, not a sensor output. The overview is illustrative, not a survey-grade model.
- No built-in SfM reconstruction yet. Photo/video reconstruction remains an external workflow; read-only geometry QC and selected CAD spans are available, but full metric point-cloud/CAD alignment is planned.
- No real company or customer data. Use permissioned local datasets and keep them local.
- The upstream project and its dataset have their own licensing; this extension's code and fictional example are MIT (see `LICENSE`).

## Roadmap

- [x] Local photo/video manifest; reproducible hashes
- [x] Synthetic offline layout and ordered event review
- [x] Keyboard controls and textual state summary
- [x] COLMAP text-model registration and point-track metrics; ASCII PLY XYZ quality report
- [x] Independent measured-distance scale estimate and held-out distance check
- [ ] Actual image/frame quality analysis and reconstruction
- [x] Planar landmark alignment and independent holdout residual report
- [x] Read-only DXF layer inventory and candidate door labels
- [x] Explicit modelspace / direct INSERT-block DXF span transform with unit checks
- [ ] Full 3D point-cloud/CAD alignment and broader DXF geometry import
- [x] Ordered route occurrence and door-direction evidence comparison
- [ ] Multi-vehicle handover and traffic simulation
- [ ] Verified sensor geometry and clearance review, separately from visual estimates

Suggestions and bug reports welcome; never attach private client files to a public issue.
