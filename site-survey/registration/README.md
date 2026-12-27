# Offline point-cloud / CAD registration

This standalone library estimates a proper 3D similarity using the MIT ml-matrix SVD implementation, with fit and independent holdout landmarks. The planar mode aligns source points chosen on one physical elevation to a reference Z=0 plane (CAD XY only); that is **not** an independently established absolute height. True 3D mode needs at least four noncoplanar named correspondences with actual elevations. Independent distance validation uses a different pair of source points and a separately measured length. Every component has its own transformation. Repetitive bays cannot be distinguished by width or fit residual alone: the synthetic test demonstrates 6 m position error with identical widths.

- No network calls, real customer geometry, automatic landmark inference, safety acceptance or clearance certification.
- CAD units must be independently confirmed. DXF import uses MIT dxf-parser; straight lines, simple polylines, supported block transforms are previewed and unsupported types are counted. The optional ezdxf export recursively flattens more geometry; curved segments are approximated. Unitless headers, off-plane correspondence assumptions, duplicate handles and fixture-specific transforms need independent review.
- Local input fields and CSV support keyboard workflows, with per-landmark residuals in a table, and exportable source-to-target homogeneous matrix. The host supplies the exact current point array via `rawPoints()`, component ID via `modelKey()`, and existing measurement `picked` and `measureSwitch()`. Include `panel.html`, `core.bundle.js`, a private `REG_DEFAULT_CAD` plan JSON, and `panel.js` in that order after the host's point-cloud script. The demo supplies synthetic host data.

```bash
npm ci
node test.mjs
npx --no-install esbuild core.mjs --bundle --platform=browser --global-name=SurveyRegistration --format=iife --minify --legal-comments=inline --outfile=core.bundle.js
# optional CAD conversion (write outside this public checkout)
python -m pip install ezdxf==1.4.5
python cad_export.py /private/input.dxf /private/plan.json
```

References: [Open3D point-to-point registration](https://www.open3d.org/docs/release/python_api/open3d.pipelines.registration.TransformationEstimationPointToPoint.html), [ezdxf disassemble](https://ezdxf.readthedocs.io/en/stable/disassemble.html), [ml-matrix](https://github.com/mljs/matrix), [dxf-parser](https://github.com/gdsestimating/dxf-parser). Open3D ICP is not installed or used by this browser module. Check initial pose and held-out position before any future ICP refinement.
