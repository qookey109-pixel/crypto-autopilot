"""Write the readable pages and the index of the knowledge base from its entry files.

The rule entries and the separate research JSON are the sources. Run without arguments after changing an entry, or with
--check to fail when a page or the index is out of date. No network and no TA-Lib needed.
"""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from crypto_autopilot.knowledge.cards import SITUATIONS, Card, cards
from crypto_autopilot.knowledge.catalog import catalog_page, expand
from crypto_autopilot.knowledge.collections import NAV, TITLES, collection_pages
from crypto_autopilot.knowledge.context import page_data
from crypto_autopilot.knowledge.entries import KINDS, index_row, load_entries
from crypto_autopilot.knowledge.rules import needs_data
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
DATA_NAMES = {"funding": "資金費率", "open_interest": "未平倉量",
              "taker_delta": "主動買賣量差"}
ADDED_NAMES = {
    "stop": "停損", "target": "停利", "max_hold_bars": "最長持有", "exit_when": "出場條件",
    "prior_trend_ema10": "用 EMA10 判斷先前走勢", "entry": "進場細節", "short": "放空方向", "long": "做多方向",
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
    market, extra = entry["suited_market"], needs_data(entry["rule"])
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
        *([f"- **K 線以外還要：** {'、'.join(DATA_NAMES[k] for k in extra)}"] if extra else []),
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


def unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("duplicate key in research data")
    return data


def study_paths(
    document: Mapping[str, Any], guide: Mapping[str, Any]
) -> tuple[str, dict[str, tuple[str, str, str]]]:
    """Build a navigation view, never a second set of topics or trading rules."""
    labels = {"definition": "定義與計算", "hypothesis": "待驗證假說", "record": "既有研究結果"}
    if (set(document) != {"schema", "status", "evidence", "sections"}
            or document["schema"] != "qookey-knowledge-study-paths-v0.1"
            or document["status"] != "RESEARCH_ONLY"
            or document["evidence"] not in (labels, {**labels, "public_case": "公開案例"})
            or not document["sections"]):
        raise ValueError("invalid study paths")
    topics = {t["id"]: (g["id"], t["question"]) for g in guide["groups"] for t in g["topics"]}
    records = {t["id"] for g in guide["groups"] for t in g["topics"]
               if t["example"].startswith("專案紀錄｜")}
    group_titles = {g["id"]: g["title"] for g in guide["groups"]}
    menu: list[str] = []
    lines: list[str] = []
    seen: set[str] = set()
    notes: dict[str, tuple[str, str, str]] = {}
    for section in document["sections"]:
        slug, title = section["id"], section["title"]
        if (set(section) != {"id", "title", "focus", "scope", "example", "items"}
                or not re.fullmatch("[a-z][a-z0-9_]*", slug) or slug in seen
                or not section["items"] or not all(section[k].strip() for k in
                                                  ("title", "focus", "scope", "example"))):
            raise ValueError(f"invalid or duplicate section: {slug}")
        seen.add(slug)
        menu.append(f"- [{title}](#path-{slug})（{len(section['items'])} 筆）")
        if slug == "basics":
            # Keep the original links from earlier versions of the research pages.
            lines.extend(['<a id="basics"></a>', ""])
        previous_group = ""
        lines.extend([
            f'<a id="path-{slug}"></a>', "", "## " + title, "", section["focus"], "",
            "**判讀限制**　" + section["scope"], "", "> " + section["example"], "",
        ])
        for item in section["items"]:
            key = item["topic"]
            label = document["evidence"].get(item["evidence"])
            if (set(item) != {"topic", "evidence", "invalid_if"} or key not in topics
                    or key in notes or not label or not item["invalid_if"].strip()
                    or (item["evidence"] == "record") != (key in records)
                    or (item["evidence"] == "public_case") != (slug == "events")):
                raise ValueError(f"invalid or duplicate study reference: {key}")
            group, question = topics[key]
            if slug == "basics" and group != previous_group:
                if previous_group:
                    lines.append("")
                lines.extend(["### " + group_titles[group], ""])
                previous_group = group
            lines.append(f"- [{question}]({group}.md#note-{key})　{label}")
            notes[key] = (slug, label, item["invalid_if"])
        lines.extend(["", "[回主題目錄](#topics)", ""])
    basic_count = len(topics) - len(notes)
    if "basics" in seen and basic_count:
        raise ValueError(f"missing study references: {sorted(topics.keys() - notes.keys())}")
    if basic_count:
        # Older indexes only listed thematic sections. Render the unassigned entries as before.
        menu.append(f"- [基本條目（{basic_count}）](#basics)")
        lines.extend(['<a id="basics"></a>', "", "## 基本條目", ""])
        for group_data in guide["groups"]:
            remaining = [t for t in group_data["topics"] if t["id"] not in notes]
            if not remaining:
                continue
            lines.extend(["### " + group_data["title"], ""])
            for topic in remaining:
                lines.append(f'- [{topic["question"]}]({group_data["id"]}.md#note-{topic["id"]})')
            lines.append("")
        lines.extend(["[回主題目錄](#topics)", ""])
    subject_count = len(seen)
    if "basics" in seen:
        subject_count -= 1
        basic_count = sum(slug == "basics" for slug, _, _ in notes.values())
    summary = (f"共 {len(topics)} 筆研究條目。{subject_count} 個主題收錄 "
               f"{len(topics) - basic_count} 筆，另有 {basic_count} 筆基本條目。")
    details = ("每筆可查方法、算例、核對方式、判讀限制與來源。" if "basics" in seen else
               "每筆可查方法、算例、核對方式與來源。主題條目另列判讀限制。")
    intro = [
        "# 研究實例導讀", "", GENERATED, "",
        "[回總目錄](../README.md) · [主題索引](paths.json) · [研究索引](index.json)", "",
        NAV.replace("(research/", "("), "",
        summary, "",
        details + "公開案例的事件有原始出處，教學算例採假設數字。既有研究維持原判定。", "",
        '<a id="topics"></a>', "", "## 主題", "",
    ]
    return "\n".join([*intro, *menu, "", *lines]), notes


def study_page(
    group: Mapping[str, Any], entries: Mapping[str, Any], guide: Mapping[str, Any],
    notes: Mapping[str, tuple[str, str, str]],
    related: Mapping[str, list[str]] | None = None,
) -> str:
    lines = [
        "# " + group["title"], "", GENERATED, "",
        "[回總目錄](../README.md) · [研究索引](index.json)", "", group["summary"], "",
    ]
    if group["id"] == "prediction":
        lines.extend(["[查 43 欄的輸入、週期與縮放](features.md)", ""])
    for topic in group["topics"]:
        key = topic["id"]
        note = notes.get(key)
        lines.extend([f'<a id="note-{key}"></a>', ""])
        lines.extend(["## " + topic["question"], ""])
        if note:
            lines.extend([f"**{note[1]}** · [回導讀](paths.md#path-{note[0]})", ""])
        else:
            lines.extend(["[回基本條目](paths.md#basics)", ""])
        lines.extend([topic["method"], "", "> " + topic["example"], "",
                      "**核對方式**　" + topic["check"], ""])
        if note:
            lines.extend(["**判讀限制**　" + note[2], ""])
        refs = " · ".join(study_link(k, entries, guide) for k in topic["refs"])
        lines.extend(["延伸查閱　" + refs, ""])
        if related and key in related:
            lines.extend(["相關紀錄　" + " · ".join(related[key]), ""])
    if group["id"] == "failures":
        lines.extend(['<a id="rejected"></a>', ""])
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

想照用途、可信度或分析師找，請看[知識目錄](catalog.md)。查型態和指標的計算方式，請看四類規則。查幣圈案例、計算方法和研究限制，請從研究導讀開始。

## 按主題查

[研究導讀（{sum(len(g['topics']) for g in guide['groups'])} 筆條目）](research/paths.md) · [主題索引](research/paths.json)

{NAV}

可從[基本條目](research/paths.md#basics)、[回測反例](research/paths.md#path-sample_audit)、[清算差額](research/paths.md#path-settlement_audit)或[模型投票](research/paths.md#path-ensemble_audit)開始。每筆列出核對方式與判讀限制。

## 從實例查

[102 種型態圖解與反例](atlas/README.md) · [{sum(e['kind'] == 'STRATEGY' for e in rows)} 套策略的適用行情與誤判](atlas/strategies.md) · [適用結果卡](cards/README.md) · [歷史驗證與可比條件](atlas/evidence.md)

圖解用合成行情檢查規則，歷史結果另列來源。要查週期衝突和訊號重複，先看[預測方法](research/prediction.md)。要查未平倉量、清算和跨市場關係，先看[市場結構](research/market.md)。

## 規則目錄

{navigation}

每條有說明、JSON 規則與測試。收錄不表示獲利，尚無條目通過專案的歷史驗證。「不合格」指原規則或近似做法未通過，方向與測試範圍以各條證據為準。

## 研究筆記

| 主題 | 條目數 | 從這裡開始 |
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
            extra = needs_data(entry["rule"])
            if extra:
                remarks.append("另需" + "、".join(DATA_NAMES[k] for k in extra))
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


# Each page is a view of a stable rule id. Pictures stop at the decision bar.
ATLAS = {
    'index': '''# 102 種型態圖解

[回知識庫](../README.md) · [按策略查行情](strategies.md) · [歷史驗證](evidence.md) · [結構化圖例](index.json)

每張圖左邊用合成資料畫到確認收盤為止。K 線圖取末十根，藍色為收高、橘色為收低。較長的圖表型態用收盤折線呈現，紫色虛線標出規則的參考價。原規則仍以完整的開高低收、成交量與暖機資料判讀。

右邊的虛線表示確認後兩種互斥的假設走法，上下位置只區分高低，不按比例。確認收盤是計算基準。既有回放採下一根開盤為模擬進場價，若已越過停損或目標就跳過。本圖不提供未來開盤。若同一根同時觸及兩價，實際順序未知，回放保守計為停損。六種純觀察型態不提供交易價位。

以下點選名稱即可對照易混淆的型態。每例連回原條目，包含辨識方法、方向、適用條件與證據。

{links}
''',
    'part': '''# {heading}　{first}–{last}

[全部圖例](README.md) · [歷史證據](evidence.md) · [回知識庫](../README.md)

左圖為合成行情，截止於確認收盤。右圖為兩種可能的後續，僅示意高低順序。數字以原規則計算，最多顯示六位小數，未假定成交。回放另看下一根開盤，已越過目標或停損就跳過，持有時同棒雙觸先算停損。點選原規則可查訊號、期限和出場依據。

{items}

[回型態圖解](README.md)
''',
    'item': '''<a id="{slug}"></a>

## {name}

[查原規則](../entries/{folder}/{slug}.md) · [對照{other}]({compare_url})

{distinguish}

![{name}的合成行情及判讀](figures/{slug}.svg)

{levels}

**失效判讀**　{fails}''',
    'lines': '''<svg xmlns="http://www.w3.org/2000/svg" width="720" height="252" viewBox="0 0 720 252" lang="zh-TW">
<title>{title}</title>
<rect width="720" height="252" rx="12" fill="#f6f8fc"/>
<g font-family="system-ui, sans-serif" font-size="18" fill="#112640">
<text x="20" y="30" font-weight="700">合成行情 · 第 {bar} 根確認</text>
<text x="388" y="30" font-weight="700">{heading}</text>
<path d="M360 18V234" stroke="#b8c7d8"/>
<rect x="18" y="46" width="323" height="151" rx="6" fill="#fff"/>
<path d="M22 83H337 M22 122H337 M22 161H337" stroke="#e1e7f0"/>
{series}
{level}
<circle cx="{end_x}" cy="{end_y}" r="4.5" fill="#15263e" stroke="#fff" stroke-width="1.5"/>
<text x="20" y="230" font-size="17" fill="#533a98">{foot}</text>
<path d="M392 122L433 88L449 94L480 65H500" fill="none" stroke="{upper_ink}" stroke-width="3" stroke-dasharray="6 4"/>
<path d="M392 122L425 155L449 145L482 180H500" fill="none" stroke="{lower_ink}" stroke-width="3" stroke-dasharray="6 4"/>
<circle cx="392" cy="122" r="5" fill="#15263e"/>
<text x="511" y="71" font-weight="700" fill="{upper_ink}">{upper}</text>
<text x="511" y="128">收盤 {price}</text>
<text x="511" y="186" font-weight="700" fill="{lower_ink}">{lower}</text>
<text x="388" y="230" font-size="16" fill="#485c76">假設路徑 · 非實際成交</text>
</g>
</svg>
''',
    'candle': '''<path d="M{x} {high}V{low}" stroke="{ink}" stroke-width="2"/><rect x="{left}" y="{top}" width="16" height="{height}" fill="{ink}"/>''',
    'curve': '''<polyline points="{points}" fill="none" stroke="#135b9f" stroke-width="2.6" stroke-linejoin="round"/>''',
    'level': '''<path d="M20 {y}H340" stroke="#6950a1" stroke-width="1.8" stroke-dasharray="5 4"/>''',
    'matrix': '''# {count} 套策略的適用行情與誤判

[回知識庫](../README.md) · [查歷史樣本和失敗原因](evidence.md) · [比較索引](strategies.json)

先辨認大方向，再比較波動高低。緩漲可以同時是上漲和低波動，波動很大也可能只在區間內來回。下方行情來自各條的教材標籤，未經績效認證。點選策略名稱查看公式、進出場和證據範圍。

- **有方向的回檔**　查長線排列還在不在，將順勢拉回和跌破趨勢分開。參考 [EMA 回檔](../entries/strategy/trend_pullback.md)。
- **區間邊界**　先看收盤留在外面還是回到裡面。參考 [區間回歸](../entries/strategy/range_bounce.md) 和 [假突破](../entries/strategy/failed_breakout.md)。
- **收斂後擴張**　把先前的安靜和後來的方向分開計時。參考 [帶寬壓縮](../entries/strategy/bollinger_squeeze.md)。
- **跳空或極端波動**　先查[深度與缺報](../research/execution.md)及[風險情境](../research/risk.md)。資料不足時保留未知。

| 原規則 | 教材行情 | 最易誤判的地方 | 對照規則 | 原證據 |
| --- | --- | --- | --- | --- |
{rows}

「未通過」可能只適用於某個方向或相近做法。例如假突破原紀錄只測過放空。完整結果和限制見[失敗案例](../research/failures.md)。多項條件同時成立時，先做[訊號去重和衝突檢查](../research/prediction.md)，再比[增量效果](../research/validation.md)。
''',
}


def price(value: float) -> str:
    return f"{value:.6f}".rstrip("0").rstrip(".")


def plot_series(row: Mapping[str, Any]) -> dict[str, Any]:
    points = row["plot"]
    candles = isinstance(points[0], list)
    values = [v for item in points for v in item] if candles else list(points)
    level = row["level"]
    if level is not None:
        values.append(level)
    low, high = min(values), max(values)

    def x(i: int) -> int:
        return 36 + 32 * i if candles else 25 + int(0.5 + 307 * i / (len(points) - 1))

    def y(v: float) -> int:
        return 187 - int(0.5 + 131 * (v - low) / (high - low or 1))

    if candles:
        series = "\n".join(
            ATLAS["candle"].format(
                x=x(i), high=y(h), low=y(lo), left=x(i) - 8, top=min(y(o), y(c)),
                height=max(2, abs(y(c) - y(o))), ink="#145a9c" if c >= o else "#bb4a15",
            )
            for i, (o, h, lo, c) in enumerate(points)
        )
    else:
        coords = " ".join(f"{x(i)},{y(v)}" for i, v in enumerate(points))
        series = ATLAS["curve"].format(points=coords)
    return dict(
        series=series, end_x=x(len(points) - 1), end_y=y(row["reference"]),
        level="" if level is None else ATLAS["level"].format(y=y(level)),
        foot="末十根 · 藍漲，橘跌" if level is None else "參考價 " + price(level),
    )


def atlas_example(row: Mapping[str, Any], entry: Mapping[str, Any]) -> tuple[str, str]:
    name, direction = entry["name"]["zh"], row["side"]
    side = DIRECTION_NAMES[direction] if direction else "只觀察"
    levels = f"第 {row['bar']} 根確認收盤 **{price(row['reference'])}**。"
    if row["level"] is not None:
        levels += f"參考價 **{price(row['level'])}**。"
    if direction:
        target, stop = "目標 " + price(row["target"]), "停損 " + price(row["stop"])
        upper, lower = target, stop
        upper_ink, lower_ink = "#006b57", "#a3302b"
        if direction == "SHORT":
            upper, lower = lower, upper
            upper_ink, lower_ink = lower_ink, upper_ink
        setup = next(s for s in entry["rule"]["setups"] if s["direction"] == direction)
        if row["signal"] == "NEUTRAL":
            relation = "低於" if direction == "LONG" else "高於"
            levels += f"型態本身中性。確認前第 1 根的 EMA10 {relation}第 6 根，才符合本例的背景條件。"
        levels += (f"本例模擬{side}，最長持有 {setup['max_hold_bars']} 根。"
                   f"若先達{target}，則觸及目標價。若先碰{stop}，則風險條件先觸發。到期未碰任一價需另計。")
    else:
        upper, lower = "後續收高", "後續收低"
        upper_ink = lower_ink = "#435a78"
        levels += "只觀察。後續收高、收低或仍在區間內都需另記，原規則沒有方向、停損和目標。"
    figure = ATLAS["lines"].format(
        title=f"{name} · {side}", bar=row["bar"], price=price(row["reference"]),
        heading="兩種路徑 · " + side if direction else "只觀察 · 沒有價位計畫",
        upper=upper, lower=lower, upper_ink=upper_ink, lower_ink=lower_ink,
        **plot_series(row),
    )
    return figure, levels


def study_results(root: Path, comparisons: Mapping[str, Any]) -> str:
    """Project published family results only. Never read price data or rerun a trial."""
    out = []
    sources = {
        "research/receipts/2026-12-22-price-family-evaluation-v0-2-completion.json",
        "research/receipts/2026-12-22-trend-family-evaluation-v0-1-completion.json",
    }
    for row in comparisons["studies"]:
        if row["source"] not in sources:
            raise ValueError("unknown evidence source")
        receipt = json.loads((root / row["source"]).read_text("utf-8"))
        result = receipt["families"][row["family"]]
        leader = result["diagnostic_leader"]
        validation = [
            dict(symbol=symbol, closed_trades=v["trades"], return_pct=round(v["base_return_pct"], 4),
                 stress_return_pct=round(v["stress_return_pct"], 4),
                 daily_drawdown_pct=round(v["daily_drawdown_pct"], 4), verdict=v["edge_verdict"])
            for symbol, v in result.get("validation", {}).items()
        ]
        out.append(dict(
            row, provider=receipt["source"]["provider"], symbols=receipt["source"]["symbols"],
            development_window_utc=receipt["update_period"], candidate_id=leader["candidate_id"],
            trial_count=result["candidate_count"], development_trades=leader["total_trades"],
            development_returns_pct=[round(v, 4) for v in leader["fold_return_pct"]],
            worst_fold_drawdown_pct=round(leader["worst_fold_drawdown_pct"], 4),
            selection_status=result["selection_status"], validation_opened=result["validation_opened"],
            validation=validation or None, verdict=result["outcome"],
        ))
    return json.dumps(dict(schema="qookey-knowledge-history-v0.1",
                           status="RESEARCH_ONLY", studies=out), indent=2) + "\n"


def atlas_outputs(root: Path, entries: Mapping[str, Any]) -> dict[Path, str]:
    folder = root / "knowledge" / "atlas"
    atlas = json.loads((folder / "index.json").read_text("utf-8"))
    comparisons = json.loads((folder / "strategies.json").read_text("utf-8"))
    files = {folder / "study_results.json": study_results(root, comparisons)}
    matrix = []
    for row in comparisons["strategies"]:
        entry = entries[row["id"]]
        markets = "、".join(MARKET_NAMES[k] for k in entry["suited_market"]["textbook"])
        verdict = "未通過" if entry["evidence"]["crypto_history"] == "REJECTED" else "未測"
        cells = (study_link(row["id"], entries, {}), markets, row["contrast"],
                 study_link(row["compare"], entries, {}), verdict)
        matrix.append("| " + " | ".join(cells) + " |")
    files[folder / "strategies.md"] = ATLAS["matrix"].format(
        count=len(matrix), rows="\n".join(matrix))
    pages, groups, links = {}, [], []
    for kind in ("CANDLESTICK", "CHART_PATTERN"):
        prefix, title = KINDS[kind], KIND_NAMES[kind]
        items = [e for e in atlas["examples"] if entries[e["id"]]["kind"] == kind]
        links.extend([f"## {title}（{len(items)}）", ""])
        for start in range(0, len(items), 9):
            chunk = items[start:start + 9]
            filename = f"{prefix}-{1 + start // 9}.md"
            groups.append((filename, title, start, chunk))
            names = []
            for example in chunk:
                key = example["id"]
                pages[key] = filename + "#" + key.split(".")[1]
                names.append(f"[{entries[key]['name']['zh']}]({pages[key]})")
            links.append("- " + " · ".join(names))
        links.append("")
    files[folder / "README.md"] = ATLAS["index"].format(links="\n".join(links).rstrip())
    for filename, title, start, chunk in groups:
        items_md = []
        for example in chunk:
            key, compare = example["id"], example["compare"]
            entry = entries[key]
            prefix, slug = key.split(".")
            picture, levels = atlas_example(example, entry)
            files[folder / "figures" / f"{slug}.svg"] = picture
            items_md.append(ATLAS["item"].format(
                slug=slug, name=entry["name"]["zh"], folder=prefix,
                other=entries[compare]["name"]["zh"], compare_url=pages[compare],
                distinguish=example["distinguish"], levels=levels, fails=entry["text"]["fails"],
            ))
        files[folder / filename] = ATLAS["part"].format(
            heading=title, first=start + 1, last=start + len(chunk), items="\n\n".join(items_md)
        )
    return files


def catalog_outputs(
    base: Path, entries: Mapping[str, Any], guide: Mapping[str, Any], paths: Mapping[str, Any],
    documents: Mapping[str, Any],
) -> dict[Path, str]:
    tags = json.loads((base / "tags.json").read_text("utf-8"), object_pairs_hook=unique_fields)
    catalog = expand(tags, entries, paths, documents)
    links = {k: f"entries/{k.replace('.', '/')}.md" for k in entries}
    links |= {k + "#name": e["name"]["zh"] for k, e in entries.items()}
    for group in guide["groups"]:
        for topic in group["topics"]:
            key = "note." + topic["id"]
            links |= {key: f"research/{group['id']}.md#note-{topic['id']}", key + "#name": topic["question"]}
    limits = {i["topic"]: i["invalid_if"] for s in paths["sections"] for i in s["items"]}
    blocks = [f'  "{name}": {{\n' + ",\n".join(
        f"    {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in catalog[name].items()
    ) + "\n  }" for name in catalog]
    head = '{\n  "schema": "qookey-knowledge-catalog-v0.1",\n  "status": "RESEARCH_ONLY",\n'
    return {
        base / "catalog.json": head + ",\n".join(blocks) + "\n}\n",
        base / "catalog.md": catalog_page(
            catalog, links, {s["id"]: s["title"] for s in paths["sections"]}, documents),
        base.parent / "web/data/analyst-knowledge.json": json.dumps(
            page_data(catalog, entries, guide, limits, links), ensure_ascii=False, indent=1) + "\n",
    }


CARD_TABLES = ("config/strategy_fit_table_v0_1.json",)
VERDICT_NAMES = {
    "SUITABLE": "適合", "NOT_SUITABLE": "不適合", "UNPROVEN": "還不能確定", "TOO_FEW": "資料太少",
}
SITUATION_NAMES = {
    f"{way}_{pace}": f"{a}、波動{b}"
    for way, a in (("UP", "上漲"), ("DOWN", "下跌"), ("MIXED", "盤整或方向不明"))
    for pace, b in (("ACTIVE", "大"), ("QUIET", "小"))
}
CHECK_NAMES = {
    "enough_trades": "每年至少 30 筆", "profit_every_year": "每年都賺",
    "clear_of_chance": "不像運氣", "most_settings_profit": "換參數也賺",
    "profit_after_stress_costs": "成本提高也賺", "profit_with_delisted_coins": "加入下市幣也賺",
    "profit_without_best_coins": "拿掉最賺的 5 個幣也賺",
}


def card_line(item: Card) -> str:
    result = "無" if item.mean_r is None else f"{item.mean_r:+.2f}R"
    failed = "、".join(CHECK_NAMES[k] for k in item.failed_checks) or "無"
    return (f"| {item.name} | {SITUATION_NAMES[item.situation]} | {VERDICT_NAMES[item.verdict]} | "
            f"{item.trades} | {result} | {failed} |")


def card_page(root: Path) -> str:
    """Show the cards of every finished table. Untested strategies are not listed."""
    lines = ["""# 適用結果卡

<!-- 由 scripts/build_knowledge_base.py 產生，不要直接修改。 -->

[回知識庫](../README.md) · [怎麼讀、怎麼更新](../../docs/KNOWLEDGE_BASE_V0_1.md#適用結果卡)

每張卡回答一件事：這套策略在這個週期、這種行情，過去扣掉成本後有沒有用。只有「適合」才可以在研究區試。其他三種和過期的卡，都先不要交易。沒有測過的策略不會出現在這裡。
"""]
    for path in CARD_TABLES:
        table = json.loads((root / path).read_text("utf-8"))
        found = list(cards(table))
        counts = " · ".join(
            f"{name} {sum(c.verdict == key for c in found)}" for key, name in VERDICT_NAMES.items())
        first = found[0]
        lines += [f"## 對照表 {table['version']}", "",
                  f"{counts}。計算日 {first.calculated_on}，{first.review_by} 後過期。"
                  f"[資料](../../{path}) · [測試報告](../../{table['report']})", ""]
        for period, rows in table["periods"].items():
            years = rows["learning_years"]
            lines += [f"### {period}", "",
                      f"{rows['provider']}，{rows['coins']} 個幣，{years[0][:10]} 到 {years[-1][:10]}（不含）。",
                      "", "| 策略 | 行情 | 結論 | 交易 | 平均每筆 | 沒過的項目 |",
                      "| --- | --- | --- | ---: | ---: | --- |"]
            lines += [card_line(c) for s in SITUATIONS for c in found
                      if c.period == period and c.situation == s]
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
    paths = json.loads((study / "paths.json").read_text("utf-8"), object_pairs_hook=unique_fields)
    files[study / "paths.md"], notes = study_paths(paths, guide)
    documents = {
        name: json.loads((study / f"{name}.json").read_text("utf-8"), object_pairs_hook=unique_fields)
        for name in TITLES
    }
    collections, related = collection_pages(documents, guide)
    for name, page_text in collections.items():
        files[study / f"{name}.md"] = page_text
    for group in guide["groups"]:
        files[study / f"{group['id']}.md"] = study_page(group, entries, guide, notes, related)
    files[study / "features.md"] = feature_page(features, entries, guide)
    files.update(atlas_outputs(root, entries))
    files.update(catalog_outputs(base, entries, guide, paths, documents))
    files[base / "cards" / "README.md"] = card_page(root)
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    files = outputs(ROOT)
    pages = set((ROOT / "knowledge" / "entries").glob("*/*.md"))
    pages.update((ROOT / "knowledge" / "research").glob("*.md"))
    atlas = ROOT / "knowledge" / "atlas"
    pages.update((atlas / "figures").glob("*.svg"))
    pages.update(p for p in atlas.glob("*.md") if p.name != "evidence.md")
    stale = [p for p, t in files.items() if not p.is_file() or p.read_text("utf-8") != t]
    orphans = sorted(pages - set(files))
    if check:
        for path in [*stale, *orphans]:
            print(f"out of date: {path.relative_to(ROOT)}")
        return 1 if stale or orphans else 0
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    print(f"wrote {len(stale)} of {len(files)} files, {len(orphans)} orphan pages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
