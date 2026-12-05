"""Geometry helpers for the fitted street splat (gs_train_v4.py output), shared by the local top-down map and the
Colab concept render (concept3d.py). numpy only.

    G = load_ply(".../splat.ply")              # dict of arrays (means, sh0, opacity, scales, quats, rest)
    c2w = cameras(".../da3_pred.npz")          # (N,4,4) camera-to-world, OpenCV axes (x right, y down, z fwd)
    R = road_frame(G, c2w)                     # up vector, road plane, camera height, per-view ground frame
"""
import numpy as np

C0 = 0.28209479177387814


def load_ply(path):
    with open(path, "rb") as f:
        names, n = [], 0
        while True:
            line = f.readline().decode("ascii").strip()
            if line.startswith("element vertex"):
                n = int(line.split()[-1])
            elif line.startswith("property float"):
                names.append(line.split()[-1])
            elif line == "end_header":
                break
        arr = np.frombuffer(f.read(n * 4 * len(names)), dtype=np.float32).reshape(n, len(names))
    col = {nm: j for j, nm in enumerate(names)}
    g = lambda *k: arr[:, [col[x] for x in k]]
    rest = [f"f_rest_{j}" for j in range(45)]
    return dict(means=g("x", "y", "z").copy(), sh0=g("f_dc_0", "f_dc_1", "f_dc_2").copy(),
                shN=g(*rest).reshape(n, 3, 15).transpose(0, 2, 1).copy(),
                opacity=arr[:, col["opacity"]].copy(), scales=g("scale_0", "scale_1", "scale_2").copy(),
                quats=g("rot_0", "rot_1", "rot_2", "rot_3").copy())


def save_ply(path, G):
    n = len(G["means"])
    arr = np.concatenate([G["means"], np.zeros((n, 3), np.float32), G["sh0"],
                          G["shN"].transpose(0, 2, 1).reshape(n, 45), G["opacity"][:, None], G["scales"], G["quats"]],
                         1).astype(np.float32)
    names = ["x", "y", "z", "nx", "ny", "nz"] + [f"f_dc_{j}" for j in range(3)] + [f"f_rest_{j}" for j in range(45)] + \
            ["opacity"] + [f"scale_{j}" for j in range(3)] + [f"rot_{j}" for j in range(4)]
    head = "ply\nformat binary_little_endian 1.0\nelement vertex %d\n" % n + \
           "".join(f"property float {nm}\n" for nm in names) + "end_header\n"
    with open(path, "wb") as f:
        f.write(head.encode("ascii"))
        f.write(arr.tobytes())


def cameras(npz_path):
    P = np.load(npz_path)
    E = P["exts"].astype(np.float64)
    w2c = np.tile(np.eye(4), (len(E), 1, 1))
    w2c[:, :3, :4] = E
    return np.linalg.inv(w2c)


def road_frame(G, c2w, seed=0):
    """Road plane fitted (RANSAC) to opaque Gaussians in a corridor under the camera path.

    Returns up (unit, pointing from road to cameras), plane offset d (road: x.up = d), cam_h (median camera height
    above the plane), and per view: ground origin o (camera foot on the road), forward f and right r (unit, in the
    road plane)."""
    cam = c2w[:, :3, 3]
    up0 = -c2w[:, :3, 1].mean(0)
    up0 /= np.linalg.norm(up0)
    X = G["means"].astype(np.float64)
    op = 1 / (1 + np.exp(-G["opacity"]))
    # candidates: opaque, 0.6-3 m below some camera, within 4 m of the path horizontally
    from scipy.spatial import cKDTree
    hcam = cam - np.outer(cam @ up0, up0)
    hX = X - np.outer(X @ up0, up0)
    dist, j = cKDTree(hcam).query(hX)
    below = (cam[j] - X) @ up0
    m = (op > 0.5) & (dist < 4.0) & (below > 0.6) & (below < 3.0)
    Q = X[m]
    rng = np.random.default_rng(seed)
    best = None
    for _ in range(600):
        s = Q[rng.choice(len(Q), 3, replace=False)]
        nrm = np.cross(s[1] - s[0], s[2] - s[0])
        if np.linalg.norm(nrm) < 1e-9:
            continue
        nrm /= np.linalg.norm(nrm)
        if abs(nrm @ up0) < 0.9:
            continue
        inl = np.abs(Q @ nrm - nrm @ s[0]) < 0.06
        if best is None or inl.sum() > best[1].sum():
            best = (nrm, inl)
    Qi = Q[best[1]]
    c = Qi.mean(0)
    up = np.linalg.eigh(np.cov((Qi - c).T))[1][:, 0]
    if up @ up0 < 0:
        up = -up
    d = float(c @ up)
    h = cam @ up - d
    o = cam - np.outer(h, up)
    f = c2w[:, :3, 2] - np.outer(c2w[:, :3, 2] @ up, up)
    f /= np.linalg.norm(f, axis=1, keepdims=True)
    r = np.cross(f, up)          # x right of travel when up is up (right-handed: f x up = right)
    return dict(up=up, d=d, cam_h=float(np.median(h)), cam_h_all=h, o=o, f=f, r=r, n_inliers=int(best[1].sum()),
                n_candidates=int(m.sum()))


def rgb(G):
    return np.clip(G["sh0"] * C0 + 0.5, 0, 1)
