# sceneforge: root folder

<!-- wiki-index:start -->
Back to the [[doc/index/sceneforge|repo map]].

## files

- `.gitignore` -- Excludes .venv, __pycache__, data, .models, node_modules, graphify-out, and task-logs directories.
- `README.md` -- A layered scene builder with backdrops and cut-out sprites, runnable via run.sh on port 7439, with tests discoverable via unittest.
- `package.json` -- It defines a private MIT-licensed Node.js project named sceneforge with a test script running node --test.
- `register.js` -- It is a no-op file that exports an empty object to satisfy a plugin manifest requirement.
- `requirements.txt` -- Lists Python dependencies including Flask, Pillow, NumPy, SciPy, and rembg.
- `run.sh` -- It creates a Python virtual environment, installs dependencies, and executes the server application.
<!-- wiki-index:end -->
