---
name: figurine-studio
description: Reconstruct a static physical object or scene from a video or multi-view photos with a local Vulkan GPU. Use for Gaussian splatting, hand-held object scans, 实物建模、手办建模、高斯泼溅, background removal, novel-view previews, or an explicitly requested AI-completed display model. Outputs a 3DGS PLY and offline renders.
---

# Figurine Studio

Resolve all commands relative to this SKILL.md. Run scripts through `python run.py` so fresh sessions use the configured workspace interpreter. Use the user's language.

1. **First use.** Follow [setup](README.md). Pick a writable data volume that can hold images, runs, checkpoints and caches. Reuse installed tools. Run `python run.py studio doctor` before expensive work. With multiple GPUs, choose the exact device name. Explain missing prerequisites and perform authorized setup.
2. **Determine the deliverable.** For photos or video of one physical object, prefer a foreground model. For a room or environment keep the scene. If the request only says “model this”, use the input and context to distinguish appearance reconstruction from an engineering mesh. Ask for missing source material. Existing compatible PLY files can start at validation or preview.
3. **Reconstruct.** Follow [capture through publishing](references/workflow.md). Inspect the actual source, choose useful views, solve cameras, check foreground coverage and validate masks. Train one task on the selected hardware. Use fresh project/run names and keep evidence and input files.
4. **Deliver.** Validate the PLY, render a novel view from the exported file, inspect it and give links to the model, preview, evidence and any unresolved defects. Distinguish GPU training, a readable PLY, and visual quality. Report held-out views separately from unseen directions.
5. **Optional generative completion.** Follow [AI completion](references/completion.md) only when requested. Use an authorized image tool or a supplied reference. Keep the measured baseline and identify generated regions. No cloud service or desktop viewer is needed for the measured pipeline.
