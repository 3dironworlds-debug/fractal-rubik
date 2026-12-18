# Fractal Rubik

![Iron Crow Fractal Rubik banner](assets/banner.svg)

[فارسی](README.fa.md) · Experimental 0.4.3

A nested 3D twisty puzzle: 27 independently rotatable 3×3×3 mini cubes form a larger cube (729 logical cubies). Python implements exact integer quarter turns; PyGfx and WGPU provide the graphical viewer.

## Run on Windows
Install 64-bit Python 3.11–3.13, extract the project and run `run.bat`. First installation downloads the pinned dependencies into `.venv`. Subsequent play is local. Use `run_vulkan.bat` or `run_d3d12.bat` to select a backend. On other platforms, install requirements in a virtual environment and run `python main.py`; graphical compatibility is unverified.

## Play
- Choose Free play or Timed play to start a legally scrambled puzzle. Timed mode is a stopwatch, not a deadline.
- Select Big or Mini, an axis and layer, then turn ±90°. Click a mini to select it; drag a sticker to turn. Right drag orbits, middle drag pans, wheel zooms.
- Free mode supports undo/redo and additional scrambling. Timed mode disables these aids for records. Pause/resume, save/load, reset camera and progress controls are provided.
- Press F2 or the EN / FA button to switch HUD language; preference is saved locally. The console and window title remain English. Use a window of at least 1280×800 for all controls.
- Save files are local under `saves/`; older state formats remain supported. Records are local, not cheat-proof.

## Architecture
`rubik/model.py` stores exact puzzle state; `geometry.py` builds mesh data; `interaction.py` handles camera and gestures; `history.py`, `gameplay.py` and `storage.py` handle game rules, journals and persistence; `view.py` and `hud.py` render the scene and controls. No Unity runtime is required.

## Validation and limitations
Run `python main.py --self-test` (CPU logic and mocked renderer tests). 97 tests passed in the packaging environment. Real GPU rendering, Persian glyph shaping, Windows installation and PowerShell execution were not verified. The dependency pins are inherited from the original package, not independently verified against a package registry. The original reference image was excluded because redistribution rights were unknown. No simulated screenshots are presented as real gameplay.

To capture real screenshots on Windows, run the game, select a language, and press Win+Shift+S. Save the captured game window as `screenshots/game-fa.png` or `screenshots/game-en.png`. Review images for private information before publishing.

## About the Creator & AI-Assisted Development
**Iron Crow — Unity Game Developer & AI-Assisted Project Engineer**

My primary professional specialization is game development in Unity. I engineered this project's concept, functional requirements, workflows, design decisions, feature roadmap and overall direction. Coding and software implementation were carried out with the assistance of OpenAI's GPT models (ChatGPT), under my direction. All software projects in my GitHub portfolio are AI-assisted creations. My goal is to demonstrate how human creativity, project engineering, game development experience and artificial intelligence can work together to create practical, innovative and accessible software.

**Project Engineering & Direction:** Iron Crow  
**Primary Specialization:** Unity Game Development  
**Coding & Implementation Assistance:** OpenAI GPT / ChatGPT

**Human Engineering × Artificial Intelligence**

MIT licensing is applied by the publication script only after owner approval.
