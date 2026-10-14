# Reference projects for SceneForge

Scouted on GitHub (2026-10-13) as prior art for this project (hand-built layered scenes). Read them for ideas, data models, pitfalls and
code worth adapting; check each licence before copying anything.

These are also the leads Agent Manager's **Scouted Repos** pipeline works on **when this repo is the active project**: it
only picks up leads whose "Relevant to" tag is exactly `sceneforge` (this repo's directory name) in the shared index
`UsefulProjectIndex/INDEX.md`. To add one, add a table row and a matching `### org/repo` note there, tagged with that name:

    | [org/repo](https://github.com/org/repo) | github | what it is | sceneforge -- why it matters here | lead |

## References

### [danielgatis/rembg](https://github.com/danielgatis/rembg)

Background removal tool (we use its isnet-anime model).

**Why it matters here:** Our cut-out engine: options for other models, alpha matting and batch handling.

### [ZhengPeng7/BiRefNet](https://github.com/ZhengPeng7/BiRefNet)

High-resolution dichotomous image segmentation.

**Why it matters here:** Higher-quality cut-outs than isnet for fine detail (fur, horns, whip cords).

### [bcmi/libcom](https://github.com/bcmi/libcom)

Image composition toolbox: harmonization, shadow generation, object placement.

**Why it matters here:** Direct answer to SceneForge's weakest step: making pasted sprites match the backdrop (colour, lighting, shadows).
