"""Informe HTML local con los valores y bytes exportados por la CLI."""

import base64
import json
from pathlib import Path


def render(out, report, predictions):
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    payload = {
        "report": report,
        "rows": predictions,
        "exports": {
            name: base64.b64encode((out / name).read_bytes()).decode("ascii")
            for name in ("metrics.json", "predictions.csv")
        },
    }
    safe = json.dumps(payload, ensure_ascii=True, allow_nan=False).replace("<", "\\u003c")
    (out / "report.html").write_text(
        template.replace('"REPORT_DATA_HERE"', safe), encoding="utf-8", newline="\n"
    )
