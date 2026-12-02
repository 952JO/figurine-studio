# AI-assisted display completion

Keep the measured PLY, aligned masks, calibrated COLMAP dataset and preview. Identify a weakly observed area. Use photos or a small set of authorized cutouts as evidence. Work in the same coordinate frame as the measured model. Ask for missing external image-generation authorization before sending private reference images. The skill can also consume a user-supplied transparent PNG.

1. Render a guide from exactly one novel camera. Inspect the actual facing direction, silhouette and existing markings; change the azimuth until the desired surface is visible.
2. Have an available image tool edit that guide. Match the camera, outline, proportions, string/limb occlusions and known colors. Request one complete transparent subject; retain the generated PNG and its origin. Prefer measured photos for details already visible. A matching silhouette does not prove unseen geometry.
3. Fuse the reference using the masked dataset. The script estimates a visual hull from actual cameras/masks, adds colored oriented Gaussians on the visible synthetic patch, and blends the transition. Source and guide hashes must match. Inset cavities, very thin parts and unsupported text may require custom local treatment or reshooting.

~~~sh
python run.py preview scan-01 back-guide "WORKSPACE/projects/scan-01/model/measured-v1/measured-v1.ply" --start 190 --frames 1
# Create or supply the aligned PNG before the next command.
python run.py surface scan-01 display-v1 "WORKSPACE/projects/scan-01/model/measured-v1/measured-v1.ply" --dataset "WORKSPACE/projects/scan-01/masked-object-v1" --guide "WORKSPACE/projects/scan-01/preview/back-guide" --reference "/path/to/approved-back.png"
python run.py preview scan-01 display-orbit "WORKSPACE/projects/scan-01/model/display-v1/display-v1.ply" --degrees 360 --frames 192
~~~

4. Compare both PLYs with identical camera settings at measured and novel angles, including high and low elevations. Check for duplicated features, cut-off edges, ghosting and stretched colors. Preserve provenance.json alongside the new PLY. If matching fails, fix the reference alignment or choose another view. Qualify the output as a display interpretation and identify the inferred areas. The workflow does not retrain the measured baseline on generated photographs.
