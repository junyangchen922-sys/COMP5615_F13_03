"""Version-aware, nonblocking job coordinator. Child processes own costly work."""

import os
import sys

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Signal

from .common import ROOT, read, write


class Jobs(QObject):
    finished = Signal(object, object)
    busy_changed = Signal(bool)

    def __init__(self, parent=None, worker_module="scripts.demo_d01.worker"):
        super().__init__(parent)
        self.worker_module = worker_module
        self.process = None
        self.directory = None
        self.detached = False

    @property
    def busy(self):
        return self.process is not None

    def start(self, directory):
        if self.busy:
            return False
        self.directory = directory
        self.detached = False
        p = QProcess(self)
        self.process = p
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONDONTWRITEBYTECODE", "1")
        env.insert(
            "PYTHONPATH",
            os.pathsep.join(
                map(
                    str,
                    [
                        ROOT,
                        ROOT / "src",
                        ROOT / "scripts",
                        ROOT / "fingerspelling-asset-generator/src",
                        ROOT / "schema3.0viewer/src",
                    ],
                )
            ),
        )
        p.setProcessEnvironment(env)
        p.setWorkingDirectory(str(ROOT))
        p.setStandardOutputFile(str(directory / "worker.stdout.log"))
        p.setStandardErrorFile(str(directory / "worker.stderr.log"))
        p.finished.connect(self._finished)
        p.errorOccurred.connect(self._error)
        self.busy_changed.emit(True)
        p.start(sys.executable, ["-m", self.worker_module, str(directory)])
        return True

    def _error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            write(self.directory / "status.json", {"status": "failed_to_start"})
            self._finished()

    def _finished(self, *args):
        if self.process is None:
            return
        directory = self.directory
        state = read(directory / "status.json")
        if state["status"] in ("queued", "running"):
            state = {
                "status": "interrupted_unknown",
                "message": (
                    "Check persisted request state before any new generation."
                    if self.worker_module == "scripts.demo_d01.worker"
                    else "Local task interrupted. Inputs and previous results are retained."
                ),
            }
            write(directory / "status.json", state)
        p = self.process
        self.process = None
        p.deleteLater()
        state["local_wait_detached"] = self.detached
        self.finished.emit(directory, state)
        self.busy_changed.emit(False)

    def stop_waiting(self):
        # Continue to persist the provider response. No claim of server cancellation.
        self.detached = True
