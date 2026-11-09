"""Single-person pose skeletons (COCO-18, normalised) that PromptForge turns into ControlNet guidance.

Without a skeleton PromptForge's two-character mode (regional prompts, A left / B right) lets the
two figures fuse into one. A pose names where each person stands, so a shot with `pose: "whip_over_cower"`
sends PromptForge `skeleton.people` and the two roles keep their own bodies. People are listed LEFT
to RIGHT on screen: the first role of the shot is person A (left), the second person B (right).

Coordinates are fractions of the canvas (0..1), y down, in COCO-18 order (OpenPose naming: the
person's own right/left, so "r_" points sit on the viewer's left for a figure facing the camera).
"""

ORDER = ["nose", "neck", "r_sho", "r_elb", "r_wri", "l_sho", "l_elb", "l_wri", "r_hip", "r_knee", "r_ank",
         "l_hip", "l_knee", "l_ank", "r_eye", "l_eye", "r_ear", "l_ear"]


def _person(**pts):
    missing = [k for k in ORDER if k not in pts]
    if missing:
        raise ValueError("pose person is missing joints: %s" % ", ".join(missing))
    flat = []
    for k in ORDER:
        x, y = pts[k]
        flat += [round(x, 4), round(y, 4), 1.0]
    return flat


def _face(nose, dx=0.012, dy=0.012):
    """Eyes and ears around a nose point (a head seen from the front)."""
    x, y = nose
    return {"r_eye": (x - dx, y - dy), "l_eye": (x + dx, y - dy), "r_ear": (x - 2.2 * dx, y), "l_ear": (x + 2.2 * dx, y)}


def _standing(cx, scale=1.0, **over):
    """A relaxed front-facing standing figure centred on x=cx, ~0.76 of the canvas high."""
    s = scale
    top = 0.12
    nose = (cx, top + 0.02)
    p = {"nose": nose, "neck": (cx, top + 0.12 * s),
         "r_sho": (cx - 0.045 * s, top + 0.13 * s), "r_elb": (cx - 0.06 * s, top + 0.26 * s), "r_wri": (cx - 0.055 * s, top + 0.38 * s),
         "l_sho": (cx + 0.045 * s, top + 0.13 * s), "l_elb": (cx + 0.06 * s, top + 0.26 * s), "l_wri": (cx + 0.055 * s, top + 0.38 * s),
         "r_hip": (cx - 0.03 * s, top + 0.38 * s), "r_knee": (cx - 0.035 * s, top + 0.56 * s), "r_ank": (cx - 0.04 * s, top + 0.76 * s),
         "l_hip": (cx + 0.03 * s, top + 0.38 * s), "l_knee": (cx + 0.035 * s, top + 0.56 * s), "l_ank": (cx + 0.04 * s, top + 0.76 * s)}
    p.update(_face(nose))
    p.update(over)
    return p


def _cowering(cx):
    """Crouched with both arms raised to shield the head."""
    nose = (cx, 0.50)
    p = {"nose": nose, "neck": (cx, 0.57), "r_sho": (cx - 0.05, 0.58), "r_elb": (cx - 0.075, 0.50), "r_wri": (cx - 0.045, 0.40),
         "l_sho": (cx + 0.05, 0.58), "l_elb": (cx + 0.075, 0.50), "l_wri": (cx + 0.045, 0.40),
         "r_hip": (cx - 0.035, 0.74), "r_knee": (cx - 0.075, 0.82), "r_ank": (cx - 0.05, 0.92),
         "l_hip": (cx + 0.035, 0.74), "l_knee": (cx + 0.075, 0.82), "l_ank": (cx + 0.05, 0.92)}
    p.update(_face(nose, 0.010, 0.010))
    return p


# --- action poses for crowd sprites ----------------------------------------------------------------------------------
# Sprites are generated on a PORTRAIT canvas (gen.sprite_spec: 896x1152), and pose coordinates are fractions of the canvas, so a pose
# drawn in landscape fractions (StoryForge's 1344x768) comes out far too narrow and tall (stand: shoulder span 9% of the figure's height
# instead of ~23%). The action poses below are therefore authored in HEIGHT UNITS (1.0 = canvas height, so x and y are the same length)
# and x is converted to a canvas fraction with _ASPECT. A real standing figure is ~0.73 high nose-to-ankle with a shoulder span ~0.17.
# The three older poses above are left exactly as they were (a golden test pins them).
SPRITE_W, SPRITE_H = 896, 1152
_ASPECT = SPRITE_H / SPRITE_W

_EYES = ((-0.016, -0.012), (0.016, -0.012))     # r_eye, l_eye relative to the nose, in height units (a head seen from the front)
_EARS = ((-0.038, 0.0), (0.038, 0.0))


def _figure(cx, j, eyes=_EYES, ears=_EARS):
    """18-joint dict from 14 body joints given as (dx, y): dx in height units from cx, y a canvas fraction. Face joints come from the nose."""
    out = {k: (cx + dx * _ASPECT, y) for k, (dx, y) in j.items()}
    nx, ny = j["nose"]
    for name, (ex, ey) in zip(("r_eye", "l_eye", "r_ear", "l_ear"), eyes + ears):
        out[name] = (cx + (nx + ex) * _ASPECT, ny + ey)
    return out


def _club_swing():
    """Attacker mid-swing: one arm raised high holding a club overhead, the other arm flung back, torso leaning forward (toward the
    viewer's left), front foot forward. Mirror it with the scene layer's flip."""
    return _figure(0.5, {
        "nose": (-0.07, 0.18), "neck": (-0.05, 0.245), "r_sho": (-0.13, 0.265), "l_sho": (0.03, 0.255),
        "l_elb": (0.10, 0.15), "l_wri": (0.07, 0.03), "r_elb": (-0.22, 0.39), "r_wri": (-0.19, 0.51),
        "r_hip": (-0.02, 0.50), "l_hip": (0.08, 0.49), "r_knee": (-0.10, 0.68), "r_ank": (-0.16, 0.89),
        "l_knee": (0.12, 0.69), "l_ank": (0.20, 0.89)})


def _kick():
    """Attacker kicking something on the ground: one leg raised and extended forward (ankle clearly above the standing knee), arms out
    for balance. Centred right of the canvas middle because the kicking leg reaches far to the viewer's left."""
    return _figure(0.58, {
        "nose": (0.02, 0.17), "neck": (0.015, 0.245), "r_sho": (-0.07, 0.26), "l_sho": (0.10, 0.25),
        "r_elb": (-0.17, 0.30), "r_wri": (-0.24, 0.25), "l_elb": (0.20, 0.30), "l_wri": (0.26, 0.24),
        "r_hip": (-0.04, 0.50), "l_hip": (0.06, 0.50), "r_knee": (-0.18, 0.57), "r_ank": (-0.40, 0.58),
        "l_knee": (0.08, 0.69), "l_ank": (0.08, 0.89)})


def _fist_raised():
    """Jeering or shouting stance: one fist raised above the head, the other arm down, feet apart."""
    return _figure(0.5, {
        "nose": (0.0, 0.16), "neck": (0.0, 0.225), "r_sho": (-0.085, 0.245), "l_sho": (0.085, 0.245),
        "l_elb": (0.17, 0.17), "l_wri": (0.15, 0.06), "r_elb": (-0.115, 0.39), "r_wri": (-0.10, 0.52),
        "r_hip": (-0.05, 0.50), "l_hip": (0.05, 0.50), "r_knee": (-0.07, 0.69), "r_ank": (-0.09, 0.89),
        "l_knee": (0.09, 0.69), "l_ank": (0.11, 0.89)})


def _curled_ground():
    """The victim: down on the ground on their side in the lower part of the canvas, head at the left, knees drawn up, both arms over the
    head. Wide, not tall. Both shoulders and both hips are listed one above the other so the pose reads as a body on its side, and the
    face joints are stacked (the head is turned sideways)."""
    return _figure(0.5, {
        "nose": (-0.27, 0.71), "neck": (-0.21, 0.74), "r_sho": (-0.19, 0.69), "l_sho": (-0.18, 0.785),
        "r_elb": (-0.28, 0.65), "r_wri": (-0.32, 0.70), "l_elb": (-0.26, 0.80), "l_wri": (-0.31, 0.75),
        "r_hip": (0.00, 0.72), "l_hip": (0.01, 0.80), "r_knee": (-0.13, 0.66), "r_ank": (0.01, 0.71),
        "l_knee": (-0.12, 0.77), "l_ank": (0.02, 0.82)},
        eyes=((-0.015, -0.025), (-0.015, 0.015)), ears=((0.035, -0.04), (0.035, 0.035)))


def _lounge_sit():
    """Lounging on a heap of sacks: seated low, torso leaning back to the viewer's right, one hand behind the head, one forearm
    resting on a raised knee, legs out to the viewer's left. Wide for its height."""
    return _figure(0.45, {
        "nose": (0.14, 0.39), "neck": (0.13, 0.46), "r_sho": (0.07, 0.485), "l_sho": (0.20, 0.47),
        "l_elb": (0.27, 0.38), "l_wri": (0.17, 0.33), "r_elb": (0.01, 0.58), "r_wri": (-0.10, 0.60),
        "r_hip": (0.02, 0.64), "l_hip": (0.10, 0.63), "r_knee": (-0.14, 0.56), "r_ank": (-0.20, 0.78),
        "l_knee": (-0.10, 0.68), "l_ank": (-0.30, 0.80)})


def _leap():
    """A pounce, mid-air: body stretched diagonally across the frame, head and both arms reaching out to the viewer's left, legs bent and
    trailing behind to the right, no foot on the ground. Mirror it with the scene layer's flip."""
    return _figure(0.52, {
        "nose": (-0.16, 0.355), "neck": (-0.09, 0.37), "r_sho": (-0.13, 0.41), "l_sho": (-0.05, 0.33),
        "r_elb": (-0.24, 0.43), "r_wri": (-0.33, 0.40), "l_elb": (-0.17, 0.30), "l_wri": (-0.27, 0.27),
        "r_hip": (0.03, 0.53), "l_hip": (0.10, 0.46), "r_knee": (0.17, 0.60), "r_ank": (0.26, 0.52),
        "l_knee": (0.21, 0.47), "l_ank": (0.30, 0.40)})


def _get_up():
    """Climbing back to their feet: one foot planted forward (viewer's left), the other knee still on the floor, one hand pressed on the
    floor, the other pushing off the forward knee, torso hunched forward over the legs."""
    return _figure(0.5, {
        "nose": (-0.10, 0.40), "neck": (-0.07, 0.46), "r_sho": (-0.15, 0.48), "l_sho": (0.01, 0.47),
        "r_elb": (-0.21, 0.67), "r_wri": (-0.22, 0.86), "l_elb": (-0.03, 0.59), "l_wri": (-0.07, 0.69),
        "r_hip": (0.04, 0.62), "l_hip": (0.11, 0.63), "r_knee": (-0.08, 0.70), "r_ank": (-0.14, 0.88),
        "l_knee": (0.13, 0.86), "l_ank": (0.29, 0.89)})


# --- run cycle ------------------------------------------------------------------------------------------------------------------------
# A figure running toward the viewer's RIGHT in side view, as joint-angle math rather than eight hand-placed poses: fixed segment lengths and
# forward kinematics, so every frame of a cycle is the same body and the cycle closes on itself (frame i + 4 is frame i with the legs swapped).
# Heights units like the other action poses (1.0 = canvas height). Angles are from the downward vertical, forward (viewer's right) positive.
import math as _math

_THIGH, _SHIN, _UPPER_ARM, _FOREARM = 0.19, 0.20, 0.14, 0.13
_LEAN_DEG, _TORSO = 12.0, 0.255
RUN_FRAMES = 8
_RUN_GROUND = 0.89        # the lowest ankle of the whole cycle sits here, like club_swing


def _limb(origin, length, deg):
    """The end of a segment of `length` hanging at `deg` from the vertical (forward positive), y growing downward."""
    a = _math.radians(deg)
    return (origin[0] + length * _math.sin(a), origin[1] + length * _math.cos(a))


def _run_raw(phase):
    """One stride phase (0 <= phase < 1) as {joint: (dx height units from the hip centre, y)} before the cycle-wide ground shift."""
    hip_y = 0.50 + 0.025 * _math.cos(4 * _math.pi * phase)          # highest in flight (phase 0.25, 0.75), lowest at mid stance
    hip = (0.0, hip_y)
    lean = _math.radians(_LEAN_DEG)
    neck = (hip[0] + _TORSO * _math.sin(lean), hip[1] - _TORSO * _math.cos(lean))
    j = {"nose": (neck[0] + 0.04, neck[1] - 0.065), "neck": neck,
         "r_sho": (neck[0] - 0.01, neck[1] + 0.012), "l_sho": (neck[0] + 0.012, neck[1] + 0.015),
         "r_hip": hip, "l_hip": hip}
    for side, offset in (("r", 0.0), ("l", 0.5)):
        leg = (phase + offset) % 1.0
        thigh = 40.0 * _math.sin(2 * _math.pi * leg)
        flex = 20.0 + 80.0 * ((1 + _math.cos(2 * _math.pi * (leg - 0.02))) / 2) ** 2
        knee = _limb(hip, _THIGH, thigh)
        j[side + "_knee"] = knee
        j[side + "_ank"] = _limb(knee, _SHIN, thigh - flex)
        arm = (phase + offset + 0.5) % 1.0                           # each arm swings opposite to the same-side leg
        upper = 40.0 * _math.sin(2 * _math.pi * arm)
        sho = j[side + "_sho"]
        elbow = _limb(sho, _UPPER_ARM, upper)
        j[side + "_elb"] = elbow
        j[side + "_wri"] = _limb(elbow, _FOREARM, upper + 85.0)
    return j


def _run_shift():
    """The one y shift that puts the lowest ankle of the whole cycle on the ground line, so frames register against each other."""
    low = max(_run_raw(i / RUN_FRAMES)[s + "_ank"][1] for i in range(RUN_FRAMES) for s in "rl")
    return _RUN_GROUND - low


def _run(i):
    """Frame i of the 8-frame run cycle: one person, 18 joints."""
    j = _run_raw(i / RUN_FRAMES)
    dy = _run_shift()
    return _figure(0.5, {k: (x, y + dy) for k, (x, y) in j.items()},
                   eyes=((-0.016, -0.014), (-0.002, -0.014)), ears=((-0.05, -0.002), (-0.065, -0.002)))


POSES = {
    # One person, front-facing, centred: pins a lone sprite to a single body (no companions).
    "stand": [_standing(0.5)],
    "cower": [_cowering(0.5)],
    # standing with one arm raised high (a whip, a torch)
    "arm_up": [_standing(0.5, l_elb=(0.61, 0.20), l_wri=(0.65, 0.08))],
    # action poses (portrait-authored, see above): attackers and the victim of a crowd scene
    "club_swing": [_club_swing()],
    "kick": [_kick()],
    "fist_raised": [_fist_raised()],
    "curled_ground": [_curled_ground()],
    # granary sequence: lounging on sacks, a mid-air pounce, climbing back to the feet
    "lounge_sit": [_lounge_sit()],
    "leap": [_leap()],
    "get_up": [_get_up()],
}
# a run cycle for movement animation: generate all eight with the same character, seed and prompt, then play them as a flipbook
POSES.update({"run_%d" % i: [_run(i)] for i in range(RUN_FRAMES)})


def names():
    return sorted(POSES)


def people(name):
    """`skeleton.people` for PromptForge: one {pose_keypoints_2d} per person."""
    if name not in POSES:
        raise KeyError(name)
    return [{"pose_keypoints_2d": _person(**p)} for p in POSES[name]]
