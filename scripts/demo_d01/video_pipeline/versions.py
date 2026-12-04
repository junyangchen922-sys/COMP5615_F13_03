"""Disk-backed version links. Recovery and lower tiers never make AI requests."""

import shutil
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from ..common import fingerprint, read, sha, write
from .config import KEY_PRESETS, Settings, load_package, local_file, save_package


def input_identity(data, interpolation=None):
    settings = Settings(**data["settings"])
    if interpolation is not None:
        settings = replace(settings, interpolation=interpolation)
    return fingerprint(
        {
            "source": data["source_video_sha256"],
            "settings": settings.to_dict(),
            "models": data["models"],
            "camera": data["camera"],
            "files": data["files"],
            "hands": data["visible_hands"],
            "frame_count": data["frame_count"],
            "keys": [
                {
                    name: key.get(name)
                    for name in (
                        "frame",
                        "source_time_s",
                        "references",
                        "ai_sha256",
                        "alignment",
                    )
                }
                for key in data["keys"]
            ],
        }
    )


def compatible(first, second):
    if any(
        first[name] != second[name]
        for name in (
            "source_video_sha256",
            "models",
            "camera",
            "visible_hands",
        )
    ):
        return False
    a, b = Settings(**first["settings"]), Settings(**second["settings"])
    if (a.mode, a.diagnostic) != (b.mode, b.diagnostic):
        return False
    old = {key["source_time_s"]: key for key in first["keys"]}
    overlap = False
    for key in second["keys"]:
        prior = old.get(key["source_time_s"])
        if prior is None:
            continue
        overlap = True
        if prior["references"] != key["references"]:
            return False
        if (
            first["files"][prior["directory"] + "/native-state.json"]
            != second["files"][key["directory"] + "/native-state.json"]
        ):
            return False
        if prior.get("ai") and key.get("ai") and prior["ai_sha256"] != key["ai_sha256"]:
            return False
    return overlap


class VersionStore:
    def __init__(self, root):
        self.root = Path(root)
        self.path = self.root / "versions.json"
        self.data = (
            read(self.path)
            if self.path.is_file()
            else {
                "schema": "video-versions/1",
                "active": None,
                "active_result": None,
                "packages": [],
                "results": [],
            }
        )
        if self.data.get("schema") != "video-versions/1":
            raise ValueError("Unsupported saved version index")

    def save(self):
        write(self.path, self.data)

    def remember_source(self, video):
        video = Path(video).resolve()
        digest = sha(video)
        self.data.setdefault("source_videos", {})[digest] = str(video)
        self.save()
        return digest

    def remember(self, package):
        path = str(Path(package).resolve())
        load_package(path)
        if path not in self.data["packages"]:
            self.data["packages"].append(path)
        return Path(path)

    def activate(self, package, result=None):
        self.data["active"] = str(Path(package).resolve()) if package else None
        self.data["active_result"] = str(Path(result).resolve()) if result else None
        self.save()

    def packages(self, seed):
        data = load_package(seed)
        found, identities = [], set()
        for path in reversed(self.data["packages"]):
            try:
                candidate = load_package(path)
                identity = input_identity(candidate)
                if identity not in identities and compatible(data, candidate):
                    found.append((Path(path), candidate))
                    identities.add(identity)
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return found

    def package_for(self, seed, count):
        candidates = [
            (path, data) for path, data in self.packages(seed) if len(data["keys"]) == count
        ]
        return max(
            candidates,
            key=lambda item: sum(bool(k.get("ai")) for k in item[1]["keys"]),
            default=(None, None),
        )[0]

    def best_package(self, seed, count):
        candidates = [
            (path, data) for path, data in self.packages(seed) if len(data["keys"]) <= count
        ]
        return max(
            candidates,
            key=lambda item: (
                sum(bool(k.get("ai")) for k in item[1]["keys"]),
                len(item[1]["keys"]),
            ),
            default=(Path(seed), None),
        )[0]

    def _result_matches(self, package, result):
        data, manifest = load_package(package, require_ai=True), read(result / "manifest.json")
        if (
            manifest.get("schema") != "ai-svg-keyframe-result/1"
            or manifest.get("status") != "complete"
        ):
            return False
        settings = Settings(**manifest["settings"])
        if settings != replace(Settings(**data["settings"]), interpolation=settings.interpolation):
            return False
        identity = input_identity(data, settings.interpolation)
        if manifest.get("input_identity"):
            return manifest["input_identity"] == identity
        # Older exports lack an input digest. Match their recorded AI keys and exact source PTS.
        sources = read(result / "keyframe-sources.json")
        if [(s["source_time_s"], s["ai_png_sha256"]) for s in sources] != [
            (k["source_time_s"], k["ai_sha256"]) for k in data["keys"]
        ]:
            return False
        expected, actual = (
            read(local_file(package, "timeline.json")),
            read(result / "timeline.json"),
        )
        return all(actual.get(name) == value for name, value in expected.items()) and all(
            sha(local_file(result, s["svg"])) == s["svg_sha256"] for s in sources
        )

    def remember_result(self, package, result):
        package, result = Path(package).resolve(), Path(result).resolve()
        if any(entry["result"] == str(result) for entry in self.data["results"]):
            return
        if not self._result_matches(package, result):
            raise ValueError("Saved video does not match the selected images and source timeline")
        self.remember(package)
        manifest = read(result / "manifest.json")
        outputs = [manifest[name] for name in ("svg", "video", "png", "jpeg") if manifest.get(name)]
        outputs += ["manifest.json", "keyframe-sources.json", "timeline.json"]
        self.data["results"].append(
            {
                "package": str(package),
                "result": str(result),
                "input_identity": input_identity(
                    load_package(package), manifest["settings"].get("interpolation", "rife")
                ),
                "outputs": {name: sha(local_file(result, name)) for name in outputs},
            }
        )
        self.save()

    def valid_result(self, entry):
        try:
            result = Path(entry["result"])
            manifest = read(result / "manifest.json")
            data = load_package(entry["package"], require_ai=True)
            return entry["input_identity"] == input_identity(
                data, manifest["settings"].get("interpolation", "rife")
            ) and all(
                sha(local_file(result, name)) == digest for name, digest in entry["outputs"].items()
            )
        except (OSError, ValueError, KeyError, TypeError):
            return False

    def history(self, seed):
        seeds, seen = [], set()
        while str(Path(seed).resolve()) not in seen:
            seen.add(str(Path(seed).resolve()))
            data = load_package(seed)
            seeds.append(data)
            parent = data.get("revision_parent")
            if not parent:
                break
            original = load_package(parent["package"])
            if input_identity(original) != parent["input_identity"]:
                raise ValueError("The original revision package changed")
            seed = parent["package"]
        return [
            entry for entry in self.data["results"]
            if self.valid_result(entry) and any(
                compatible(data, load_package(entry["package"])) for data in seeds
            )
        ]

    def result_for(self, package, interpolation):
        identity = input_identity(load_package(package), interpolation)
        return next(
            (
                Path(entry["result"])
                for entry in reversed(self.data["results"])
                if entry["input_identity"] == identity and self.valid_result(entry)
            ),
            None,
        )

    def discover(self, package):
        """Bounded migration: known jobs, linked ancestors, and adjacent result folders only."""
        seed = load_package(package)
        pending = [Path(package), *map(Path, self.data["packages"])]
        for path in self.root.glob("*/job.json"):
            try:
                job = read(path)
                if job.get("package"):
                    pending.append(Path(job["package"]))
            except (OSError, ValueError, TypeError):
                continue
        seen, related = set(), []
        while pending:
            path = pending.pop().resolve()
            if path in seen:
                continue
            seen.add(path)
            try:
                data = load_package(path)
                if not compatible(seed, data):
                    continue
                self.remember(path)
                related.append(path)
                for key in data["keys"]:
                    prior = key.get("ai_provenance", {}).get("reused_from", {}).get("package")
                    if prior:
                        pending.append(Path(prior))
            except (OSError, ValueError, KeyError, TypeError):
                continue
        candidates = set(self.root.glob("*/result/manifest.json"))
        for parent in {p.parent for p in related}:
            candidates.update(parent.glob("*/manifest.json"))
        known = {entry["result"] for entry in self.data["results"]}
        for manifest in sorted(candidates):
            result = manifest.parent.resolve()
            if str(result) in known:
                continue
            for path in related:
                try:
                    if self._result_matches(path, result):
                        self.remember_result(path, result)
                        known.add(str(result))
                        break
                except (OSError, ValueError, KeyError, TypeError):
                    continue
        self.save()

    def resume(self):
        if not self.path.is_file():
            # Recover jobs completed before persistent version links were introduced.
            for path in sorted(
                self.root.glob("*/job.json"), key=lambda p: p.stat().st_mtime, reverse=True
            ):
                try:
                    job = read(path)
                    if (
                        job.get("package")
                        and read(path.parent / "status.json")["status"] == "complete"
                    ):
                        self.discover(job["package"])
                        self.activate(job["package"], str(path.parent / "result"))
                        break
                except (OSError, ValueError, KeyError, TypeError):
                    continue
        active = self.data.get("active")
        if active:
            load_package(active)
            return Path(active)
        return None

    def video_package(self, digest, mode):
        paths = [self.data.get("active"), *reversed(self.data["packages"])]
        for path in paths:
            if not path:
                continue
            try:
                data = load_package(path)
                if data["source_video_sha256"] == digest and data["settings"]["mode"] == mode:
                    return Path(path)
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return None

    def subset(self, package, count):
        """Select existing drawings only; retain every frozen MANO state and the original PTS."""
        if count not in KEY_PRESETS:
            raise ValueError("Choose 5, 10 or 15 keyframes")
        data = load_package(package)
        keys = data["keys"]
        if len(keys) < count:
            raise ValueError("Not enough frozen reference frames for this tier")
        selected = set()
        for lower in KEY_PRESETS:
            if lower >= count:
                break
            prior = self.package_for(package, lower)
            if prior is None:
                prior = self.subset(package, lower)
            selected.update(k["source_time_s"] for k in load_package(prior)["keys"])
        selected &= {k["source_time_s"] for k in keys}
        selected.update((keys[0]["source_time_s"], keys[-1]["source_time_s"]))
        while len(selected) < count:
            remaining = [k for k in keys if k["source_time_s"] not in selected]
            available = [k for k in remaining if k.get("ai")] or remaining
            remaining = [k["source_time_s"] for k in available]
            selected.add(max(remaining, key=lambda t: min(abs(t - s) for s in selected)))
        if len(selected) != count:
            raise ValueError("The existing lower tier needs review before selecting this tier")
        output = self.root / "saved-packages" / uuid4().hex
        output.mkdir(parents=True)
        data = deepcopy(data)
        data["keys"] = [key for key in keys if key["source_time_s"] in selected]
        for name in set(data["files"]) | {key["ai"] for key in data["keys"] if key.get("ai")}:
            target = output / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(local_file(package, name), target)
        timeline = read(output / "timeline.json")
        timeline["key_times_s"] = [key["source_time_s"] for key in data["keys"]]
        write(output / "timeline.json", timeline)
        data["files"]["timeline.json"] = sha(output / "timeline.json")
        data["settings"]["key_count"] = count
        data["settings"]["label"] = data["settings"]["label"][:54] + f"-keys{count}"
        data["reused_ai_keys"] = sum(bool(key.get("ai")) for key in data["keys"])
        data["derived_from"] = str(Path(package).resolve())
        save_package(output, data)
        self.remember(output)
        self.save()
        return output
