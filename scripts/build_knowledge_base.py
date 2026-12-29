"""Write the readable pages and the index of the knowledge base from its entry files.

The JSON entry is the only source. Run without arguments after changing an entry, or with
--check to fail when a page or the index is out of date. No network and no TA-Lib needed.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from crypto_autopilot.knowledge.entries import KINDS, index_row, load_entries

ROOT = Path(__file__).resolve().parents[1]
KIND_NAMES = {
    "CANDLESTICK": "K 線型態",
    "CHART_PATTERN": "圖表型態",
    "STRATEGY": "基底策略",
    "INDICATOR": "指標",
}
TYPE_NAMES = {
    "REVERSAL": "反轉", "CONTINUATION": "續勢", "INDECISION": "觀望", "BREAKOUT": "突破",
    "TREND": "趨勢", "MEAN_REVERSION": "回歸", "MOMENTUM": "動能", "VOLATILITY": "波動",
    "VOLUME": "成交量", "CYCLE": "週期", "STATISTIC": "統計", "PRICE": "價格",
}
DIRECTION_NAMES = {"LONG": "做多", "SHORT": "放空", "NEUTRAL": "不分方向"}
MARKET_NAMES = {
    "UP": "上漲", "DOWN": "下跌", "RANGE": "盤整", "QUIET": "波動小", "VOLATILE": "波動大",
    "ANY": "不限",
}
HISTORY_NAMES = {"NOT_TESTED": "還沒用加密貨幣歷史測過", "REJECTED": "測過，不合格"}
ADDED_NAMES = {
    "stop": "停損", "target": "停利", "max_hold_bars": "最長持有", "exit_when": "出場條件",
    "prior_trend_ema10": "用 EMA10 判斷先前走勢", "entry": "進場細節", "short": "放空方向",
    "parameters": "參數", "trend_filter": "趨勢條件",
}


def number(value: float) -> str:
    return f"{value:g}"


def level(spec: Mapping[str, Any], stop: bool) -> str:
    kind = spec["type"]
    if kind == "ATR":
        return f"離訊號收盤 {number(spec['multiple'])} 倍 ATR{spec.get('period', 14)}"
    if kind == "R_MULTIPLE":
        return f"停損距離的 {number(spec['multiple'])} 倍"
    if kind == "RANGE":
        bars = "這根" if spec["bars"] == 1 else f"最近 {spec['bars']} 根"
        return f"{bars}的極值再讓 {number(spec.get('buffer_atr', 0.1))} 倍 ATR"
    if kind == "CHART":
        return "型態本身的失效價位" if stop else "型態高度推算的目標價"
    return "規則檔指定的價位線"


def setup_line(setup: Mapping[str, Any]) -> str:
    parts = [f"停損在{level(setup['stop'], True)}"]
    if setup.get("target"):
        parts.append(f"停利在{level(setup['target'], False)}")
    if setup.get("exit_when"):
        parts.append("出場條件成立就在下一根開盤離場")
    if setup.get("trail"):
        trail = setup["trail"]
        parts.append(
            f"獲利達 {number(trail['activate_atr'])} 倍 ATR 後改用 "
            f"{number(trail['distance_atr'])} 倍 ATR 的移動停損"
        )
    if setup.get("max_hold_bars"):
        parts.append(f"最多 {setup['max_hold_bars']} 根")
    return f"- **{DIRECTION_NAMES[setup['direction']]}：** 訊號收盤後的下一根開盤進場，" + "，".join(
        parts
    ) + "。"


def page(entry: Mapping[str, Any]) -> str:
    tags, text, evidence = entry["tags"], entry["text"], entry["evidence"]
    market = entry["suited_market"]
    lines = [
        f"# {entry['name']['zh']}（{entry['name']['en']}）",
        "",
        "<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->",
        "",
        f"- **類別：** {KIND_NAMES[entry['kind']]}，"
        + "、".join(TYPE_NAMES[t] for t in tags["type"]),
        "- **方向：** " + "、".join(DIRECTION_NAMES[d] for d in tags["directions"]),
        "- **用到的指標：** " + ("、".join(tags["indicators"]) or "無"),
        f"- **TA-Lib：** {'`' + entry['talib'] + '`' if entry['talib'] else '沒有對應函式，用本專案的程式'}",
        f"- **加密貨幣歷史測試：** {HISTORY_NAMES[evidence['crypto_history']]}",
        "",
        "## 怎麼認",
        "",
        text["recognise"],
        "",
        "## 代表什麼",
        "",
        text["meaning"],
        "",
        "## 什麼時候失效",
        "",
        text["fails"],
        "",
    ]
    setups = entry["rule"]["setups"]
    if entry["kind"] == "STRATEGY":
        for title, key in (("進場", "entry"), ("出場", "exit"), ("停損", "stop")):
            lines += [f"## {title}", "", text[key], ""]
    if setups:
        lines += ["## 規則檔怎麼做", "", *map(setup_line, setups), ""]
        added = list(dict.fromkeys(a for s in setups for a in s.get("added_by_us", ())))
        if added:
            names = "、".join(ADDED_NAMES[a] for a in added)
            lines += [f"來源沒有寫、由本專案補上的部分：{names}。", ""]
    elif "use" in text:
        lines += ["## 規則檔怎麼做", "", text["use"], ""]
    lines += [
        "## 適合的行情",
        "",
        f"- **教科書說法：** {'、'.join(MARKET_NAMES[m] for m in market['textbook'])}。"
        f"{market['textbook_text']}",
        f"- **實測：** {market['tested'] or '還沒有。'}",
        "",
        "## 證據",
        "",
    ]
    lines += [f"- {item['text']}" for item in evidence["source_statistics"]]
    if evidence["note"]:
        lines.append(f"- {evidence['note']}")
    lines += [f"- 紀錄：[{p}](../../../{p})" for p in evidence["references"]]
    if lines[-1] == "":
        lines.append("- 來源沒有提供統計。")
    if "crypto_note" in text:
        lines += ["", "## 用在加密貨幣要注意", "", text["crypto_note"]]
    lines += ["", "## 來源", ""]
    for source in entry["sources"]:
        mark = "" if source["read"] else "（延伸閱讀，寫這條時沒有讀這一頁）"
        lines.append(f"- {source['site']}：<{source['url']}>{mark}")
    return "\n".join(lines) + "\n"


def readme(entries: Mapping[str, Mapping[str, Any]]) -> str:
    rows = list(entries.values())
    lines = [
        "# 型態與策略知識庫 V0.1",
        "",
        "<!-- 由 scripts/build_knowledge_base.py 產生，不要直接修改。 -->",
        "",
        "給 crypto 的分析師查用的型態、基底策略和指標。每條有三份：",
        "",
        "1. **說明**（`.md`）：怎麼認、什麼時候失效，策略另外寫進場、出場、停損和適合的行情。",
        "2. **規則檔**（同名的 `.json`）：固定格式，程式可以直接讀。",
        "3. **程式碼**（`src/crypto_autopilot/knowledge/`）：算出訊號、停損和停利，附測試。",
        "",
        "**收錄不代表會賺錢。** 沒有任何一條通過這個專案的歷史驗證。"
        "「測過，不合格」是本專案測過同一規則或很接近的規則；其餘都還沒測。",
        "現有的分析師和模擬交易都沒有用到這裡的內容。",
        "",
        "怎麼使用、格式和限制見 [docs/KNOWLEDGE_BASE_V0_1.md](../docs/KNOWLEDGE_BASE_V0_1.md)。",
        "給程式讀的總目錄是 [index.json](index.json)。",
        "",
    ]
    for kind, folder in KINDS.items():
        chosen = [e for e in rows if e["kind"] == kind]
        if not chosen:
            continue
        lines += [
            f"## {KIND_NAMES[kind]}（{len(chosen)}）",
            "",
            "| 名稱 | 類型 | 方向 | 指標 | TA-Lib | 教科書說的行情 | 歷史測試 | 備註 |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
        for entry in chosen:
            tags, slug = entry["tags"], entry["id"].split(".")[1]
            remarks = []
            if tags["needs_gap"]:
                remarks.append("要跳空，加密貨幣很少出現")
            if any(
                s["agrees_with_textbook"] is False
                for s in entry["evidence"]["source_statistics"]
            ):
                remarks.append("股票統計和教科書方向相反")
            lines.append(
                f"| [{entry['name']['zh']}](entries/{folder}/{slug}.md) | "
                + " | ".join(
                    (
                        "、".join(TYPE_NAMES[t] for t in tags["type"]),
                        "、".join(DIRECTION_NAMES[d] for d in tags["directions"]),
                        "、".join(tags["indicators"]) or "無",
                        f"`{entry['talib']}`" if entry["talib"] else "無",
                        "、".join(MARKET_NAMES[m] for m in entry["suited_market"]["textbook"]),
                        "不合格"
                        if entry["evidence"]["crypto_history"] == "REJECTED"
                        else "未測",
                        "；".join(remarks) or "無",
                    )
                )
                + " |"
            )
        lines.append("")
    return "\n".join(lines)


def outputs(root: Path) -> dict[Path, str]:
    entries = load_entries(root)
    base = root / "knowledge"
    files = {
        base / "entries" / f"{name.replace('.', '/', 1)}.md": page(entry)
        for name, entry in entries.items()
    }
    index = {
        "schema": "qookey-knowledge-index-v0.1",
        "status": "RESEARCH_ONLY",
        "counts": {k: sum(e["kind"] == k for e in entries.values()) for k in KINDS},
        "entries": [index_row(entry) for entry in entries.values()],
    }
    rows = ",\n    ".join(json.dumps(r, ensure_ascii=False) for r in index.pop("entries"))
    head = json.dumps(index, ensure_ascii=False, indent=2)[:-2]
    files[base / "index.json"] = f'{head},\n  "entries": [\n    {rows}\n  ]\n}}\n'
    files[base / "README.md"] = readme(entries)
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    files = outputs(ROOT)
    pages = set((ROOT / "knowledge" / "entries").glob("*/*.md"))
    stale = [p for p, t in files.items() if not p.is_file() or p.read_text("utf-8") != t]
    orphans = sorted(pages - set(files))
    if check:
        for path in [*stale, *orphans]:
            print(f"out of date: {path.relative_to(ROOT)}")
        return 1 if stale or orphans else 0
    for path, text in files.items():
        path.write_text(text, encoding="utf-8")
    print(f"wrote {len(stale)} of {len(files)} files, {len(orphans)} orphan pages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
