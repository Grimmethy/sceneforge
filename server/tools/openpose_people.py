"""Find people with the OpenPose body model that ComfyUI's controlnet_aux ships, on the CPU.

Run with ComfyUI's Python (it has torch; SceneForge's own environment does not):
    CUDA_VISIBLE_DEVICES= <comfyui>/.venv/bin/python openpose_people.py <image> [scale ...]
Prints JSON {"size": [w, h], "people": [{"kps": [[x, y, score] or null] * 18, "parts": n, "score": s}]}.
Keypoint order is OpenPose COCO-18: 0 nose, 1 neck, 2 r.shoulder, 5 l.shoulder, 14/15 eyes, 16/17 ears, ...

controlnet_aux hard-codes ONE inference scale that shrinks the image to ~184 px high, too small for a crowd.
The scales given here replace it (default 1.0 and 1.5), by patching that one line when the module is loaded."""

import inspect
import json
import os
import sys
import textwrap

COMFY = os.environ.get("COMFYUI_DIR", "/media/model-cache/github/TheAgent/app/tools/ComfyUI")
AUX = os.path.join(COMFY, "custom_nodes", "comfyui_controlnet_aux")


def main(path, scales):
    sys.path.insert(0, os.path.join(AUX, "src"))
    import numpy as np
    from PIL import Image
    from custom_controlnet_aux.open_pose import body as bodymod

    src = inspect.getsource(bodymod.Body.__call__)
    patched = textwrap.dedent(src).replace("scale_search = [0.5]", "scale_search = %r" % (list(scales),), 1)
    ns = dict(vars(bodymod))
    exec(patched, ns)
    bodymod.Body.__call__ = ns["__call__"]
    model = bodymod.Body(os.path.join(AUX, "ckpts", "lllyasviel", "Annotators", "body_pose_model.pth"))
    img = Image.open(path).convert("RGB")
    arr = np.array(img)[:, :, ::-1].copy()          # OpenPose wants BGR
    candidate, subset = model(arr)
    people = []
    for person in subset:
        kps = []
        for ci in person[:18].astype(int):
            kps.append(None if ci == -1 else [float(candidate[ci][0]), float(candidate[ci][1]), float(candidate[ci][2])])
        people.append({"kps": kps, "parts": int(person[19]), "score": float(person[18])})
    print(json.dumps({"size": list(img.size), "people": people}))


if __name__ == "__main__":
    main(sys.argv[1], [float(s) for s in sys.argv[2:]] or [1.0, 1.5])
