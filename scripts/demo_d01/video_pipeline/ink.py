"""AI registration, bounded internal-line blending and semantic finger boundaries."""

import cv2
import numpy as np
from scipy import sparse
from scipy.ndimage import distance_transform_edt
from scipy.spatial import cKDTree


def contours(mask):
    items, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    return sorted([c for c in items if cv2.contourArea(c) > 20], key=lambda c: c[:, :, 0].mean())


def register_ink(raw, inside, resolution, *, diagnostic=False):
    """Remove the AI silhouette in SOURCE space, then register its internal marks."""
    n = len(raw)
    src, dst = contours(raw < 180), contours(inside)
    if not src or not dst:
        raise ValueError("AI image or projected model has no usable hand contour")
    # Discard tiny closed nails and creases when identifying the hand components.
    largest = max(cv2.contourArea(c) for c in src)
    src = [c for c in src if cv2.contourArea(c) > largest * 0.04]
    pairs = (
        list(zip(src, dst, strict=False))
        if len(src) == len(dst)
        else [(np.concatenate(src), np.concatenate(dst))]
    )
    result = np.full_like(raw, 255)
    records = []
    for source, target in pairs:
        x, y = source[:, 0, :].astype(float), target[:, 0, :].astype(float)
        sx, sy, sw, sh = cv2.boundingRect(source)
        tx, ty, tw, th = cv2.boundingRect(target)
        mat = np.array([[tw / sw, 0.0, tx - sx * tw / sw], [0.0, th / sh, ty - sy * th / sh]])
        design = np.c_[x, np.ones(len(x))]
        tree = cKDTree(y)
        for _ in range(30):
            fitted = design @ mat.T
            _, nearest = tree.query(fitted)
            _, reverse = cKDTree(fitted).query(y)
            xx = np.vstack([design, design[reverse]])
            yy = np.vstack([y[nearest], y])
            keep = np.linalg.norm(xx @ mat.T - yy, axis=1) < n * 0.04
            if keep.sum() < 8:
                raise ValueError("AI contour could not be registered")
            update = np.linalg.lstsq(xx[keep], yy[keep], rcond=None)[0].T
            if abs(update - mat).max() < 1e-5:
                break
            mat = update
        if np.linalg.det(mat[:, :2]) <= 0:
            raise ValueError("AI registration would reflect or collapse a hand")
        distances, _ = tree.query(design @ mat.T)
        record = {
            "affine": mat.tolist(),
            "mean_svg_units": float(distances.mean() / resolution),
            "p95_svg_units": float(np.quantile(distances, 0.95) / resolution),
        }
        record["pose_drift"] = record["p95_svg_units"] > 15
        if record["pose_drift"] and not diagnostic:
            raise ValueError("AI pose drift exceeds 15 SVG units; review this key before rendering")
        support = np.zeros_like(raw)
        cv2.drawContours(support, [source], -1, 1, cv2.FILLED)
        # Keep true holes in the posed hands. Locate matching enclosed white
        # regions through the affine map, not by deleting every white palm/nail.
        model_mask = np.zeros_like(raw)
        cv2.drawContours(model_mask, [target], -1, 1, cv2.FILLED)
        holes = (model_mask > 0) & ~inside
        count, labels, stats, centers = cv2.connectedComponentsWithStats(holes.astype(np.uint8), 8)
        _, white_labels = cv2.connectedComponents((raw > 180).astype(np.uint8), 8)
        background = white_labels[0, 0]
        inverse = cv2.invertAffineTransform(mat)
        for i in range(1, count):
            if stats[i, cv2.CC_STAT_AREA] < 10 * resolution**2:
                continue
            p = inverse @ np.r_[centers[i], 1]
            px, py = np.rint(p).astype(int)
            if 0 <= px < n and 0 <= py < n:
                label = white_labels[py, px]
                if label not in (0, background):
                    support[white_labels == label] = 0
        distance = cv2.distanceTransform(support, cv2.DIST_L2, 5)
        local = np.where(distance > max(3, 2.5 * resolution), raw, 255).astype(np.uint8)
        result = np.minimum(result, cv2.warpAffine(local, mat, (n, n), borderValue=255))
        records.append(record)
    result[~inside] = 255
    return result, records


def blend(a, b, weight, inside, resolution):
    """Residual flow is bounded and cannot move the model contour or palm texture."""
    if weight <= 0:
        return (a < 180) & inside
    if weight >= 1:
        return (b < 180) & inside
    n = len(a)
    small = min(384, n)

    def feature(value):
        mask = cv2.resize(
            (value < 180).astype(np.uint8), (small, small), interpolation=cv2.INTER_NEAREST
        )
        dist = cv2.distanceTransform(1 - mask, cv2.DIST_L2, 5)
        return np.uint8(np.exp(-dist / 3) * 255)

    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    forward = dis.calc(feature(a), feature(b), None)
    backward = dis.calc(feature(b), feature(a), None)
    flows = []
    for flow in (forward, backward):
        flow = cv2.resize(flow, (n, n)) * n / small
        length = np.linalg.norm(flow, axis=2)
        flow *= np.minimum(1, 4 * resolution / np.maximum(length, 1e-6))[:, :, None]
        flows.append(flow)
    y, x = np.mgrid[:n, :n].astype(np.float32)
    aa = cv2.remap(
        a,
        x + weight * flows[1][:, :, 0],
        y + weight * flows[1][:, :, 1],
        cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=255,
    )
    bb = cv2.remap(
        b,
        x + (1 - weight) * flows[0][:, :, 0],
        y + (1 - weight) * flows[0][:, :, 1],
        cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=255,
    )
    return (aa * (1 - weight) + bb * weight < 160) & inside


def thin(mask):
    """Zhang–Suen thinning using core NumPy/OpenCV; opencv-contrib is unnecessary."""
    image = np.pad(mask.astype(bool), 1)
    for _ in range(256):
        changed = False
        for phase in (0, 1):
            p = [
                image[:-2, 1:-1],
                image[:-2, 2:],
                image[1:-1, 2:],
                image[2:, 2:],
                image[2:, 1:-1],
                image[2:, :-2],
                image[1:-1, :-2],
                image[:-2, :-2],
            ]
            count = sum(v.astype(np.uint8) for v in p)
            transitions = sum((~p[i] & p[(i + 1) % 8]).astype(np.uint8) for i in range(8))
            if phase == 0:
                preserve = (p[0] & p[2] & p[4]) | (p[2] & p[4] & p[6])
            else:
                preserve = (p[0] & p[2] & p[6]) | (p[0] & p[4] & p[6])
            erase = image[1:-1, 1:-1] & (count >= 2) & (count <= 6) & (transitions == 1) & ~preserve
            if erase.any():
                image[1:-1, 1:-1][erase] = False
                changed = True
        if not changed:
            break
    return image[1:-1, 1:-1]


def chains(mask, resolution):
    y, x = np.nonzero(thin(mask))
    points = set(zip(y.tolist(), x.tolist(), strict=False))
    graph = {}
    for y, x in points:
        graph[y, x] = [
            (y + dy, x + dx)
            for dy in (-1, 0, 1)
            for dx in (-1, 0, 1)
            if (dy or dx)
            and (y + dy, x + dx) in points
            and not (dx and dy and ((y, x + dx) in points or (y + dy, x) in points))
        ]
    edges = {tuple(sorted((a, b))) for a, neighbors in graph.items() for b in neighbors}
    paths = []

    def walk(a, b):
        path = [a, b]
        edges.remove(tuple(sorted((a, b))))
        while len(graph[b]) == 2:
            options = [c for c in graph[b] if tuple(sorted((b, c))) in edges]
            if not options:
                break
            a, b = b, options[0]
            edges.remove(tuple(sorted((a, b))))
            path.append(b)
        return path

    for a in sorted(graph):
        if len(graph[a]) != 2:
            for b in sorted(graph[a]):
                if tuple(sorted((a, b))) in edges:
                    paths.append(walk(a, b))
    while edges:
        paths.append(walk(*min(edges)))
    result = []
    for path in paths:
        xy = np.array([[x + 0.5, y + 0.5] for y, x in path]) / resolution
        if len(xy) > 3 and np.linalg.norm(np.diff(xy, axis=0), axis=1).sum() >= 1.8:
            result.append(xy)
    return result


class FingerBoundaries:
    def __init__(self, projector):
        self.projector = projector
        names = ["thumb", "index", "middle", "ring", "pinky", "palm"]
        self.labels, self.near = [], []
        for h, faces in enumerate(projector.faces):
            self.labels.extend(
                names.index(str(r)) for r in projector.scene.hands[h].guard.face_regions
            )
            rows = np.repeat(np.arange(len(faces)), 3)
            incidence = sparse.csr_matrix(
                (np.ones(len(rows), np.int16), (rows, faces.ravel())),
                shape=(len(faces), len(projector.scene.vertices(h))),
            )
            adjacency = (incidence @ incidence.T).astype(bool).astype(np.int16)
            self.near.append(((adjacency @ adjacency) > 0).tocsr())
        self.labels = np.asarray(self.labels)

    def paths(self, buffer):
        gid = buffer.gid
        labels = self.labels[np.clip(gid, 0, len(self.labels) - 1)]
        hand = (gid >= self.projector.offsets[1]).astype(np.int8)
        masks = {}
        for dy, dx in ((0, 1), (1, 0)):
            ya, xa = slice(0, len(gid) - dy), slice(0, len(gid) - dx)
            yb, xb = slice(dy, None), slice(dx, None)
            a, b, la, lb = gid[ya, xa], gid[yb, xb], labels[ya, xa], labels[yb, xb]
            ha, hb = hand[ya, xa], hand[yb, xb]
            yy, xx = np.nonzero((a >= 0) & (b >= 0) & (ha == hb) & (la != lb) & (la < 5) & (lb < 5))
            for h in self.projector.hands:
                select = ha[yy, xx] == h
                ys, xs = yy[select], xx[select]
                if not len(xs):
                    continue
                local = np.asarray(
                    self.near[h][
                        a[ys, xs] - self.projector.offsets[h], b[ys, xs] - self.projector.offsets[h]
                    ]
                ).ravel()
                for y, x in zip(ys[~local], xs[~local], strict=False):
                    pair = (h, min(la[y, x], lb[y, x]), max(la[y, x], lb[y, x]))
                    mask = masks.setdefault(pair, np.zeros_like(gid, np.uint8))
                    if buffer.depth[y + dy, x + dx] < buffer.depth[y, x]:
                        mask[y + dy, x + dx] = 1
                    else:
                        mask[y, x] = 1
        result = []
        for mask in masks.values():
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
            result.extend(chains(mask, self.projector.resolution))
        return result


def suppress_parallel(mask, structural, resolution):
    if not structural.any():
        return mask

    def orientation(value):
        image = cv2.GaussianBlur(value.astype(np.float32), (0, 0), 0.75)
        dx, dy = cv2.Sobel(image, cv2.CV_32F, 1, 0), cv2.Sobel(image, cv2.CV_32F, 0, 1)
        xx = cv2.GaussianBlur(dx * dx, (0, 0), 2)
        yy = cv2.GaussianBlur(dy * dy, (0, 0), 2)
        xy = cv2.GaussianBlur(dx * dy, (0, 0), 2)
        return 0.5 * np.arctan2(2 * xy, xx - yy), np.sqrt((xx - yy) ** 2 + 4 * xy**2) / np.maximum(
            xx + yy, 1e-9
        )

    theta, coherence = orientation(structural)
    at, ac = orientation(mask)
    distance, nearest = distance_transform_edt(~structural, return_indices=True)
    gt, gc = theta[tuple(nearest)], coherence[tuple(nearest)]
    erase = (
        mask
        & (distance <= 3.5 * resolution)
        & (np.cos(2 * (at - gt)) > 0.25)
        & (ac > 0.3)
        & (gc > 0.3)
    )
    return mask & ~erase
