"""Qwen key images through the project's existing consent/quota/request ledger."""

from pathlib import Path

from .. import generation
from ..common import fingerprint, read, write
from .config import load_package, local_file
from .pipeline import attach_image, reference_identity


def key_prompt(data, key):
    return (
        f"Video key at source {key['source_time_s']:.3f} seconds for {data['settings']['label']}. "
        f"Reference 1 is {key['first_reference_role']}. It is primary evidence for the CURRENT "
        "gesture, hand identity, finger bends, overlap and contact, including transitions. "
        "References 2 and 3 retain the MANO pose, depth and canvas placement as approximate "
        "guides; do not copy mesh intersections, crowded fingers or polygonal contours. "
        "Keep current hand count, fingertips, scale, wrist placement and large canvas margins. "
        "Never substitute a completed alphabet pose for a transitional source frame. Clean black "
        "SVG-style illustration on a solid pure white (#FFFFFF) canvas. Never copy the "
        "background color, texture, shadows or objects from any reference. No checkerboard "
        "or simulated transparency. The local exporter removes the canvas. Use elegant "
        "continuous curved contours, natural hand "
        "proportions, thin sparse creases, clear visible finger boundaries, slightly heavier "
        "outer lines. Preserve exactly five anatomical digits per hand without inventing "
        "fingers hidden by occlusion. Nails only on visible dorsal surfaces. No hidden x-ray "
        "edges, added fingers, gray shading, texture, text, labels or 3D material appearance."
    )


def generate_key(
    package,
    frame,
    destination,
    ledger,
    *,
    consent=None,
    confirmation=None,
    transport=None,
    environ=None,
    request_directory=None,
):
    data = load_package(package)
    key = next((k for k in data["keys"] if k["frame"] == frame), None)
    if key is None or key.get("ai"):
        raise ValueError("Choose a key without an attached AI image")
    identity = reference_identity(data, key)
    references = Path(package) / key["directory"]
    # Force reference filenames through the same package confinement/hash checks.
    for name in key["references"]:
        local_file(package, key["directory"] + "/" + name)
    job = {
        "input_id": identity,
        "mode": "video_key",
        "size": "1024*1024",
        "references_directory": str(references),
        "reference_hashes": key["references"],
        "prompt_text": consent["prompt_text"] if consent else key_prompt(data, key),
        "upload_consent": consent or {},
        "quota_confirmation": str(confirmation) if confirmation else None,
        "ledger": str(Path(ledger) / identity),
    }
    if request_directory:
        state = read(Path(request_directory) / "state.json")
        if state["case"] != identity:
            raise ValueError("Recovery belongs to a different key/reference version")
        job["request_directory"] = str(request_directory)
        result = generation.recover(Path(destination), job, transport=transport)
    else:
        result = generation.generate(Path(destination), job, transport=transport, environ=environ)
    if result.get("png"):
        attach_image(
            package,
            frame,
            Path(destination) / result["png"],
            expected_identity=identity,
            provenance={
                "kind": "project_qwen",
                "request_id": result.get("request_id"),
                "request_directory": result.get("request_directory"),
                "reference_identity": identity,
                "prompt": job["prompt_text"],
            },
        )
        result["key_attached"] = True
    return result


def generate_missing(package, destination, ledger, approval, *, transport=None, environ=None,
                     progress=lambda value: None):
    from .usage import generation_plan

    plan = generation_plan(package)
    if not approval or approval.get("plan") != plan:
        raise ValueError("AI budget changed or was not approved; review and confirm again")
    consents = approval.get("consents", [])
    if [c["frame"] for c in consents] != [r["frame"] for r in plan["requests"]]:
        raise ValueError("Approved request set does not match missing images")
    # Validate the entire set before sending even the first image request.
    for request, entry in zip(plan["requests"], consents, strict=True):
        consent = entry["consent"]
        if (
            consent.get("input_id") != request["identity"]
            or consent.get("prompt_text") != request["prompt"]
            or consent.get("reference_hashes") != request["references"]
            or consent.get("config_digest") != plan["config_digest"]
            or not consent.get("user_confirmed")
            or consent.get("server_free_quota_only_effective") is not True
            or consent.get("remaining_images", 0) < 1
            or consent.get("model") != plan["model"]
            or consent.get("region") != plan["region"]
        ):
            raise ValueError("One approved payload changed; review the AI budget again")
    results = []
    summary = {
        "status": "complete", "package": str(package), "batch_generation": True,
        "approved_images": plan["new_images"], "reused_images": plan["reusable"],
        "approval_sha256": fingerprint(approval), "results": results,
    }
    for number, entry in enumerate(consents, 1):
        folder = Path(destination) / f"image-{entry['frame']:04d}"
        folder.mkdir()
        data = load_package(package)
        key_index = next(i for i, key in enumerate(data["keys"]) if key["frame"] == entry["frame"])
        key = data["keys"][key_index]
        progress({"phase": "ai_preparing", "key_number": key_index + 1,
                  "target_keys": plan["total"], "request_number": number,
                  "new_images": plan["new_images"],
                  "source_time_s": data["keys"][key_index]["source_time_s"],
                  "active_image_directory": folder.relative_to(destination).as_posix()})
        try:
            result = generate_key(
                package, entry["frame"], folder, ledger, consent=entry["consent"],
                transport=transport, environ=environ,
            )
        except generation.client.GateError as exc:
            result = {"status": "blocked_before_request", "message": str(exc)}
        except (OSError, ValueError, RuntimeError) as exc:
            result = {"status": "failed_before_completion", "error_type": type(exc).__name__}
        results.append({"frame": entry["frame"], **result})
        if not result.get("key_attached") or result.get("status") != "complete":
            summary["status"] = "batch_stopped"
            reason = (result.get("error_code") or result.get("message") or result.get("vector_error")
                      or result.get("error_type") or result.get("status", "unknown result"))
            http = f"HTTP {result['http_status']} · " if result.get("http_status") else ""
            if result.get("http_status") == 429:
                reason += " — provider call-rate limit. Wait for cooldown, then confirm only the missing images"
                summary["retry_not_before_epoch"] = result.get("retry_not_before_epoch")
            summary["message"] = (
                f"AI stopped at key {key_index + 1} ({key['source_time_s']:.3f}s): {http}{reason}. "
                "Completed images retained. No automatic retry."
            )
        write(Path(destination) / "batch-results.json", summary)
        if summary["status"] != "complete":
            break
    write(Path(destination) / "batch-results.json", summary)
    return summary
