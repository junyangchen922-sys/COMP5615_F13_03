"""Exact missing-image budgets and explicit approval of the frozen request set."""

from pathlib import Path

from ..common import fingerprint
from ..generation import request_config
from ..upload_consent import consent_record
from .config import load_package
from .pipeline import reference_identity


def generation_plan(package):
    from .provider import key_prompt

    data = load_package(package)
    requests = [
        {
            "frame": key["frame"], "identity": reference_identity(data, key),
            "prompt": key_prompt(data, key), "references": key["references"],
        }
        for key in data["keys"] if not key.get("ai")
    ]
    config = request_config("1024*1024")
    plan = {
        "total": len(data["keys"]), "reusable": len(data["keys"]) - len(requests),
        "new_images": len(requests), "requests": requests,
        "config_digest": fingerprint(config), "model": config["model"],
        "region": config["region"], "size": "1024*1024",
    }
    return {**plan, "fingerprint": fingerprint(plan)}


def approve_plan(package, plan):
    """Called only after the user accepts the displayed budget and quota checks."""
    if generation_plan(package) != plan:
        raise ValueError("Images or references changed; review the updated AI budget")
    data = load_package(package)
    consents = []
    for request in plan["requests"]:
        key = next(k for k in data["keys"] if k["frame"] == request["frame"])
        record = consent_record(
            Path(package) / key["directory"], request["identity"], plan["size"],
            full_prompt=request["prompt"],
        )
        record["retry_rate_limited"] = True
        record["evidence"] = (
            f"User approved {plan['new_images']} specific image requests in one batch, "
            "confirmed enough remaining image allowance and server Free Quota Only."
        )
        consents.append({"frame": request["frame"], "consent": record})
    return {"plan": plan, "consents": consents}


def confirm_generation(parent, plan):
    from PySide6.QtWidgets import (
        QCheckBox,
        QDialog,
        QDialogButtonBox,
        QLabel,
        QVBoxLayout,
    )

    dialog = QDialog(parent)
    dialog.setObjectName("aiBudgetConfirmation")
    dialog.setWindowTitle("Review extra AI usage before generation")
    layout = QVBoxLayout(dialog)
    message = QLabel(
        f"Total key images: {plan['total']}\n"
        f"Reusable images (verified): {plan['reusable']}\n"
        f"New images: {plan['new_images']}\n"
        f"Extra AI allowance: up to {plan['new_images']} image-generation requests, "
        "one image per request. Reused images make no AI request.\n\n"
        f"Service: Bailian {plan['region']} • Model: {plan['model']} • {plan['size']}\n"
        "Each new image uploads its source photo and two MANO references.\n"
        "Token counts, money and remaining account balance are not estimated or queried. "
        "A request can consume allowance even if its result is uncertain. "
        "The batch stops on the first error, quota rejection or uncertain result; "
        "no automatic retry.\n"
        "This new confirmation also permits retrying an explicitly rate-limited (HTTP 429) "
        "request after its cooldown. A successful or uncertain request is never resubmitted.\n"
        "Existing images and previous animation versions stay on disk."
    )
    message.setObjectName("aiBudgetSummary")
    message.setWordWrap(True)
    layout.addWidget(message)
    checked = QCheckBox(
        "I checked Free Quota Only is enabled and\n"
        f"at least {plan['new_images']} image generations remain. I approve these uploads."
    )
    checked.setObjectName("confirmBatchQuota")
    layout.addWidget(checked)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
    confirm = buttons.addButton(
        f"Confirm and generate {plan['new_images']} images",
        QDialogButtonBox.ButtonRole.AcceptRole,
    )
    confirm.setObjectName("confirmBatchGenerate")
    confirm.setEnabled(False)
    checked.toggled.connect(confirm.setEnabled)
    def accept_once():
        confirm.setEnabled(False)
        checked.setEnabled(False)
        confirm.setText("Starting generation…")
        dialog.accept()

    buttons.accepted.connect(accept_once)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    dialog.resize(700, 560)
    return dialog.exec() == QDialog.DialogCode.Accepted


def confirm_upgrade(parent, total, reusable):
    """Early tier warning; exact request approval still follows prepared references."""
    from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QVBoxLayout

    extra = total - reusable
    dialog = QDialog(parent)
    dialog.setObjectName("keyframeUpgradeConfirmation")
    dialog.setWindowTitle("Confirm additional AI keyframes")
    layout = QVBoxLayout(dialog)
    summary = QLabel(
        f"Target: {total} AI keyframes\n"
        f"Reusable images: up to {reusable}\n"
        f"Additional images: {extra} estimated\n"
        f"Extra AI usage: up to {extra} image-generation requests, one per new image.\n\n"
        "Only missing images will be generated. Existing images and videos stay saved.\n"
        "Continue prepares Skeleton / MANO locally. The exact reuse and request counts "
        "are checked again before you approve the AI uploads. Token and money costs "
        "cannot be estimated here.\n\n"
        "Cancel keeps the current selection and starts no work."
    )
    summary.setObjectName("keyframeUpgradeSummary")
    summary.setWordWrap(True)
    layout.addWidget(summary)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
    proceed = buttons.addButton(
        f"Continue to {total} keyframes", QDialogButtonBox.ButtonRole.AcceptRole
    )
    proceed.setObjectName("confirmKeyframeUpgrade")
    proceed.setAutoDefault(False)
    buttons.button(QDialogButtonBox.StandardButton.Cancel).setDefault(True)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    dialog.resize(560, 340)
    return dialog.exec() == QDialog.DialogCode.Accepted
