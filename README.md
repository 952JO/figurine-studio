# Figurine Studio

Turn a video or multi-view photos of a **static object** into a 3D Gaussian Splatting PLY and a novel-view preview. Codex can drive the workflow; the same commands run in a terminal. Masked training isolates the object. Optional AI completion produces a separate, explicitly approximate display model. [中文快速开始](README.zh-CN.md)

## Requirements

| Component | When you need it |
| --- | --- |
| Python 3.10+ with venv and pip, Git | Setup from a fresh checkout. Python dependencies are NumPy and Pillow. |
| FFmpeg and ffprobe on PATH | Video input and MP4 output. Use a build with libx264. Photo input and single PNG rendering can also be used separately. |
| Compatible Vulkan GPU, driver and Spirula Studio Vulkan CLI | Camera solving and training. The reference CLI is 2026.11.27. Hardware discovery alone does not establish training support. |
| CMake 3.16+ and a C++17 compiler | Compile the included offline SH3 renderer once. OpenMP is optional. On Windows use Visual Studio Build Tools with Desktop development with C++ and a Windows SDK. On Linux use GCC/Clang; on macOS use Xcode Command Line Tools and CMake. |

Windows x64 is the end-to-end GPU-tested platform. The pinned upstream release also provides Ubuntu x64 and macOS arm64 Vulkan builds. GPU compatibility on those platforms must be verified with a real local training run. Get [Spirula release assets](https://github.com/harry7557558/spirula-studio/releases/tag/v2026.11.27), [FFmpeg](https://ffmpeg.org/download.html), [Python](https://www.python.org/downloads/), or [CMake](https://cmake.org/download/) as needed.

## Install the Codex Skill

Clone directly into your user skill directory. With a custom CODEX_HOME, use its skills directory in place of the default. Open a new Codex chat after installation.

**Windows PowerShell**

~~~powershell
$skills = if ($env:CODEX_HOME) { Join-Path $env:CODEX_HOME 'skills' } else { Join-Path $HOME '.codex/skills' }
git clone https://github.com/952JO/figurine-studio.git (Join-Path $skills 'figurine-studio')
Set-Location (Join-Path $skills 'figurine-studio')
~~~

**Linux / macOS**

~~~sh
skills_dir="${CODEX_HOME:-$HOME/.codex}/skills"
git clone https://github.com/952JO/figurine-studio.git "$skills_dir/figurine-studio"
cd "$skills_dir/figurine-studio"
~~~

## Configure once

Run from the cloned directory. Replace the workspace argument with a real writable directory on the volume you choose. On systems where the Python command is python3, substitute python3.

~~~sh
python setup_studio.py --root "/path/to/your/workspace" --fetch-engine --install-python --build-renderer
python run.py studio doctor
~~~

On Windows an example workspace is `D:/Scans`. The setup creates a workspace-local venv, downloads the pinned **Windows or Ubuntu x64** Vulkan ZIP from the upstream release, verifies SHA256 before extracting it, and compiles the renderer into the workspace. Packages, builds and heavy outputs go into this workspace. The checkout stores machine settings in the Git-ignored config.local.json. Setup does not change PATH, drivers or the system Python.

To reuse a compatible installed CLI, replace `--fetch-engine` with `--spirula "/absolute/path/to/spirula"`. On Apple Silicon, install the upstream arm64 Vulkan application and pass its actual CLI executable. If CMake is unavailable on PATH, pass `--cmake "/path/to/cmake"`. Omit `--install-python` if your selected Python already has the [requirements](requirements.txt). Switching workspaces requires configuring the runtime in the new workspace.

A single available hardware GPU is selected automatically. If there are several, use the name printed by doctor:

~~~sh
python setup_studio.py --device "exact GPU name"
python run.py studio doctor
~~~

The default workspace is FigurineStudio in the user's home. The default disk reserve is 10 GiB plus an operation allowance. Change it with `--reserve-gib 40`, for example. Process-level overrides are FIGURINE_ROOT, FIGURINE_SPIRULA, FIGURINE_DEVICE and FIGURINE_RESERVE_GIB. Updates use `git pull --ff-only` followed by rebuilding the renderer if its source changes.

## First scan

In Codex, attach or name a video or photo directory and say **“Use $figurine-studio to make an independent model of this object and show me the result.”** Codex selects the stable section, reviews the images, prepares foreground masks and runs the commands. Clear nearby views help more than hundreds of nearly identical blurry frames.

For a terminal smoke test that includes the room/background:

~~~sh
python run.py studio prepare first-scan "/path/to/capture.mp4" --views 60
python run.py studio sfm first-scan
python run.py studio train first-scan baseline --steps 1500
~~~

Open `projects/first-scan/contact.jpg` after preparation. Continue only with a coherent sparse reconstruction. Under the workspace, the trained model is `projects/first-scan/training/baseline/baseline.ply`; its directory also contains run.json and the checkpoint. A short run verifies execution and will usually be insufficient for a finished model.

~~~sh
python run.py studio check "/path/to/your/workspace/projects/first-scan/training/baseline/baseline.ply"
python run.py preview first-scan first-arc "/path/to/your/workspace/projects/first-scan/training/baseline/baseline.ply" --frames 96
~~~

Find the video under `projects/first-scan/preview/first-arc/orbit.mp4`. See the [object, masks and preview workflow](references/workflow.md) for a clean object, camera framing, photo input and GPU evidence. See [AI completion](references/completion.md) for display-only infill. No imagery is uploaded by the local reconstruction commands. An external image generator, if explicitly chosen, has its own data handling.

## Troubleshooting

- **No GPU reported or wrong backend.** Check the upstream CLI with `spirula sam devices` and the installed driver. The skill requires a Vulkan hardware GPU for training and checks the reported device, backend and completion in run.json. Windows PID-specific counters are recorded when available.
- **Missing tool.** Run setup for the selected features. Doctor checks the full multimedia pipeline; a missing preview compiler affects the offline renderer.
- **Output already exists.** Choose a fresh project, run or preview name. Stopped stages leave logs for diagnosis.
- **PLY format rejected.** The offline renderer reads the Spirula binary little-endian, float32 SH3, 62-property Gaussian layout. General XYZ point clouds, meshes, SPZ and arbitrary PLY layouts require appropriate importers.
- **Soft or missing sides.** Inspect the original pixels, camera coverage, masks and exported novel views. Capture additional angles for a faithful scan. An AI-completed side is a hypothesis.
