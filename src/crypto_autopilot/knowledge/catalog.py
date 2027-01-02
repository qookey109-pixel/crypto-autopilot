"""Expand the hand-written tags into one row per entry and note, and check who may use what.

The tags never copy a test result. They are read from the entries, so a later result shows up here by itself.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .collections import TITLES

USES = {"REGIME": "判斷行情", "ENTRY": "進場", "EXIT": "出場", "RISK": "風險控制",
        "TESTING": "測試與成交", "DATA": "讀懂資料"}
ROLES = {"RULE": "可計算的規則", "TOOL": "指標讀數", "DEFINITION": "定義與算法",
         "HYPOTHESIS": "待驗證假說", "RECORD": "專案測試紀錄", "CASE": "公開案例"}
STATUS = {"UNTESTED": "待驗證", "REJECTED": "測過，不合格", "RECORDED": "已有測試結論",
          "REFERENCE": "背景知識，不需要測"}
ANALYSTS = {"SHARED": "共用", "sam": "2140 Sam", "cryptocred": "CryptoCred", "gcr": "GCR",
            "aoa": "AOA", "richmanbtc": "richmanbtc", "hayes": "Arthur Hayes",
            "brandt": "Peter Brandt"}
NOTE_ROLES = {"definition": "DEFINITION", "hypothesis": "HYPOTHESIS", "record": "RECORD",
              "public_case": "CASE"}
NOTE_STATUS = {"HYPOTHESIS": "UNTESTED", "RECORD": "RECORDED"}
ACCESS = {"HISTORY": "免費，查得到當時的數字", "FORWARD": "免費，但要從現在開始自己存",
          "BACKGROUND": "沒有可用的免費資料，只當背景"}
FIELDS = {"schema", "status", "subjects", "tools", "exceptions", "same_as", "variants", "data",
          "analysts"}


def need(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def check_uses(values: Any, where: str) -> list[str]:
    need(isinstance(values, list) and bool(values) and len(values) == len(set(values))
         and set(values) <= set(USES), f"{where}: invalid use")
    return [u for u in USES if u in values]


def expand(
    tags: Mapping[str, Any], entries: Mapping[str, Any], paths: Mapping[str, Any],
    documents: Mapping[str, Any],
) -> dict[str, Any]:
    need(set(tags) == FIELDS and tags["schema"] == "qookey-knowledge-tags-v0.1"
         and tags["status"] == "RESEARCH_ONLY", "invalid knowledge tags")
    exceptions = tags["exceptions"]
    items: dict[str, dict[str, Any]] = {}
    for key, entry in entries.items():
        rule = bool(entry["rule"]["setups"])
        default = ["ENTRY", "EXIT"] if rule else list(dict.fromkeys(
            u for t in entry["tags"]["type"] for u in tags["tools"].get(t, ())))
        rejected = entry["evidence"]["crypto_history"] == "REJECTED"
        items[key] = {
            "use": check_uses(exceptions.get(key, default), key),
            "role": "RULE" if rule else "TOOL",
            "status": ("REJECTED" if rejected else "UNTESTED") if rule else "REFERENCE",
            "subject": entry["kind"].lower(),
        }
    sections = {s["id"]: s for s in paths["sections"]}
    need(set(tags["subjects"]) == set(sections) - {"basics"}, "every subject needs one default use")
    for name, section in sections.items():
        for item in section["items"]:
            key = f"note.{item['topic']}"
            use = exceptions.get(key) or tags["subjects"].get(name)
            need(use is not None, f"{key}: a basic note needs its own use")
            role = NOTE_ROLES[item["evidence"]]
            items[key] = {"use": check_uses(use, key), "role": role,
                          "status": NOTE_STATUS.get(role, "REFERENCE"), "subject": name}
    need(set(exceptions) <= set(items), f"unknown ids: {sorted(set(exceptions) - set(items))}")

    for key, source in tags["data"].items():
        need((key in sections or key in items) and set(source) == {"access", "what", "source", "note"}
             and source["access"] in ACCESS and all(v.strip() for v in source.values()),
             f"{key}: invalid data source")
    for key, row in items.items():
        source = tags["data"].get(key) or tags["data"].get(row["subject"])
        if source:
            row["data"] = source["access"]

    for key, target in tags["same_as"].items():
        need(key in items and target in items and key != target and target not in tags["same_as"],
             f"{key}: invalid same_as")
        items[key]["same_as"] = target

    # Cases, failure reviews and relations point at notes. Keep the way back on each note.
    for kind, document in documents.items():
        for record in document["items"]:
            topics = ([record["from"], record["to"]] if kind == "relations" else
                      [*([record["id"]] if kind == "reviews" else []), *record["related"]])
            for topic in topics:
                items[f"note.{topic}"].setdefault("linked", []).append(f"{kind}.{record['id']}")

    variants: dict[str, dict[str, Any]] = {}
    for key, item in tags["variants"].items():
        need(set(item) == {"parent", "name", "use", "status"} and item["status"] == "UNTESTED"
             and bool(item["name"].strip()) and items.get(item["parent"], {}).get("role") == "RULE"
             and key not in items and key.startswith(item["parent"].split(".")[1] + "."),
             f"{key}: invalid variant")
        variants[key] = {**item, "use": check_uses(item["use"], key)}

    need(set(tags["analysts"]) == set(ANALYSTS), "unknown or missing analyst")
    users: dict[str, list[str]] = {}
    lists = {}
    for who in ANALYSTS:
        chosen = tags["analysts"][who]
        need(set(chosen) == {"uses", "counterexamples"}, f"{who}: invalid list")
        for key, use in chosen["uses"].items():
            known = items.get(key) or variants.get(key)
            need(known is not None and known["status"] != "REJECTED" and "same_as" not in known,
                 f"{who}: {key} cannot be used")
            check_uses(use, f"{who}: {key}")
            need(known.get("data") != "BACKGROUND" or not {"ENTRY", "EXIT"} & set(use),
                 f"{who}: {key} has no free data, so it cannot open or close a trade")
            users.setdefault(key, []).append(who)
        for key in chosen["counterexamples"]:
            need(items.get(key, {}).get("status") in ("REJECTED", "RECORDED")
                 and key not in chosen["uses"], f"{who}: {key} is not a rejected rule or record")
        lists[who] = {"name": ANALYSTS[who], **chosen}
    shared = set(tags["analysts"]["SHARED"]["uses"])
    for key, names in users.items():
        need(key not in shared or names == ["SHARED"], f"{key}: shared items are not listed twice")
        need(key in shared or len(names) == 1, f"{key}: used by two analysts, so it is shared")
    for key, row in [*items.items(), *variants.items()]:
        row["analysts"] = users.get(key, [])
    return {"items": items, "variants": variants, "data": dict(tags["data"]), "analysts": lists}


def catalog_page(
    catalog: Mapping[str, Any], links: Mapping[str, str], subjects: Mapping[str, str],
    documents: Mapping[str, Any],
) -> str:
    items, variants = catalog["items"], catalog["variants"]
    rows = [*items.values(), *variants.values()]

    def link(key: str) -> str:
        return (f"[{variants[key]['name']}]({links[variants[key]['parent']]})"
                if key in variants else f"[{links[key + '#name']}]({links[key]})")

    def table(head: str, names: Mapping[str, str], field: str) -> list[str]:
        out = [f"| {head} | 筆數 |", "| --- | ---: |"]
        for key, name in names.items():
            found = sum(key in r[field] if isinstance(r[field], list) else r.get(field) == key
                        for r in rows)
            out.append(f"| {name} | {found} |")
        return [*out, ""]

    lines = [
        "# 知識目錄", "", "<!-- 由 scripts/build_knowledge_base.py 產生，請改 tags.json。 -->", "",
        "[回知識庫](README.md) · [標籤原檔](tags.json) · [目錄資料](catalog.json)", "",
        f"共 {len(items)} 筆知識和 {len(variants)} 個變化版，依用途、可信度和使用者整理。原文沒有搬動，"
        "點名稱會回到原本的頁面。目前沒有任何規則通過專案的歷史驗證，「待驗證」只能在研究區試。", "",
        "## 依用途", "", "一筆可以有兩種以上的用途。", "", *table("用途", USES, "use"),
        "## 依可信度", "", *table("狀態", STATUS, "status"),
        "## 依主題", "", "| 主題 | 主要用途 | 定義 | 待驗證 | 紀錄與案例 |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for key, title in subjects.items():
        chosen = [r for r in items.values() if r["subject"] == key]
        uses = [u for u in USES if sum(u in r["use"] for r in chosen) * 3 >= len(chosen)]
        count = {r: sum(x["role"] == r for x in chosen) for r in ROLES}
        lines.append(
            f"| [{title}](research/paths.md#path-{key}) | {'、'.join(USES[u] for u in uses)} | "
            f"{count['DEFINITION']} | {count['HYPOTHESIS']} | {count['RECORD'] + count['CASE']} |")
    lines += ["", "## 免費資料", "",
              "這裡只列查證過的項目，沒有列出的主題還沒查。標成「只當背景」的內容不能當作進場或出場理由。", "",
              "| 主題或筆記 | 資料 | 能不能用 | 來源 | 注意 |", "| --- | --- | --- | --- | --- |"]
    for key, row in catalog["data"].items():
        name = f"[{subjects[key]}](research/paths.md#path-{key})" if key in subjects else link(key)
        lines.append(f"| {name} | {row['what']} | {ACCESS[row['access']]} | {row['source']} | "
                     f"{row['note']} |")
    lines += ["", "## 三種資料庫", "", "它們連到上面的筆記，不另外計數。", ""]
    lines += [f"- [{TITLES[kind]}](research/{kind}.md)　{len(doc['items'])} 筆"
              for kind, doc in documents.items()]
    lines += ["", "## 依分析師", "",
              "這是七位新分析師的草案，只供參考，不改現有的模擬帳戶和排名。兩位以上會用到的放在共用。"
              "沒有列出的知識表示還沒有人用，不代表沒用。", ""]
    for who in ANALYSTS:
        chosen = catalog["analysts"][who]
        lines += [f'<a id="{who}"></a>', "", f"### {ANALYSTS[who]}", ""]
        for key, use in chosen["uses"].items():
            row = items.get(key) or variants[key]
            lines.append(f"- {link(key)}　{'、'.join(USES[u] for u in use)}，{STATUS[row['status']]}")
        if chosen["counterexamples"]:
            lines += ["", "反例，專案測過不合格，不能當規則：" +
                      "、".join(link(k) for k in chosen["counterexamples"])]
        lines.append("")
    lines += ["## 變化版", "", "寫在原條目的「用在加密貨幣要注意」裡。原版不合格，不代表變化版也不合格，兩者要分開測。", "",
              "| 變化版 | 原條目 | 變化版狀態 | 原條目狀態 |", "| --- | --- | --- | --- |"]
    for key, row in variants.items():
        parent = row["parent"]
        lines.append(f"| {row['name']} | {link(parent)} | {STATUS[row['status']]} | "
                     f"{STATUS[items[parent]['status']]} |")
    same = [(k, r["same_as"]) for k, r in items.items() if "same_as" in r]
    if same:
        lines += ["", "## 重複的內容", "", "講的是同一件事，以右邊那筆為主。", ""]
        lines += [f"- {link(a)} 併入 {link(b)}" for a, b in same]
    return "\n".join(lines) + "\n"
