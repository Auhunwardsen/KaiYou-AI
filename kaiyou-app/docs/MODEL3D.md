# /model3d

Describe a 3D model and KaiYou builds it with Blender, headless.

- `/model3d a low-poly oak tree` - the local LLM (config `code_model`, falling back to `model`) writes a Blender
  Python script. It is validated, run in Blender, and you get a preview PNG plus .glb and .obj files.
- `/model3d run path\to\script.py` - same validation and pipeline for a script you wrote.

## Output
Everything goes to `KAIYOU_HOME/creations` (or `~/Pictures/KaiYou` when KAIYOU_HOME is unset), named
`model3d_{yyyymmdd-hhmmss}_{slug}.png|.glb|.obj|.py|.json`. The JSON sidecar holds the prompt, final script,
timestamp and the outcome of each attempt.

## Blender
Found via PATH, `KAIYOU_HOME/tools`, WinGet links, or `Program Files\Blender Foundation`. Not installed? Run
`winget install BlenderFoundation.Blender`. Without Blender the validated script is still saved.
Blender runs with `--background --factory-startup`, 120 s timeout, below-normal priority, cwd in the creations folder.
If the first attempt fails (validator or Blender error), the error is fed back to the LLM once.

## Safety
The script is untrusted. Before running, an AST allow-list check allows only `bpy`, `bmesh`, `mathutils`, `math`,
`random` and rejects: other imports and from-import tricks, `open/exec/eval/compile/__import__/globals/vars/dir`,
non-constant or dunder `getattr/setattr`, any `__` attribute or name, `bpy.ops.wm`, `bpy.ops.script`, `bpy.app`,
`bpy.utils`, import/export operators, and save/load/write attributes. The wrapper (ours, not the LLM's) also execs
the script with a restricted `__builtins__` and a guarded `__import__`. This is defense in depth, not a sandbox;
the process runs as you.

## API (for kaiyou/create.py)
`generate(description, llm_fn=None, progress=None)`, `run_script_file(path, progress=None)`,
`validate_script(src)`, `creations_dir()`, `find_blender()`, `output_stem(description)`.
Results are dicts: `ok, text, png, glb, obj, script, sidecar, error`.

## Job queue
`/model3d` runs as a job in the shared queue (`kaiyou/jobs.py`, `/jobs`): one heavy job at a time with picture and
video jobs, polite pauses for games and DAWs, and it is listed as "not run" if KaiYou is closed before it starts.
Blender runs as a separate process. If it fails, check the job report and inspect the output before retrying. `/jobs cancel` on a 3D job takes
effect after the current Blender run.
