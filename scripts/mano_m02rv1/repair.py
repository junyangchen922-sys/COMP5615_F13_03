"""Bounded local fallback for newly enclosed white channels. No diagnostic ROI input."""

import argparse
import re
import time
from xml.etree import ElementTree as ET

import cv2
import numpy as np
from bootstrap import OUT, ROOT, qt_render, read, save, sha
from curves import dense_line
from native_trace import boundaries, image_native, parameters, validate_frozen
from PIL import Image
from scipy.spatial import cKDTree
from smooth_trace import make_svg, transform_command

from scripts.g01b.trace import binary_ink


def white_closures(source, estimated, fitted, threshold=200, association=0):
    # A trigger, not a declaration of semantic truth; complementary conventions recorded later.
    def labels(g):
        return cv2.connectedComponentsWithStats((g >= threshold).astype("uint8"), connectivity=8)

    ns, ls, ss, _ = labels(source)
    ne, le, se, _ = labels(estimated)
    nf, lf, sf, _ = labels(fitted)

    def outer_ids(label_image):
        return set(
            np.unique(np.r_[label_image[0], label_image[-1], label_image[:, 0], label_image[:, -1]])
        ) - {0}

    so = outer_ids(ls)
    eo = outer_ids(le)
    fo = outer_ids(lf)
    events = []
    ey, ex = np.where(np.isin(le, list(eo)))
    exterior_tree = cKDTree(np.column_stack([ex, ey])) if association else None
    for k in range(1, nf):
        if k in fo:
            continue
        yy, xx = np.where(lf == k)
        if not any(v in so for v in ls[yy, xx]):
            continue
        matched = any(v in eo for v in le[yy, xx])
        if not matched and exterior_tree is not None:
            matched = exterior_tree.query(np.column_stack([xx, yy]))[0].min() <= association
        if not matched:
            continue
        x, y, w, h, area = map(int, sf[k])
        events.append(
            {
                "bbox": [x, y, x + w, y + h],
                "center": [float(xx.mean() + 0.5), float(yy.mean() + 0.5)],
                "area_px": area,
                "reason": (
                    "fitted enclosed white overlaps exterior white in "
                    "original and unfitted geometry"
                ),
                "association_native_px": association,
                "semantic_class": "review_required_not_automatically_tier1",
            }
        )
    return events


def parse_paths(svg, scale):
    result = []
    for element in ET.fromstring(svg).iter():
        if not element.tag.endswith("path"):
            continue
        tokens = re.findall(r"[MLCZ]|-?\d+(?:\.\d+)?", element.get("d", ""))
        i = 0
        segments = []
        start = None
        current = None
        while i < len(tokens):
            op = tokens[i]
            i += 1
            if op == "M":
                start = np.array(tokens[i : i + 2], float) * scale
                current = start.copy()
                i += 2
                segments = []
            elif op in ["C", "L"]:
                count = 6 if op == "C" else 2
                q = np.vstack(
                    [current, np.array(tokens[i : i + count], float).reshape(-1, 2) * scale]
                )
                i += count
                segments.append((op, q))
                current = q[-1]
            elif op == "Z":
                result.append((start, segments))
            else:
                raise ValueError("Unsupported path")
    return result


def samples(op, q):
    if op == "L":
        return dense_line(q, 0.15)
    length = np.linalg.norm(np.diff(q, axis=0), axis=1).sum()
    t = np.linspace(0, 1, max(8, int(length / 0.15) + 1))[:, None]
    return (
        (1 - t) ** 3 * q[0] + 3 * (1 - t) ** 2 * t * q[1] + 3 * (1 - t) * t * t * q[2] + t**3 * q[3]
    )


def local_fallback(svg, source, events, size, radius=6.0, max_move=1.0):
    parsed = parse_paths(svg, size / 512)
    commands = []
    log = []
    modified = []
    assert len(parsed) == len(source)
    for pathid, ((start, segments), reference) in enumerate(zip(parsed, source, strict=True)):
        tree = cKDTree(reference)
        parts = [f"M {start[0]:.5f},{start[1]:.5f}"]
        changed = []
        for segmentid, (op, q) in enumerate(segments):
            original = samples(op, q)
            near = [
                j
                for j, e in enumerate(events)
                if np.linalg.norm(original - np.array(e["center"]), axis=1).min() <= radius
            ]
            replacement = None
            info = None
            if op == "C" and near:
                a = int(tree.query(q[0])[1])
                b = int(tree.query(q[-1])[1])
                n = len(reference)
                indices = (np.arange((b - a) % n + 1) + a) % n
                proposed = np.vstack([q[0], reference[indices][1:-1], q[-1]])
                length = np.linalg.norm(np.diff(proposed, axis=0), axis=1).sum()
                original_length = np.linalg.norm(np.diff(original, axis=0), axis=1).sum()
                if len(indices) > 1 and length <= max(2, original_length * 1.8):
                    dense = dense_line(proposed, 0.15)
                    distance = max(
                        cKDTree(original).query(dense)[0].max(),
                        cKDTree(dense).query(original)[0].max(),
                    )
                    if distance <= max_move:
                        replacement = proposed
                        info = {
                            "path": pathid,
                            "segment": segmentid,
                            "events": near,
                            "max_sampled_displacement_px": float(distance),
                            "bbox": np.r_[
                                np.vstack([original, dense]).min(0),
                                np.vstack([original, dense]).max(0),
                            ].tolist(),
                            "reference_indices": [a, b],
                            "reason": (
                                "local unsmoothed grayscale boundary; "
                                "endpoint-preserving, remaining ambiguity retained"
                            ),
                        }
                if replacement is None:
                    log.append(
                        {
                            "path": pathid,
                            "segment": segmentid,
                            "events": near,
                            "fallback_applied": False,
                            "reason": "local movement/arc association limit",
                        }
                    )
            if replacement is not None:
                for v in replacement[1:]:
                    parts.append(f"L {v[0]:.5f},{v[1]:.5f}")
                info["fallback_applied"] = True
                log.append(info)
                changed.append(segmentid)
            else:
                parts.append(op + " " + " ".join(f"{v[0]:.5f},{v[1]:.5f}" for v in q[1:]))
        commands.append(transform_command(" ".join(parts) + " Z", 512 / size))
        modified.append(changed)
    new = make_svg(
        " ".join(commands),
        {
            "experiment": "M02-RV1-local-fallback-v01",
            "publication_ready": False,
            "radius_native_px": radius,
            "max_move_native_px": max_move,
            "source_strategy": "RV-B with bounded local fallback; no ROI or letter input",
            "fallbacks": log,
        },
    )
    old_nodes = sum(1 + sum(3 if op == "C" else 1 for op, _ in segs) for _, segs in parsed)
    new_d = next(x.get("d") for x in ET.fromstring(new) if x.tag.endswith("path"))
    nodes = new_d.count("M") + 3 * new_d.count("C") + new_d.count("L")
    if nodes > old_nodes * 1.5:
        raise ValueError("Complexity budget exceeded")
    return new, {
        "events": events,
        "changes": log,
        "modified_segments": modified,
        "nodes_before": old_nodes,
        "nodes_after": nodes,
        "fallback_not_success": True,
    }


def grouped_fallback(svg, source, events, size, radius=6, max_move=1):
    parsed = parse_paths(svg, size / 512)
    commands = []
    logs = []
    changed_paths = []
    for pathid, ((start, segs), ref) in enumerate(zip(parsed, source, strict=True)):
        tree = cKDTree(ref)
        hit = []
        for op, q in segs:
            pts = samples(op, q)
            hit.append(
                op == "C"
                and any(
                    np.linalg.norm(pts - np.array(e["center"]), axis=1).min() <= radius
                    for e in events
                )
            )
        parts = [f"M {start[0]:.5f},{start[1]:.5f}"]
        changed = []
        i = 0
        while i < len(segs):
            if not hit[i]:
                op, q = segs[i]
                parts.append(op + " " + " ".join(f"{v[0]:.5f},{v[1]:.5f}" for v in q[1:]))
                i += 1
                continue
            j = i + 1
            while j < len(segs) and hit[j]:
                j += 1
            original = np.vstack([samples(op, q) for op, q in segs[i:j]])
            first = segs[i][1][0]
            last = segs[j - 1][1][-1]
            a = int(tree.query(first)[1])
            b = int(tree.query(last)[1])
            ids = (np.arange((b - a) % len(ref) + 1) + a) % len(ref)
            proposed = np.vstack([first, ref[ids][1:-1], last])
            dense = dense_line(proposed, 0.15)
            old_length = sum(
                np.linalg.norm(np.diff(samples(op, q), axis=0), axis=1).sum() for op, q in segs[i:j]
            )
            valid = len(ids) > 1 and np.linalg.norm(np.diff(proposed, axis=0), axis=1).sum() <= max(
                2, 1.8 * old_length
            )
            distance = (
                max(
                    cKDTree(original).query(dense)[0].max(), cKDTree(dense).query(original)[0].max()
                )
                if valid
                else None
            )
            use = valid and distance <= max_move
            logs.append(
                {
                    "path": pathid,
                    "segment_range": [i, j - 1],
                    "fallback_applied": bool(use),
                    "sampled_displacement_px": float(distance) if distance is not None else None,
                    "bbox": np.r_[
                        np.vstack([original, dense]).min(0), np.vstack([original, dense]).max(0)
                    ].tolist(),
                    "reference_indices": [a, b],
                    "reason": (
                        "contiguous local arc preserves turn and external "
                        "endpoints; unresolved source ambiguity retained"
                    ),
                }
            )
            if use:
                parts.extend(f"L {v[0]:.5f},{v[1]:.5f}" for v in proposed[1:])
                changed.extend(range(i, j))
            else:
                for op, q in segs[i:j]:
                    parts.append(op + " " + " ".join(f"{v[0]:.5f},{v[1]:.5f}" for v in q[1:]))
            i = j
        commands.append(transform_command(" ".join(parts) + " Z", 512 / size))
        changed_paths.append(changed)
    new = make_svg(
        " ".join(commands),
        {
            "experiment": "M02-RV1-grouped-local-fallback-v02",
            "publication_ready": False,
            "radius_native_px": radius,
            "max_move_native_px": max_move,
            "source_strategy": "bounded contiguous local unfitted arc; no semantic/ROI input",
            "fallbacks": logs,
        },
    )
    old_nodes = sum(1 + sum(3 if op == "C" else 1 for op, _ in segs) for _, segs in parsed)
    d = next(e.get("d") for e in ET.fromstring(new) if e.tag.endswith("path"))
    nodes = d.count("M") + d.count("L") + d.count("C") * 3
    if nodes > 1.5 * old_nodes:
        raise ValueError("Complexity budget exceeded")
    return new, {
        "events": events,
        "changes": logs,
        "modified_segments": changed_paths,
        "nodes_before": old_nodes,
        "nodes_after": nodes,
        "fallback_not_success": True,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidate", type=int, choices=[1, 2], default=1)
    ap.add_argument("--image")
    ap.add_argument("--baseline")
    ap.add_argument("--output", default="output/mano-m02rv1/candidate-1")
    args = ap.parse_args()
    validate_frozen()
    p = read(ROOT / "scripts/mano_m02rv1/protocol.json")
    image = ROOT / (args.image or p["input"])
    if not args.image:
        assert sha(image) == p["input_sha256"]
    dest = ROOT / args.output
    dest.mkdir(exist_ok=False, parents=True)
    begin = time.perf_counter()
    im = image_native(image)
    size = im.width
    gray = cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2GRAY)
    if args.baseline:
        base = ROOT / args.baseline
    else:
        base = OUT / "replay-B/candidate-0.svg"
    svg = base.read_text(encoding="utf8")
    mask, _ = binary_ink(im, 200, parameters(size)["min_component_area"])
    source, detail = boundaries(gray, mask, parameters(size))
    from curves import polycommand

    raw = make_svg(
        " ".join(transform_command(polycommand(q, True), 512 / size) for q in source),
        {"publication_ready": False, "diagnostic": True},
    )
    qt_render(raw, dest / "unfitted-native.png", size)
    estimated = np.asarray(Image.open(dest / "unfitted-native.png").convert("L"))
    qt_render(svg, dest / "B-native.png", size)
    fitted = np.asarray(Image.open(dest / "B-native.png").convert("L"))
    assert estimated.min() < 128 and fitted.min() < 128
    events = white_closures(gray, estimated, fitted, association=1.5 if args.candidate == 2 else 0)
    result, record = (grouped_fallback if args.candidate == 2 else local_fallback)(
        svg, source, events, size
    )
    record.update(
        source_sha256=sha(image),
        baseline_sha256=sha(base),
        publication_ready=False,
        input_size=size,
    )
    (dest / "candidate.svg").write_text(result, encoding="utf8")
    for pixels, label in [(1024, "display"), (size, "native"), (4096, "4x")]:
        qt_render(result, dest / (label + ".png"), pixels)
    record["seconds"] = time.perf_counter() - begin
    save(dest / "manifest.json", record)
    print(
        "events",
        events,
        "changed",
        sum(len(a) for a in record["modified_segments"]),
        "time",
        record["seconds"],
    )


if __name__ == "__main__":
    main()
