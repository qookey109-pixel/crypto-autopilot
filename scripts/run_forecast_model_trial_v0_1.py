"""Run pinned forecasters on synthetic candles inside a disposable GitHub runner."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import resource
import sys
import time
import urllib.request
from pathlib import Path

from crypto_autopilot.research.forecast_bands_v0_1 import Candle, candle_history
from crypto_autopilot.research.forecast_ensemble_v0_1 import evaluate_ensemble
from crypto_autopilot.research.forecast_model_trial_v0_1 import (
    last_close,
    path_rows,
    run_trial,
    synthetic_candles,
    window_mean,
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "forecast_model_trial_v0_1.json"
FILES = ("config.json", "model.safetensors")


def check_metadata(spec: dict, limit: int) -> list[dict]:
    """Read the public model pages first. Stop on a changed license, gate or size."""
    found, total = [], 0
    for item in spec["weights"]:
        url = (f"https://huggingface.co/api/models/{item['repository']}"
               f"/revision/{item['revision']}?blobs=true")
        with urllib.request.urlopen(url, timeout=60) as response:
            page = json.load(response)
        sizes = {f["rfilename"]: f["size"] for f in page["siblings"] if f["rfilename"] in FILES}
        license_name = (page.get("cardData") or {}).get("license")
        if page["sha"] != item["revision"] or page["gated"] or page["private"]:
            raise SystemExit(f"{item['repository']}: revision or access changed")
        if license_name != spec["license"]:
            raise SystemExit(f"{item['repository']}: license is {license_name!r}")
        if "model.safetensors" not in sizes:
            raise SystemExit(f"{item['repository']}: weights file missing")
        total += sum(sizes.values())
        found.append({"repository": item["repository"], "revision": page["sha"],
                      "license": license_name, "file_bytes": sizes,
                      "last_modified": page.get("lastModified")})
    if total > limit:
        raise SystemExit(f"download of {total} bytes exceeds the limit")
    return found


def download(spec: dict, target: Path) -> dict[str, Path]:
    from huggingface_hub import snapshot_download

    folders = {}
    for item in spec["weights"]:
        folder = Path(snapshot_download(
            item["repository"], revision=item["revision"], allow_patterns=list(FILES),
            local_dir=target / item["role"], token=False))
        with (folder / "model.safetensors").open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        if digest != item["sha256"]:
            raise SystemExit(f"{item['repository']}: weights digest mismatch")
        folders[item["role"]] = folder
    return folders


def kronos(folders: dict[str, Path], settings: dict, synthetic: dict, code: Path):
    sys.path.insert(0, str(code))
    import pandas as pd
    import torch
    from model import Kronos, KronosPredictor, KronosTokenizer

    torch.manual_seed(settings["seed"])
    tokenizer = KronosTokenizer.from_pretrained(str(folders["tokenizer"])).eval()
    model = Kronos.from_pretrained(str(folders["model"])).eval()
    predictor = KronosPredictor(model, tokenizer, device="cpu",
                                max_context=max(512, synthetic["window"] + max(synthetic["horizons"])))

    def times(first: int, count: int):
        start = synthetic["start_ms"] + first * synthetic["interval_ms"]
        return pd.Series(pd.to_datetime(
            [start + i * synthetic["interval_ms"] for i in range(count)], unit="ms"))

    def predict(contexts, horizons):
        steps, copies, replies = max(horizons), settings["sample_count"], []
        for at in range(0, len(contexts), settings["batch"]):
            batch = contexts[at:at + settings["batch"]]
            frames, past, future = [], [], []
            for origin, candles in batch:
                # Upstream fills a missing volume with zero, so stop before it can.
                if not candle_history(candles)["volume_complete"]:
                    raise SystemExit("missing volume")
                frame = pd.DataFrame([{
                    "open": c.open, "high": c.high, "low": c.low, "close": c.close,
                    "volume": c.volume,
                    "amount": c.volume * (c.open + c.high + c.low + c.close) / 4,
                } for c in candles])
                # Upstream averages its samples. Repeat the input to keep each path separate.
                frames += [frame] * copies
                past += [times(origin - len(candles) + 1, len(candles))] * copies
                future += [times(origin + 1, steps)] * copies
            outputs = predictor.predict_batch(
                frames, past, future, pred_len=steps, T=settings["temperature"],
                top_p=settings["top_p"], sample_count=1, verbose=False)
            paths = [tuple(Candle(float(r.open), float(r.high), float(r.low), float(r.close))
                           for r in frame.itertuples()) for frame in outputs]
            for i in range(len(batch)):
                made = tuple(paths[i * copies:(i + 1) * copies])
                replies.append((path_rows(made, horizons), made))
            print(f"kronos {len(replies)}/{len(contexts)}", flush=True)
        return replies

    return predict, False


def kronos_input_check(folders: dict[str, Path], synthetic: dict, code: Path) -> dict:
    """Measure how much price detail the tokenizer loses before any forecast is made."""
    sys.path.insert(0, str(code))
    import numpy as np
    import torch
    from model import KronosTokenizer

    tokenizer = KronosTokenizer.from_pretrained(str(folders["tokenizer"])).eval()
    result = {}
    for process in synthetic["processes"]:
        lost, moves = [], []
        for seed in range(synthetic["seeds"]):
            candles = synthetic_candles(process, seed, synthetic["window"])
            raw = np.array([[c.open, c.high, c.low, c.close, c.volume,
                             c.volume * (c.open + c.high + c.low + c.close) / 4]
                            for c in candles], dtype=np.float32)
            mean, std = raw.mean(axis=0), raw.std(axis=0) + 1e-5
            scaled = np.clip((raw - mean) / std, -5, 5)
            with torch.no_grad():
                tokens = tokenizer.encode(torch.from_numpy(scaled[None]), half=True)
                restored = tokenizer.decode(tokens, half=True)[0].numpy() * std + mean
            lost.append(float(np.abs(restored[:, 3] - raw[:, 3]).mean()))
            moves.append(float(np.abs(np.diff(raw[:, 3])).mean()))
        result[process] = {"close_error_after_tokenizer": float(np.mean(lost)),
                           "mean_hourly_close_move": float(np.mean(moves)),
                           "error_divided_by_move": float(np.mean(lost) / np.mean(moves))}
    return result


def timesfm(folders: dict[str, Path], settings: dict, synthetic: dict, code: Path | None):
    import numpy as np
    import timesfm as package

    model = package.TimesFM_2p5_200M_torch(torch_compile=False)
    model.load_checkpoint(str(folders["model"]), torch_compile=False)
    model.compile(package.ForecastConfig(
        max_context=synthetic["window"], max_horizon=max(synthetic["horizons"]),
        normalize_inputs=True, per_core_batch_size=settings["batch"],
        use_continuous_quantile_head=True, force_flip_invariance=True,
        infer_is_positive=True, fix_quantile_crossing=True))

    def predict(contexts, horizons):
        _, rows = model.forecast(max(horizons), [
            np.array([c.close for c in candles], dtype=np.float32) for _, candles in contexts])
        if rows.shape != (len(contexts), max(horizons), 10):
            raise SystemExit(f"unexpected TimesFM output shape {rows.shape}")
        return [(tuple(tuple(float(v) for v in row[h - 1]) for h in horizons), None)
                for row in rows]

    return predict, True


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True,
                        choices=("kronos-mini", "timesfm-2.5", "ensemble", "kronos-input-check"))
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--code-dir", type=Path)
    args = parser.parse_args()
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    if config["status"] != "OWNER_APPROVED" or config["scope"] != "SYNTHETIC_RESEARCH_ONLY":
        raise SystemExit("trial is not approved")
    synthetic = config["synthetic"]
    if args.model == "kronos-input-check":
        spec = config["models"]["kronos-mini"]
        check_metadata(spec, config["max_download_bytes"])
        report = kronos_input_check(download(spec, args.work_dir), synthetic, args.code_dir)
        print("RESULT " + json.dumps(report, allow_nan=False))
        return
    names = list(config["models"]) if args.model == "ensemble" else [args.model]
    settings = {
        "processes": tuple(synthetic["processes"]), "seeds": synthetic["seeds"],
        "rows": synthetic["rows"], "window": synthetic["window"],
        "horizons": tuple(synthetic["horizons"]), "interval_ms": synthetic["interval_ms"]}

    predictors: dict = {}
    replies: dict[str, list] = {}
    weights, seconds = [], {}

    def recorded(name, predict):
        def run(contexts, horizons):
            begin = time.monotonic()
            replies[name] = predict(contexts, horizons)
            seconds[name] = time.monotonic() - begin
            return replies[name]
        return run

    for name in names:
        spec = config["models"][name]
        weights += check_metadata(spec, config["max_download_bytes"])
        folders = download(spec, args.work_dir / name)
        build = kronos if name == "kronos-mini" else timesfm
        predict, has_bands = build(folders, spec["settings"], synthetic, args.code_dir)
        predictors[name] = (recorded(name, predict), has_bands)
    if "kronos-mini" in names:
        # Diagnostic only: how the scores change when impossible paths are kept.
        predictors["kronos-mini-all-paths"] = (lambda contexts, horizons: [
            (path_rows(made, horizons, valid_only=False), None)
            for _, made in replies["kronos-mini"]], False)
    result = run_trial(
        {**predictors, "last-close": (last_close, True), "window-mean": (window_mean, False)},
        **settings)
    result |= {
        "config_sha256": hashlib.sha256(CONFIG.read_bytes()).hexdigest(),
        "weights": weights,
        "inputs": {name: config["models"][name]["inputs"] for name in names},
        "settings": {name: config["models"][name]["settings"] for name in names},
        "resources": {
            "cpu_count": os.cpu_count(),
            "forecast_seconds": seconds,
            "peak_memory_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
        },
    }
    if len(names) > 1:
        series = [(process, seed, synthetic_candles(process, seed, settings["rows"]))
                  for process in settings["processes"] for seed in range(settings["seeds"])]
        result["ensemble"] = evaluate_ensemble(
            replies, series, window=settings["window"], horizons=settings["horizons"],
            interval_ms=settings["interval_ms"])

    def rounded(value):
        if isinstance(value, dict):
            return {k: rounded(v) for k, v in value.items()}
        if isinstance(value, float) and math.isfinite(value):
            return float(f"{value:.5g}")
        return value

    print("RESULT " + json.dumps(rounded(result), separators=(",", ":"), allow_nan=False))


if __name__ == "__main__":
    main()
