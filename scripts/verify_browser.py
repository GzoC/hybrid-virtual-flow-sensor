"""Prueba opcional de presentación con Playwright y un navegador Chromium instalado."""

import argparse
import csv
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright


def verify(folder, executable, screenshot):
    with (folder / "predictions.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    with sync_playwright() as pw, TemporaryDirectory() as tmp:
        browser = pw.chromium.launch(executable_path=executable, headless=True)
        page = browser.new_page(
            viewport={"width": 1360, "height": 1050}, locale="es-CL", accept_downloads=True
        )
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto((folder / "report.html").resolve().as_uri())
        page.get_by_role("heading", name="Salida operativa", exact=True).wait_for()
        for period, run, status, source in [
            ("test", "R15", "OK", "híbrido"),
            ("shift", "R20", "SOLO_FISICA", "respaldo físico"),
            ("shift", "R19", "SENAL_INVALIDA", "abstención"),
            ("test", "R16", "BOMBA_DETENIDA", "regla de bomba detenida"),
        ]:
            page.locator("#period").select_option(period)
            page.locator("#run").select_option(run)
            subset = [r for r in rows if r["period"] == period and r["run_id"] == run]
            i = next(i for i, r in enumerate(subset) if r["status"] == status)
            page.get_by_role("slider").fill(str(i))
            sample = page.locator("#sample").inner_text()
            value = page.evaluate(
                "(n) => n === null ? '—' : n.toLocaleString('es-CL',{minimumFractionDigits:2, maximumFractionDigits:2})",
                float(subset[i]["estimate"]) if subset[i]["estimate"] else None,
            )
            assert (
                f"Salida operativa: {value} m³/h ({source})" in sample
                and subset[i]["timestamp"] in sample
                and status in sample
            ), sample
            print(period, run, status, source, value)
        for file in ("predictions.csv", "metrics.json"):
            with page.expect_download() as event:
                page.get_by_role(
                    "link",
                    name="Descargar predicciones CSV"
                    if file.endswith("csv")
                    else "Descargar métricas JSON",
                ).click()
            download = event.value
            assert download.suggested_filename == file
            target = Path(tmp) / file
            download.save_as(target)
            assert target.read_bytes() == (folder / file).read_bytes()
            print(file, hashlib.sha256(target.read_bytes()).hexdigest())
        page.locator("#period").select_option("test")
        if screenshot:
            page.screenshot(path=screenshot, type="jpeg", quality=90, full_page=True)
        assert not errors, errors
        print("Chromium", browser.version)
        browser.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--executable")
    p.add_argument("--screenshot", type=Path)
    a = p.parse_args()
    verify(a.folder, a.executable, a.screenshot)
