"""Native image boundary adapter. No resize before boundary/fit; C is enabled separately."""

import argparse
import os
import shutil
import threading
import time
from xml.etree import ElementTree as ET

import cv2
import numpy as np
from bootstrap import OUT, ROOT, qt_render, read, save, sha
from curves import dense_line, polycommand
from fitting import fit_native
from PIL import Image
from scipy.ndimage import map_coordinates
from smooth_trace import make_svg, topology, transform_command
from smooth_trace import trace as frozen_trace

from scripts.g01b.trace import binary_ink


def validate_frozen():
    for file, expected in read(ROOT / "scripts/mano_m02rv/frozen-dependencies.json").items():
        if sha(ROOT / file) != expected:
            raise ValueError("Frozen dependency changed: " + file)


def parameters(size):
    s = size / 1024
    return {
        "scale": s,
        "threshold": 200,
        "boundary_level": 128,
        "min_component_area": int(3 * s * s),
        "tiny_contour_area": 8 * s * s,
        "boundary_step": 0.9 * s,
        "probe_distance": 0.75 * s,
        "probe_count": 31,
        "error": 0.8 * s,
        "sigma": 0.5 * s,
        "mask_sampling": 4,
        "fit_arc_step": 0.65 * s,
        "fit_error_step": 0.2 * s,
        "fit_samples_per_pixel": 6 / s,
        "component_overlap_area": max(1, int(3 * s * s)),
        "output_viewbox": 512,
        "source_decimal_places": 5,
        "output_decimal_places": 5,
    }


def image_native(path):
    with Image.open(path) as source:
        source.load()
        rgba = source.convert("RGBA")
        # Handle transparency explicitly without altering RGB for the opaque actual input.
        rgb = Image.alpha_composite(Image.new("RGBA", source.size, "white"), rgba).convert("RGB")
    return rgb


def boundaries(gray, mask, p):
    f = p["mask_sampling"]
    # Nearest expansion only locates binary contour identities; original gray is sampled below.
    support = cv2.resize(mask, None, fx=f, fy=f, interpolation=cv2.INTER_NEAREST)
    cc, h = cv2.findContours(support, cv2.RETR_TREE, cv2.CHAIN_APPROX_NONE)
    source = []
    details = []
    for index, c in enumerate(cc):
        q = (c.reshape(-1, 2) + 0.5) / f
        if len(q) < 3:
            continue
        area = abs(cv2.contourArea(c)) / f**2
        tiny = area < p["tiny_contour_area"]
        info = {
            "contour_index": index,
            "area_native_px2": area,
            "tiny": tiny,
            "hierarchy": h[0, index].tolist(),
        }
        if not tiny:
            q = dense_line(np.vstack([q, q[0]]), p["boundary_step"])[:-1]
            tangent = np.roll(q, -2, axis=0) - np.roll(q, 2, axis=0)
            normal = np.column_stack([-tangent[:, 1], tangent[:, 0]])
            normal /= np.maximum(np.linalg.norm(normal, axis=1)[:, None], 1e-9)
            offsets = np.linspace(-p["probe_distance"], p["probe_distance"], p["probe_count"])
            probes = q[:, None, :] + normal[:, None, :] * offsets[None, :, None] - 0.5
            values = (
                map_coordinates(
                    gray.astype(float),
                    [probes[:, :, 1].ravel(), probes[:, :, 0].ravel()],
                    order=1,
                    mode="nearest",
                ).reshape(len(q), -1)
                - p["boundary_level"]
            )
            crossing = values[:, :-1] * values[:, 1:] <= 0
            delta = np.diff(values, axis=1)
            loc = offsets[:-1][None, :] - values[:, :-1] / np.where(
                abs(delta) < 1e-12, 1e-12, delta
            ) * (offsets[1] - offsets[0])
            score = np.where(crossing, abs(loc), np.inf)
            ix = score.argmin(1)
            ok = np.isfinite(score[np.arange(len(q)), ix])
            move = np.where(ok, loc[np.arange(len(q)), ix], 0)
            q = q + normal * move[:, None]
            info.update(
                isophote_points=int(ok.sum()),
                points=len(q),
                max_movement_native_px=float(abs(move).max()),
            )
        source.append(q)
        details.append(info)
    return source, details


def structure(source, candidate, overlap=1):
    # Check both black and white identities: catches equal-count holes that move or merge.
    result = {}
    for name, a, b in [("ink", source, candidate), ("white", 1 - source, 1 - candidate)]:
        na, la, sa, _ = cv2.connectedComponentsWithStats(a.astype("uint8"), 8)
        nb, lb, sb, _ = cv2.connectedComponentsWithStats(b.astype("uint8"), 8)
        lost = []
        merges = []
        for k in range(1, na):
            if not np.any(b[la == k]):
                lost.append(k)
        for k in range(1, nb):
            ids, counts = np.unique(la[lb == k], return_counts=True)
            ids = ids[(ids > 0) & (counts >= overlap)]
            if len(ids) > 1:
                merges.append(ids.tolist())
        result[name] = {
            "source_count": na - 1,
            "candidate_count": nb - 1,
            "lost": lost,
            "merges": merges,
        }
    result["pass"] = all(
        v["source_count"] == v["candidate_count"] and not v["lost"] and not v["merges"]
        for k, v in result.items()
        if k != "pass"
    )
    return result


class Memory:
    def __enter__(self):
        import psutil

        self.process = psutil.Process(os.getpid())
        self.start = self.process.memory_info().rss
        self.peak = self.start
        self.stop = threading.Event()

        def poll():
            while not self.stop.wait(0.02):
                self.peak = max(self.peak, self.process.memory_info().rss)

        self.thread = threading.Thread(target=poll)
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.peak = max(self.peak, self.process.memory_info().rss)
        self.stop.set()
        self.thread.join()


def run(image, dest, variant="B"):
    dest.mkdir(exist_ok=False, parents=True)
    start = time.perf_counter()
    im = image_native(image)
    size = im.width
    assert im.size == (size, size), "This isolated protocol uses square PNG; no implicit resize"
    p = parameters(size)
    gray = cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2GRAY)
    mask, stats = binary_ink(im, p["threshold"], p["min_component_area"])
    im.save(dest / "input-native.png")
    Image.fromarray(mask * 255).save(dest / "mask-native.png")
    source, details = boundaries(gray, mask, p)
    np.savez_compressed(
        dest / "boundaries-native.npz", **{f"path_{i}": q for i, q in enumerate(source)}
    )
    save(dest / "boundary-diagnostics.json", details)
    attempts = []
    selected = None
    for si, sigma in enumerate(
        [0.3, 0.15, 0] if variant == "C" else [p["sigma"], p["sigma"] * 0.5, 0]
    ):
        paths = []
        infos = []
        fit_start = time.perf_counter()
        for q, d in zip(source, details, strict=True):
            if d["tiny"] and variant not in ["C", "C2"]:
                cmd = polycommand(q, True)
                info = {
                    "fallback": True,
                    "reason": "frozen tiny protected polygon",
                    "segments": len(q),
                }
            else:
                refine = variant == "C" or (variant == "C2" and d["tiny"])
                sampling_scale = 0.5 if refine else p["scale"]
                error = (0.2 if d["tiny"] else 0.35) if refine else p["error"]
                smoothing = min(sigma, 0.12) if refine and d["tiny"] else sigma
                cmd, info, _ = fit_native(q, sampling_scale, error, smoothing)
            paths.append(transform_command(cmd, 512 / size))
            infos.append(info)
        svg = make_svg(
            " ".join(paths),
            {
                "experiment": "M02-RV-" + variant,
                "publication_ready": False,
                "source_png_sha256": sha(image),
                "native_raster_size": size,
                "parameters": p,
                "candidate_override": read(
                    ROOT / ("scripts/mano_m02rv/candidate-" + variant + ".json")
                )
                if variant in ["C", "C2"]
                else None,
                "pixel_to_viewbox_scale": 512 / size,
                "no_input_resize": True,
            },
        )
        elapsed = time.perf_counter() - fit_start
        file = dest / f"candidate-{si}.svg"
        file.write_text(svg, encoding="utf8")
        qt_render(svg, dest / f"candidate-{si}-native.png", size=size)
        cand = (
            np.asarray(Image.open(dest / f"candidate-{si}-native.png").convert("L")) < 200
        ).astype("uint8")
        check = structure(mask, cand, p["component_overlap_area"])
        attempt = {"sigma": sigma, "fit_seconds": elapsed, "structure": check, "fits": infos}
        attempts.append(attempt)
        if check["pass"]:
            selected = si
            shutil.copyfile(file, dest / "final.svg")
            shutil.copyfile(dest / f"candidate-{si}-native.png", dest / "final-native.png")
            break
    stages = {
        "decoded_rgba": [size, size],
        "composited_rgb": [size, size],
        "gray": [size, size],
        "mask": [size, size],
        "binary_identity_sampling": [size * 4, size * 4],
        "gray_probe_source": [size, size],
        "fitting_coordinate_extent": size,
        "validation_render": [size, size],
        "final_vector_viewbox": 512,
        "preview_only": 1024,
        "four_times_normalized_display_only": 4096,
    }
    if selected is not None:
        qt_render(svg, dest / "final.png", size=1024)
        qt_render(svg, dest / "final-4x.png", size=4096)
    manifest = {
        "variant": variant,
        "status": "candidate_for_visual_review" if selected is not None else "rejected_structure",
        "publication_ready": False,
        "source_sha256": sha(image),
        "parameters": p,
        "candidate_override": read(ROOT / ("scripts/mano_m02rv/candidate-" + variant + ".json"))
        if variant in ["C", "C2"]
        else None,
        "stages": stages,
        "binary_stats": stats,
        "topology_source": topology(mask),
        "attempts": attempts,
        "selected": selected,
        "seconds": time.perf_counter() - start,
        "boundary_source": "original grayscale, binary identity support; no low-resolution mask",
    }
    save(dest / "manifest.json", manifest)
    print(variant, manifest["status"], manifest["seconds"], flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("variant", choices=["A", "B", "C", "C2"])
    ap.add_argument("--image")
    ap.add_argument("--output")
    a = ap.parse_args()
    validate_frozen()
    protocol = read(ROOT / "scripts/mano_m02rv/protocol.json")
    image = ROOT / protocol["input"] if not a.image else ROOT / a.image
    if not a.image:
        assert sha(image) == protocol["input_sha256"]
    dest = OUT / ("RV-" + a.variant) if not a.output else ROOT / a.output
    with Memory() as mem:
        if a.variant == "A":
            frozen_trace(
                image,
                dest,
                read(ROOT / "scripts/mano_m02/trace-v04.json"),
                {"experiment": "M02-RV-A", "same_original_2048": True},
            )
            old = ET.parse(ROOT / protocol["baseline"])
            new = ET.parse(dest / "final.svg")
            same = [e.attrib for e in old.getroot().iter() if e.tag.endswith("path")] == [
                e.attrib for e in new.getroot().iter() if e.tag.endswith("path")
            ]
            if not a.image:
                assert same
            save(
                dest / "reproduction.json",
                {
                    "same_paths_as_M02R": same if not a.image else None,
                    "comparison_applicable": not bool(a.image),
                },
            )
            qt_render(
                (dest / "final.svg").read_text(encoding="utf8"),
                dest / "final-native.png",
                size=Image.open(image).width,
            )
        else:
            run(image, dest, a.variant)
    save(
        dest / "memory.json",
        {
            "sampling_interval_seconds": 0.02,
            "process_rss_start_bytes": mem.start,
            "sampled_peak_rss_bytes": mem.peak,
            "sampled_peak_increment_bytes": mem.peak - mem.start,
            "scope": "fresh process, excludes Edge child processes; sampling can miss peaks",
        },
    )


if __name__ == "__main__":
    main()
