"""Shared helpers for the jet data pack: model loading, part matrices, preview rendering.

Model JSON schema (units = real-world meters):
{
  "id": "f15",                       # lowercase a-z0-9_ only
  "name": "F-15 Eagle",
  "country": "USA",
  "stats": {"max_kmh": 2650, "cruise_kmh": 1800, "accel": 18, "turn": 40,
            "roll_ticks": 24, "stall_kmh": 300, "takeoff_kmh": 320},
  "exhausts": [[x, y, z], ...],      # engine nozzle centers (afterburner flames)
  "parts": [
    {"from": [x1, y1, z1], "to": [x2, y2, z2], "block": "minecraft:light_gray_concrete",
     "rotate": [rx, ry, rz],        # optional, degrees, about the box center, applied Z then X then Y
     "mirror": true}                # optional: also add a copy mirrored to the other side (x -> -x)
  ]
}
Rotation signs: on a +x (left) part, positive ry sweeps its outer end BACKWARD; positive rz tilts its
outer end UP (dihedral); positive rx tilts the front end DOWN. "mirror" negates x, ry and rz for the copy,
so you only describe the left (+x) side and the right side comes out symmetric.
Vehicle types (top-level "type"): "jet" (default), "car", "tank".
  "scale": blocks per meter (default 0.6 for jets; use 0.8 for cars, 0.7 for tanks).
  "pivot_y": blocks above the seat point where the model's y=0 sits (default 0.4 for jets, 0 for car/tank).
  car/tank: y=0 is the driver's seat cushion; tire/track bottoms at "ground_y" (meters, negative).
  tank: parts with "group": "turret" turn with the turret around the vertical axis through
        "turret_pivot": [x, z] (meters). "muzzle": [x, y, z] = gun barrel tip at turret yaw 0.
  car stats:  {"max_kmh", "accel", "turn", "reverse_kmh", "brake"}
  tank stats: {"max_kmh", "accel", "turn", "reverse_kmh", "brake", "turret_turn", "reload_ticks"}
Axes: +x = the vehicle's LEFT side, +y = up, +z = forward (nose). Fuselage centerline is the line x=0,y=0.
z=0 is the pilot seat. Models should be left/right symmetric about x=0.
"""
import json, math
import numpy as np

SCALE = 0.6          # meters -> blocks
CENTER_Y = 0.4       # blocks: fuselage centerline height above the root entity (pilot's seat point)

def rot_x(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])

def rot_y(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])

def rot_z(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])

def part_rotation(part):
    rx, ry, rz = [math.radians(v) for v in part.get("rotate", [0, 0, 0])]
    return rot_y(ry) @ rot_x(rx) @ rot_z(rz)

def part_box(part):
    a = np.array(part["from"], float)
    b = np.array(part["to"], float)
    lo, hi = np.minimum(a, b), np.maximum(a, b)
    return lo, hi

def vtype(model):
    return model.get("type", "jet")

def scale_of(model):
    return float(model.get("scale", 0.6 if vtype(model) == "jet" else 0.8))

def pivot_of(model):
    return float(model.get("pivot_y", CENTER_Y if vtype(model) == "jet" else 0.0))

def part_matrix(part, roll_deg=0.0, scale=None, pivot_y=None, origin=(0.0, 0.0)):
    """4x4 display transformation (in blocks) for this part at the given roll angle.
    Unit cube [0,1]^3 -> placed, sized, rotated box, then rolled about the centerline.
    origin = (x, z) in meters subtracted first (used for turret parts: pivot-relative)."""
    SCALE = scale if scale is not None else 0.6
    CY = pivot_y if pivot_y is not None else CENTER_Y
    lo, hi = part_box(part)
    lo = lo - np.array([origin[0], 0, origin[1]])
    hi = hi - np.array([origin[0], 0, origin[1]])
    size = (hi - lo) * SCALE
    center = (lo + hi) / 2 * SCALE + np.array([0, CY, 0])
    R = part_rotation(part)
    M = np.eye(4)
    M[:3, :3] = R @ np.diag(size)
    M[:3, 3] = center - R @ (size / 2)
    pivot = np.array([0, CY, 0])
    Rr = np.eye(4)
    Rr[:3, :3] = rot_z(math.radians(roll_deg))
    T1, T2 = np.eye(4), np.eye(4)
    T1[:3, 3] = pivot
    T2[:3, 3] = -pivot
    return T1 @ Rr @ T2 @ M

def model_part_matrix(model, part, roll_deg=0.0, turret_yaw_deg=0.0):
    """Matrix as rendered in-world relative to the root, including turret yaw (for previews)."""
    sc, py = scale_of(model), pivot_of(model)
    if part.get("group") == "turret":
        px, pz = model["turret_pivot"]
        M = part_matrix(part, 0, sc, py, (px, pz))
        R = np.eye(4); R[:3, :3] = rot_y(math.radians(turret_yaw_deg))
        T = np.eye(4); T[:3, 3] = [px * sc, 0, pz * sc]
        return T @ R @ M
    return part_matrix(part, roll_deg, sc, py)

def part_corners(part, roll_deg=0.0, model=None, turret_yaw_deg=0.0):
    M = model_part_matrix(model, part, roll_deg, turret_yaw_deg) if model else part_matrix(part, roll_deg)
    pts = np.array([[x, y, z, 1] for x in (0, 1) for y in (0, 1) for z in (0, 1)], float)
    return (M @ pts.T).T[:, :3]

def validate(model):
    errs = []
    import re
    if not re.fullmatch(r"[a-z0-9_]+", model.get("id", "")):
        errs.append("bad id")
    for k in ("name", "stats", "parts") + (("exhausts",) if vtype(model) == "jet" else ()):
        if k not in model:
            errs.append(f"missing {k}")
    st = model.get("stats", {})
    need = {"jet": ("max_kmh", "cruise_kmh", "accel", "turn", "roll_ticks", "stall_kmh", "takeoff_kmh"),
            "car": ("max_kmh", "accel", "turn", "reverse_kmh", "brake"),
            "tank": ("max_kmh", "accel", "turn", "reverse_kmh", "brake", "turret_turn", "reload_ticks")}
    if vtype(model) not in need:
        errs.append("type must be jet/car/tank")
        return errs
    if vtype(model) != "jet":
        if not isinstance(model.get("ground_y"), (int, float)):
            errs.append("ground_y missing")
    if vtype(model) == "tank":
        if not (isinstance(model.get("turret_pivot"), list) and len(model["turret_pivot"]) == 2):
            errs.append("turret_pivot [x,z] missing")
        if not (isinstance(model.get("muzzle"), list) and len(model["muzzle"]) == 3):
            errs.append("muzzle [x,y,z] missing")
        if not any(p.get("group") == "turret" for p in model.get("parts", [])):
            errs.append("tank has no turret parts")
    for k in need[vtype(model)]:
        if not isinstance(st.get(k), (int, float)):
            errs.append(f"stats.{k} missing/not number")
    parts = model.get("parts", [])
    if not (20 <= len(parts) <= 90):
        errs.append(f"part count {len(parts)} outside 20..90")
    if vtype(model) != "jet" and parts:
        lo_y = min(min(p["from"][1], p["to"][1]) for p in parts)
        if abs(lo_y - model.get("ground_y", lo_y)) > 0.15:
            errs.append(f"lowest part y {lo_y:.2f} should equal ground_y {model.get('ground_y')}")
    for i, p in enumerate(parts):
        lo, hi = part_box(p)
        if np.any(hi - lo <= 0):
            errs.append(f"part {i} has zero/negative size")
        if not str(p.get("block", "")).startswith("minecraft:"):
            errs.append(f"part {i} block must be minecraft:...")
        if p.get("group") not in (None, "hull", "turret"):
            errs.append(f"part {i} group must be hull or turret")
        if "rotate" in p and len(p["rotate"]) != 3:
            errs.append(f"part {i} rotate must be [rx,ry,rz]")
    return errs

def expand(model):
    """Return a copy of the model with mirrored parts/exhausts expanded."""
    out = dict(model)
    parts = []
    for p in model["parts"]:
        q = {k: v for k, v in p.items() if k != "mirror"}
        parts.append(q)
        if p.get("mirror"):
            m = dict(q)
            m["from"] = [-p["from"][0], p["from"][1], p["from"][2]]
            m["to"] = [-p["to"][0], p["to"][1], p["to"][2]]
            if "rotate" in p:
                rx, ry, rz = p["rotate"]
                m["rotate"] = [rx, -ry, -rz]
            parts.append(m)
    out["parts"] = parts
    return out

def load(path):
    with open(path) as f:
        return expand(json.load(f))

def model_bounds(model, roll_deg=0.0, turret_yaw_deg=0.0):
    pts = np.vstack([part_corners(p, roll_deg, model, turret_yaw_deg) for p in model["parts"]])
    return pts.min(0), pts.max(0)

COLORS = {
    "white": "#e9ecec", "light_gray": "#9d9d97", "gray": "#474f52", "black": "#1d1d21",
    "brown": "#835432", "red": "#b02e26", "orange": "#f9801d", "yellow": "#fed83d",
    "lime": "#80c71f", "green": "#5e7c16", "cyan": "#169c9c", "light_blue": "#3ab3da",
    "blue": "#3c44aa", "purple": "#8932b8", "magenta": "#c74ebd", "pink": "#f38baa",
}

def block_color(block):
    b = block.replace("minecraft:", "")
    if "glass" in b:
        if "tinted" in b:
            return "#2b2730", 0.6
        for k, v in COLORS.items():
            if b.startswith(k + "_"):
                return v, 0.45
        return "#c8e6f0", 0.4
    for k in sorted(COLORS, key=len, reverse=True):
        if b.startswith(k + "_"):
            return COLORS[k], 1.0
    special = {"iron_block": "#d8d8d8", "netherite_block": "#433f42", "polished_blackstone": "#353038",
               "smooth_stone": "#9e9e9e", "deepslate_tiles": "#363639", "polished_deepslate": "#484849",
               "coal_block": "#121212", "redstone_lamp": "#c08f4f", "sea_lantern": "#acc8be",
               "polished_andesite": "#848686", "andesite": "#888888", "stone": "#7d7d7d",
               "tuff": "#6c6d66", "polished_tuff": "#626862", "calcite": "#dfe0dc",
               "light_weighted_pressure_plate": "#f5d74b", "obsidian": "#0f0b19",
               "blackstone": "#2a2328", "cobbled_deepslate": "#4d4d50", "magma_block": "#8e3f14", "smooth_sandstone": "#e0d6aa", "sandstone": "#dbd3a0"}
    return special.get(b, "#888888"), 1.0

def render(model, out_png, roll_deg=0.0, turret_yaw_deg=0.0):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    faces_idx = [(0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5)]
    views = [("Top (nose to the right)", 90, -90), ("Side, from the jet's right (nose right)", 0, -90),
             ("Front (looking at the nose)", 0, 0), ("3/4 view", 25, -55)]
    fig = plt.figure(figsize=(14, 11))
    lo, hi = model_bounds(model, roll_deg, turret_yaw_deg)
    span = (hi - lo).max() / 2
    mid = (hi + lo) / 2
    for i, (title, elev, azim) in enumerate(views):
        ax = fig.add_subplot(2, 2, i + 1, projection="3d")
        polys, cols = [], []
        for p in model["parts"]:
            c = part_corners(p, roll_deg, model, turret_yaw_deg)
            # plot in (z, x, y) so that forward is the plot's x axis and up is plot z
            c = c[:, [2, 0, 1]]
            color, alpha = block_color(p["block"])
            for f in faces_idx:
                polys.append([c[j] for j in f])
                cols.append(matplotlib.colors.to_rgba(color, alpha))
        pc = Poly3DCollection(polys, facecolors=cols, edgecolors=(0, 0, 0, 0.35), linewidths=0.3)
        ax.add_collection3d(pc)
        m = mid[[2, 0, 1]]
        ax.set_xlim(m[0] - span, m[0] + span)
        ax.set_ylim(m[1] - span, m[1] + span)
        ax.set_zlim(m[2] - span, m[2] + span)
        ax.set_box_aspect((1, 1, 1))
        ax.view_init(elev=elev, azim=azim)
        if hasattr(ax, "set_proj_type"):
            ax.set_proj_type("ortho")
        ax.set_title(title)
        ax.set_xlabel("forward (z)")
        ax.set_ylabel("left (x)")
        ax.set_zlabel("up (y)")
    fig.suptitle(f"{model['name']}  ({len(model['parts'])} parts, roll {roll_deg:.0f}, turret {turret_yaw_deg:.0f} deg)  "
                 f"length {(hi-lo)[2]:.1f} blocks, span {(hi-lo)[0]:.1f} blocks")
    fig.tight_layout()
    fig.savefig(out_png, dpi=80)
    plt.close(fig)

if __name__ == "__main__":
    import sys
    m = load(sys.argv[1])
    e = validate(m)
    print("validation:", "OK" if not e else e)
    out = sys.argv[2] if len(sys.argv) > 2 else sys.argv[1].replace(".json", ".png")
    roll = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0
    tyaw = float(sys.argv[4]) if len(sys.argv) > 4 else 0.0
    render(m, out, roll, tyaw)
    print("wrote", out)
