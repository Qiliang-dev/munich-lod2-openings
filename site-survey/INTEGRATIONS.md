# Integration roadmap: from media to industrial survey review

This is a researched roadmap, not a feature claim. Each adapter should be opt-in, local, version-pinned and tested on a synthetic or explicitly permissioned dataset before commercial use. Review the licenses of code, model weights and datasets independently.

| Priority | Candidate | What it adds | Acceptance check |
|---|---|---|---|
| P0 | [COLMAP](https://colmap.github.io/) / PyCOLMAP | Camera poses, sparse/dense reconstruction, point clouds and component coverage | Record registration count, residuals, component membership and independently measured scale references. |
| P0 | [Open3D](https://www.open3d.org/docs/release/tutorial/pipelines/multiway_registration.html) | Multiway registration, ICP refinement, downsampling and geometric quality metrics | Confirm overlap/landmarks, publish residuals, reject unaligned or incorrectly scaled components. |
| P0 | [ezdxf](https://ezdxf.readthedocs.io/en/stable/tutorials/getting_data.html) | Read CAD layers, blocks and entities for doors, aisles, equipment outlines and dimension references | Preserve drawing revision, units, transformed coordinates and ambiguous layer/door status. Verify against original. |
| P1 | [Potree](https://github.com/potree/potree) | Browser rendering of large point clouds, exploration and measurement | Use a known-distance calibration before measuring; keep the deployment local. |
| P1 | [VGGT](https://github.com/facebookresearch/vggt) | Learned depth, camera and point geometry from multiple views, a promising alternative for sparse coverage | Compare with COLMAP on held-out views; check exact code/weights terms before work use. Inferred geometry is not ground truth or guaranteed metric. |
| P2 | [Nerfstudio Splatfacto](https://docs.nerf.studio/nerfology/methods/splat.html) | Photorealistic novel views via Gaussian splats | Validate coverage and mask artifacts; render only as an appearance layer, not a clearance model. |
| P2 | [Open-RMF traffic editor](https://github.com/open-rmf/rmf_traffic_editor) | Build robot traffic maps from floor plans; generate simulation worlds | Ordered routes, one-way edges, transfer points, doors and resource constraints must come from authorized drawings/operations, not inferred directions. |

## Architecture

```text
Private capture -> media manifest -> SfM / learned reconstruction -> component QC
                                                        |
Authorized CAD -> layers / dimensions / landmarks -> calibrated geometry
                                                        |
Business flows -> ordered route graph + evidence IDs -> offline review / report
                                                        |
                                      optional appearance or traffic simulation
```

The biggest bottleneck is **metric alignment and traceable route evidence**, not photorealism. Generate a review checklist for doors, clear widths/heights, aisle transitions, blind corners, ceiling fixtures, transfer points and occupancy. Record whether each was measured, drawing-derived, inferred or unobserved. Add a door object only when its position is known; record automation separately and do not infer a real open command. Actual sensor coverage, signal timing, turning envelopes and safety acceptance require engineering evidence.

## Implemented first checks (v0.2)

The local CLI now imports one COLMAP text-model quality summary and ASCII PLY XYZ vertex bounds, estimates scale from supplied independent distance references, transforms explicit DXF LINE / INSERT spans with unit verification, and compares ordered route-event evidence. These are read-only adapters, not full reconstructions or traffic simulation. Run the synthetic examples from the [quick start](README.md#reproducible-evidence-checks-v02).

## Next integration gates (not installed or implemented)

- **Open3D:** select a supported Python version and compatible package from the official release documentation. Start with two explicitly overlapping synthetic clouds under a known rigid transform. Compare pre/post-registration correspondences, fitness and inlier RMSE; verify a held-out landmark that was excluded from registration. Stop if units, overlap or transform direction are unknown. This is separate from the current scale-only check; no ICP result should be treated as field accuracy without independent measurement.
- **VGGT:** check official repository's code and checkpoint terms before downloading weights or using on work images. Run a small synthetic/public multi-view dataset with known cameras and geometry in an isolated compatible environment. Compare independent distances, held-out pose/shape errors and failed views against COLMAP; document hardware/runtime and uncertainty. No shared or client media uploads.
- **Gaussian splatting (Nerfstudio/Splatfacto):** isolate environment; use a permitted public multi-view sample. Inspect held-out novel views, occlusion/coverage artifacts and geometric disagreement against the independent QC report. Treat output as appearance-only; a splat is not a calibrated opening or obstacle.
- **Open-RMF traffic editor:** start with a synthetic route graph and documented door/resource metadata. Check expected order, direction, unrecognized/missing doors and explicit hold/release evidence with the existing comparator before simulation. Do not infer motion or gate signals from CAD or deploy to a vehicle. Simulation and actual safety acceptance remain separate.
- **Potree:** select an explicitly licensed release and compatible point-cloud converter; render a synthetic cloud locally, compare known-distance landmarks with the geometry QC output, and label coordinates as native or calibrated. No internet-hosted operational cloud.

## Suggested first milestone

Use a synthetic CAD and capture dataset to test a complete local path: image/video manifest → reconstruction → known-distance scaling → registered point cloud/CAD overlay → ordered route comparison → diagram and report with provenance. The v0.1 review module provides an evidence schema and a keyboard-steppable interface; read-only geometry QC is now available; reconstruction execution and full registration adapters remain planned.

## Implemented browser geometry screening (v0.3)

- [SAT.js](https://github.com/jriecken/sat-js) 0.9.0, MIT, and [RBush](https://github.com/mourner/rbush) 3.0.1, MIT (bundled Quickselect ISC): local browser broad-phase index and polygon/circle overlap checks. No external API or CDN. See `browser-audit/demo.html` and executable synthetic assertions in `browser-audit/test-route.cjs`.
- Straight swept rectangles, conservative turn circles, candidate door side margins, fixed versus moving/unknown occupancy, and single-task timing assumptions. Never interpret these as a real swept envelope, approved robot trajectory, actual gate state, measured clearance, or fleet throughput.
- Potree, Open3D, learned geometry and ROS integration remain separate optional future adapters; do not represent these as installed merely because the workflow draws inspiration from them.

## Implemented fictional fleet flow simulator (v0.5)

[RobotTwin Lab fleet preview](fleet/index.html) compares deterministic exclusive resource scheduling to a simultaneous-demand baseline, with animated warehouse playback, queue duration, per-pair overlap metrics and JSON export. The scheduler has original implementation and no engine dependencies. Open-RMF's [traffic scheduling concepts](https://github.com/open-rmf/rmf_traffic), [traffic editor](https://github.com/open-rmf/rmf_traffic_editor) and three.js [orbital view interaction](https://github.com/mrdoob/three.js/blob/dev/docs/pages/OrbitControls.html.md) inform the conceptual design only. No RMF, ROS or three.js code is installed or bundled by this addition.

Next milestone: versioned synthetic waypoint/lane graph, explicit occupancy and wait zones, then the existing geometric screening adapters. Real traffic, equipment behavior, map scale and throughput remain unverified. Distinguish an illustrative nominal rate from measured performance.

Read-only telemetry evolution: offline synthetic/historical JSON/CSV replay → version-pinned VDA 5050 state/visualization adapter with validation → authorized local-network RCS/API or MQTT subscription (least privilege, optional; do not bypass VPN/network policy) → local WebSocket/UI with separate simulated/live states, map-frame calibration, timestamps, stale/offline markers and replay. No device connectivity or robot orders are implemented in v0.5. Keep real endpoints, credentials and data out of this public fork.

**v0.6 implemented offline replay:** local timestamped JSON/CSV history, strict single-frame/pose checks, per-vehicle recorded/stale/unknown state, no extrapolated motion, manually supplied map transform, and offline plan trace. No API/VPN/RCS/MQTT support; future site integrations must be explicitly authorized and read-only.
