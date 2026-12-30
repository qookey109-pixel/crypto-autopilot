"""Write the readable pages and the index of the knowledge base from its entry files.

The rule entries and the separate research JSON are the sources. Run without arguments after changing an entry, or with
--check to fail when a page or the index is out of date. No network and no TA-Lib needed.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from crypto_autopilot.knowledge.entries import KINDS, index_row, load_entries
from crypto_autopilot.knowledge.research import SCALES, load_research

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


GENERATED = "<!-- 由 scripts/build_knowledge_base.py 產生，請修改研究索引或特徵對照檔。 -->"


def study_link(key: str, entries: Mapping[str, Any], guide: Mapping[str, Any]) -> str:
    if key in entries:
        name = entries[key]["name"]["zh"]
        path = "../entries/" + key.replace(".", "/") + ".md"
    else:
        source = guide["sources"][key]
        name, path = source["name"], source["path"]
        if not path.startswith("https://"):
            path = "../../" + path
    return f"[{name}]({path})"


def study_page(group: Mapping[str, Any], entries: Mapping[str, Any], guide: Mapping[str, Any]) -> str:
    lines = [
        "# " + group["title"], "", GENERATED, "",
        "[回總目錄](../README.md) · [研究索引](index.json)", "", group["summary"], "",
    ]
    if group["id"] == "prediction":
        lines.extend(["[查 43 欄的輸入、週期與縮放](features.md)", ""])
    for topic in group["topics"]:
        lines.extend([
            "## " + topic["question"], "", topic["method"], "",
            "> " + topic["example"], "", "**核對方式**　" + topic["check"], "",
            "延伸查閱　" + " · ".join(study_link(k, entries, guide) for k in topic["refs"]), "",
        ])
    if group["id"] == "failures":
        lines.extend(["""## 查回既有未通過紀錄

以下由原規則的證據欄位產生。部分只測過其中一個方向或近似規則，請點開查看測試範圍。這些連結不增加條目數。""", ""])
        for key, entry in entries.items():
            if entry["evidence"]["crypto_history"] == "REJECTED":
                lines.append("- " + study_link(key, entries, guide))
        lines.append("")
    return "\n".join(lines)


def feature_page(
    features: Mapping[str, Any], entries: Mapping[str, Any], guide: Mapping[str, Any]
) -> str:
    by_fn = {e["talib"]: k for k, e in entries.items() if e["kind"] == "INDICATOR"}
    lines = [f"""# 43 欄模型輸入對照

{GENERATED}

[回總目錄](../README.md) · [預測方法](prediction.md) · [欄位設定](features.json)

下表對照固定版本公開教材的 BTC/JPY 15 分鐘範例。每個函式只列一次，多輸出按函式順序排列。最後按欄名排序後才是完整輸入。這是研究用的特徵清單，與模型權重、進場訊號分開。

- H、L、C、V 分別是最高價、最低價、收盤價和成交量，M = (H + L) / 2，X 代表該欄原始輸出。
- 每列只使用當時已收盤的資料，暖機期缺值保留為空。STOCHF 只取第一欄。ATR 用於計算掛單距離，未列入這 43 欄。
- 同名只表示能查回相關概念。週期、輸出和縮放仍以此處的欄位設定為準。表中「補充」只解釋模型如何取值，不會新增同義指標。

| 教材欄位 | 輸入 | TA-Lib 與參數 | 轉換 | 知識庫 |
| --- | --- | --- | --- | --- |"""]
    notes = []
    for row in features["recipes"]:
        fn = row["fn"]
        names = "、".join(f"`{c}`" for c in row["columns"])
        inputs = " ".join(k[0].upper() for k in row["inputs"])
        params = ", ".join(f"{k}={v}" for k, v in row["params"].items())
        link = study_link(by_fn[fn], entries, guide) if fn in by_fn else "補充"
        lines.append(f"| {names} | {inputs} | `{fn}({params})` | {SCALES[row['scale']]} | {link} |")
        if "note" in row:
            notes.append(f"- **{fn}**　{row['note']}")
    lines.extend(["", "## 容易混淆的輸入", "", *notes, ""])
    lines.append("、".join(study_link(k, entries, guide) for k in ("indicator.sma", "indicator.midprice")))
    lines += ["", "來源　" + " · ".join(
        study_link(k, entries, guide) for k in (features["source"], "talib")
    ), ""]
    return "\n".join(lines)


def readme(entries: Mapping[str, Mapping[str, Any]], guide: Mapping[str, Any]) -> str:
    rows = list(entries.values())
    navigation = " · ".join(
        f"[{KIND_NAMES[kind]}（{sum(e['kind'] == kind for e in rows)}）](#{folder})"
        for kind, folder in KINDS.items()
    )
    sections = "\n".join(
        f"| [{g['title']}](research/{g['id']}.md) | {len(g['topics'])} | {g['summary']} |"
        for g in guide["groups"]
    )
    lines = [f"""# 交易知識庫

<!-- 由 scripts/build_knowledge_base.py 產生，不要直接修改。 -->

先選一個問題。要查型態和指標的計算方式，從四類規則開始。要判斷一次研究是否可靠，請看下面的六類研究筆記。

## 規則目錄

{navigation}

每條有說明、JSON 規則與測試。收錄不表示獲利，尚無條目通過專案的歷史驗證。「不合格」指原規則或近似做法未通過，方向與測試範圍以各條證據為準。

## 研究筆記

| 主題 | 問題數 | 從這裡開始 |
| --- | ---: | --- |
{sections}

[43 欄模型輸入對照](research/features.md) · [規則索引](index.json) · [研究索引](research/index.json) · [格式與使用說明](../docs/KNOWLEDGE_BASE_V0_1.md)

研究筆記只提供方法、算例與來源。既有條目以連結引用，筆記和模型欄位不計入可執行規則，也不連動模擬交易。
"""]
    for kind, folder in KINDS.items():
        chosen = [e for e in rows if e["kind"] == kind]
        if not chosen:
            continue
        lines += [
            f'<a id="{folder}"></a>',
            "",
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
    guide, features = load_research(root, entries)
    files[base / "README.md"] = readme(entries, guide)
    study = base / "research"
    for group in guide["groups"]:
        files[study / f"{group['id']}.md"] = study_page(group, entries, guide)
    files[study / "features.md"] = feature_page(features, entries, guide)
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    files = outputs(ROOT)
    pages = set((ROOT / "knowledge" / "entries").glob("*/*.md"))
    pages.update((ROOT / "knowledge" / "research").glob("*.md"))
    stale = [p for p, t in files.items() if not p.is_file() or p.read_text("utf-8") != t]
    orphans = sorted(pages - set(files))
    if check:
        subprocess.run([sys.executable, "-m", "tests.knowledge_atlas_examples", "--audit"],
                       cwd=ROOT, check=True)
        for path in [*stale, *orphans]:
            print(f"out of date: {path.relative_to(ROOT)}")
        return 1 if stale or orphans else 0
    for path, text in files.items():
        path.write_text(text, encoding="utf-8")
    print(f"wrote {len(stale)} of {len(files)} files, {len(orphans)} orphan pages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
