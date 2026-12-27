# Browser route envelope review (experimental)

Open `demo.html` offline. The layout is wholly synthetic. `route-audit.js` combines vendor-pinned SAT.js 0.9.0 (MIT) for polygon/circle overlap with RBush 3.0.1 (MIT) for broad-phase spatial search. Both upstream licenses and the bundled Quickselect ISC license are included. Browser files are local; no CDN required.

`evaluate(layout, points, cfg)` consumes X/Z coordinates in metres, rectangular obstacles, ordered waypoints and explicit vehicle dimensions. Straight segment envelopes are oriented rectangles enlarged by half-length, half-width, user margin and optional front/back extension. Turns use a conservative full-circle envelope (not kinematics). Static columns/walls/fixed racks are separate from movable racks and unknown pallet occupancy. Candidate door crossings report projected side margin, never actual door opening/authorization. Drive, turn, handling and user-entered waiting times are an illustrative single-task estimate, not fleet throughput.

Run `node test-route.cjs`. Do not use for operational control, safety certification, actual stopping distance, or clearance acceptance. Confirm measured geometry, real occupancy, vehicle drawings and route with appropriate experts. No real project data included.

References: [SAT.js](https://github.com/jriecken/sat-js), [RBush](https://github.com/mourner/rbush), [Open-RMF traffic editor](https://github.com/open-rmf/rmf_traffic_editor) (workflow inspiration, no ROS integration).
