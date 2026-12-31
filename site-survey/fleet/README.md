# RobotTwin Lab v0.5 — Synthetic fleet flow simulator

Open `index.html` in a recent browser. All four scripts/assets live in this directory (HTML, vanilla JavaScript, and tests). No upload, package installation, CDN, backend or external data needed.

## Experiment
Compare two deterministic schedules on the same fictional 24 × 18 m warehouse:
- **Uncoordinated demand**: each AGV starts a step as soon as its prior step finishes; simultaneous requests may overlap on an exclusive resource. This is hypothetical demand, not achievable throughput.
- **Reserved**: first-ready-first-served, stable AGV order breaks ties. At most one AGV at a time occupies a declared shared resource (transfer aisle or handover cell). The rest wait in separate stylized bays.
- Each AGV repeats pickup → carry through the shared aisle → visit handover cell (drive in, dwell, pallet removal, drive back) → empty return. Time for travel is path distance divided by the user-entered constant speed; dwell and release interval are configurable. Pickup dwell defaults to four seconds.
- Playback has adjustable time, pause, five-second stepping, speed, view rotation, a per-AGV resource timeline, and a text table of position and cargo state. All geometry and paths are fictional, drawn in a 3D-style orthographic Canvas projection.

## Metrics
- **Makespan**: elapsed seconds between scenario zero and final empty return.
- **Queue time**: total seconds each AGV waits after its previous stage completes and before the next stage begins.
- **Pair overlaps**: number of inter-AGV interval overlaps on the same declared exclusive resource. Half-open intervals [start,end) allow adjacent reservations without false positives. Pair-overlap seconds count pair-seconds (not union elapsed seconds).
- **Resource occupied time**: union of resource intervals / scenario makespan. Demand / makespan is summed request duration and can exceed 100% in the uncoordinated case.
- **Nominal jobs/hour**: scheduled job count / makespan × 3600, including release delays and empty return. The uncoordinated value is intentionally not an attainable performance claim; the reserved value is only an assumption-based result.
- JSON export contains both schedules, original inputs, scenario label, assumptions, intervals, overlap records and metrics.

Run tests from the repository root:

```bash
node --test site-survey/fleet/test-fleet.cjs
```

## Inspired by open-source research (no source copied)

- [Open-RMF traffic](https://github.com/open-rmf/rmf_traffic) (Apache-2.0): shared schedule/itinerary and negotiation concepts. We implement an original first-ready resource reservation toy algorithm instead of RMF negotiation.
- [Open-RMF traffic editor](https://github.com/open-rmf/rmf_traffic_editor): building layouts, traffic graph and door metadata as separate concepts; here each shared zone has an explicit resource ID instead of treating a rendered line as a movement permission.
- [three.js OrbitControls](https://github.com/mrdoob/three.js/blob/dev/docs/pages/OrbitControls.html.md): orbit-view interaction inspiration. This prototype uses original dependency-free Canvas projection and not the three.js code.

## Limits and next iterations

The reservation model covers declared **abstract zones only**. All routes, geometry, bay locations, robot body size, speeds, loading and dwell are fictional. Waiting markers are schematic; no shared-path swept-body verification, junction scheduling, turn dynamics, braking distances, machine safety, physical door states, actual pallet geometry or deployment. No real data or control API. The low-level route-envelope checker and this fleet scheduler are not yet integrated.

Next: define a versioned waypoint/lane graph with explicit queue geometry and per-node/edge reservations; use separately calibrated clearance evidence from existing survey adapters; add candidate route variants and a deterministic replay test; only then evaluate independent 3D rendering/point-cloud viewer integrations under their respective licenses.

### Live-device data roadmap (not implemented)

1. **Replay first:** versioned synthetic or authorized historical JSON/CSV state logs (vehicle identifier, timestamp, pose, velocity, load/action state, map frame and source). An offline simulator remains the default. Record packet order and distinguish source time from receipt time.
2. **Read-only protocol adapter:** choose and pin an explicit supported VDA 5050 version; parse only agreed `state` / `visualization` data, with schema and unit validation. Keep simulated state separate from telemetry. Never assume a vehicle or RCS supports the topic/profile simply because a standard exists.
3. **Authorized site integration:** only if the deployed RCS is accessible through an explicitly approved local network or VPN, request explicit read-only RCS/API or MQTT access from the deployment owner; use per-project approved transport, TLS and credentials with least privilege. No default connection to production RCS, bypass of VPN/network policy, robot-control, order publication or private endpoints in the public repository. Calibrate validated map-frame transform before drawing real positions; log unknown/missing coordinate context.
4. **Local UI push:** a local read-only bridge sends normalized, versioned updates to the UI (e.g. WebSocket), with source and last-seen timestamps, explicit stale/offline markers and bounded history/replay. Do not extrapolate stale telemetry as live motion. Verify against independent trusted trace and expected map landmarks.

## Offline history replay (v0.6)

Open [replay.html](replay.html) to view local historical equipment records. Built-in data is fictional; download both example formats. No account, server, connection, request or upload is needed. A dropped connection is not simulated: all data is clearly labeled **OFFLINE HISTORY**. The latest known timestamp per vehicle is selected at every playback time; never-seen vehicles have unknown position, exceeding the chosen age threshold marks a pose stale, and no movement is extrapolated. Dashed lines connect past recorded samples only (very large tracks are visually decimated; state queries retain all records). Source timestamps and local timeline time are displayed independently.

JSON shape (v1):

```json
{"schema":1,"timestamp_origin":"elapsed_ms","frame_id":"fictional-map-v1","synthetic":true,
 "records":[{"timestamp_ms":0,"vehicle_id":"DEMO-1","x_m":2,"z_m":4,"heading_deg":0,"load":"empty","state":"pickup"}]}
```

CSV must use exactly these column names (order can vary):

```csv
timestamp_ms,vehicle_id,frame_id,x_m,z_m,heading_deg,load,state
0,DEMO-1,fictional-map-v1,2,4,0,empty,pickup
```

JSON explicitly chooses `elapsed_ms` or `unix_ms`; CSV uses the selected timestamp meaning and a single explicit `frame_id`. All timestamps are integral nonnegative milliseconds; no inferred units, mixed frames, or duplicate vehicle/timestamp pair is accepted. x,z are metres, heading is degrees counterclockwise from +X, `load` must be `loaded`, `empty` or `unknown`, state is textual source evidence. Limit: 20 MiB file, 100,000 records, 200 vehicles; no private data is bundled, transmitted, or committed. Files remain in browser memory until a new import or closing the page. A failed parse retains the last valid history. JSON's synthetic flag is author-declared, not proof.

Manual similarity transform: positive scale, rotation, X/Z translation are explicit user-entered review values. Use the existing landmark registration tool to derive an independent map transform; the replay view itself does not solve calibration or confirm accuracy. Original data is not changed. The plan view is a pose-and-trace plot, not an actual warehouse model or a safety check.

Run:

```bash
node --test site-survey/fleet/test-fleet.cjs site-survey/fleet/test-view.cjs site-survey/fleet/test-replay.cjs site-survey/fleet/test-replay-view.cjs
```

Next (only if authorized): graph/map overlay with independently validated landmarks, version-pinned read-only state/visualization schema adapters, an optional site-local RCS or MQTT bridge and stale-aware WebSocket UI. Offline mode is the default even when future integrations exist.
