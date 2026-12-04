import os
import traceback
from pathlib import Path

try:
    from fingerspelling_asset_generator.application import main
except Exception:
    probe_log = os.environ.get("FAG_STARTUP_PROBE_LOG")
    if probe_log:
        Path(probe_log).write_text(traceback.format_exc(), encoding="utf-8")
        raise SystemExit(1) from None
    raise
else:
    raise SystemExit(main())
