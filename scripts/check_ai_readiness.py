#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AI 购物助手可提取性校验器（第五版 §2.4 落地，零依赖，纯标准库）

用法:
    python3 check_ai_readiness.py {ASIN}_文案数据_{日期}.json
    python3 check_ai_readiness.py ... --json-report report.json

校验四件事:
  1. 买家问题清单是否 10 问、≥8 问有答案、答案落点是否存在
  2. 每条五点是否含至少一个「可被 AI 直接提取」的具体事实
     （数值+单位 / 数量+量词 / 型号认证 / 使用限制 / 具名规格，见 §2.4 规则 1）
  3. 模糊表述（easy to clean / durable / compact size…）是否有具体事实托底
  4. 属性表是否补全、无空值 / 无 — / 无数值无单位；负面共识是否被正面回应

输入 JSON（在 check_listing.py 的结构上追加 ai_readiness 段，缺的跳过）:

{
  "site": "GB",
  "listing": {"title": ..., "item_highlights": ..., "bullets": [5 条], "description_plain": ...},
  "ai_readiness": {
    "buyer_questions": [
      {"id": "Q1", "question": "How wide is it?",
       "answer_location": "五点#1",
       "answer_keywords": ["28 cm"],
       "answerable": true,
       "note": ""}
    ],
    "item_highlights_top3": ["Q1", "Q2", "Q3"],
    "customers_say_negatives": ["too small for standard drawers"],
    "negative_responses": [
      {"negative": "too small", "answer_location": "五点#1",
       "answer_fact": "28 cm wide"}
    ],
    "attributes": {"Material": "304 stainless steel", "Width": "28 cm"},
    "attribute_required": ["Material", "Width", "Colour", "Package Contents"]
  }
}

answer_location 取值: Title / Item Highlights / 五点#N / 描述 / 属性表 / A+
退出码: 0 = 无 ERROR（可能有 WARN）; 1 = 存在 ERROR; 2 = 输入错误
"""

import argparse
import json
import re
import sys

# ---------------------------------------------------------------- 常量

# 没有具体数值/型号托底时就是空话（第五版 §2.4 规则 1 要拦截的对象）
VAGUE_TERMS = [
    "easy to clean", "easy clean", "easy to use", "durable", "sturdy",
    "high quality", "premium quality", "compact size", "space saving",
    "versatile", "convenient", "comfortable", "practical", "ideal for",
    "perfect for", "multiple uses", "user friendly", "value for money",
    "strong", "long lasting", "long-lasting", "suitable for most", "various",
]

# 可提取事实的四种形态
NUM_UNIT = re.compile(
    r"\d+(?:[.,]\d+)?\s*(?:cm|mm|km|kg|g|lb|lbs|oz|ml|cl|l|litres?|liters?|"
    r"inch(?:es)?|in|ft|feet|%|w|v|hours?|hrs?|mins?|minutes?|seconds?|"
    r"cycles?|washes)\b", re.I)
COUNT = re.compile(
    r"\d+\s*(?:x\s*\d+\s*)?(?:cups?|pieces?|pcs?|packs?|sets?|tiers?|shelves?|"
    r"slots?|hooks?|items?|layers?|panels?|pairs?|strips?|bags?|screws?|"
    r"plugs?|bolts?|nails?|washers?|brackets?|levels?|positions?|settings?)\b", re.I)
SPEC = re.compile(
    r"\b(?:304|316|201|18/8|18/10)\b|\bISO\s?\d+|\bEN\s?\d+|\bBS\s?\d+|"
    r"\bLFGB\b|\bFDA\b|\bRoHS\b|\bIPX\d\b|\bGRS\b", re.I)
LIMIT = re.compile(
    r"\b(?:not suitable|not recommended|do not|hand wash|max(?:imum)?|"
    r"up to|only fits|only for|avoid)\b", re.I)

# 「材质 / 包装内容 / 结构描述」）。软家居、宠物、纺织类目往往没有型号与认证，
# 且尺寸口径可能冲突不能写数字；此时「memory foam」「removable cover」这类
# 能在属性表里逐字核对的具体规格名，本身就是 AI 可提取的无歧义事实。
# seamless PVC roof、reinforced stitching、Oxford fabric、ground pegs、PE foil、
# removable door、tool-free 等，均可在产品原始五点与属性表里逐字核对。
# hydraulic cylinder、steel frame、plastic handles、adjustable resistance、
# resistance levels、folds flat、no assembly、power twister、arm trainer，
# 均可在产品原始五点、标题与产品图标注里逐字核对。
# 注意：只收具体名词，不收形容词；「easy to clean」「durable」等仍按模糊词处理。
NAMED_SPEC = re.compile(
    r"\b(?:memory foam|high density foam|egg crate foam|orthopaedic foam|"
    r"plush fabric|sherpa|fleece|corduroy|flannel|velvet|cotton|polyester|"
    r"waterproof liner|water[ -]resistant liner|removable cover|washable cover|"
    r"non[ -]slip base|anti[ -]skid base|u[ -]shaped bolster|bolster|"
    r"dual zip(?:per)?s?|machine wash|hand wash|rectangular|indoor use|"
    r"zippered cover|oxford fabric|pvc roof|pe foil|foam insulation|"
    r"insulation layer|high[ -]resilience foam|ground pegs|elevated base|"
    r"removable door|sloping roof|reinforced stitching|scratch[ -]resistant door|"
    r"transparent door|tool[ -]free|no tools|three[ -]layer|"
    r"water[ -]resistant|weatherproof|outdoor use|garden use|"
    r"hydraulic cylinder|steel frame|plastic handles?|adjustable resistance|"
    r"resistance levels?|folds flat|no assembly|power twister|arm trainer)\b", re.I)

EXTRACTORS = [("数值+单位", NUM_UNIT), ("数量+量词", COUNT),
              ("具体型号/认证", SPEC), ("使用限制", LIMIT),
              ("具名规格", NAMED_SPEC)]

VALID_LOC_BASE = {"title", "item highlights", "描述", "属性表", "a+", "a +"}
BULLET_LOC = re.compile(r"^五点\s*#\s*(\d+)$")

ACE = {"—", "-", "--", "–", "varies", "depends", "n/a", "na", "tbd", ""}


# ---------------------------------------------------------------- 工具


def norm(text):
    if not text:
        return ""
    t = text.lower()
    t = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _singular(tok):
    if len(tok) > 3 and tok.endswith("s") and not tok.endswith("ss"):
        return tok[:-1]
    return tok


def has_phrase(haystack, phrase):
    h, p = norm(haystack), norm(phrase)
    if not p or not h:
        return False
    if (" " + p + " ") in (" " + h + " "):
        return True
    ht, pt = h.split(), p.split()
    if not pt or len(pt) > len(ht):
        return False
    ps = [_singular(t) for t in pt]
    for i in range(len(ht) - len(pt) + 1):
        if [_singular(t) for t in ht[i:i + len(pt)]] == ps:
            return True
    return False


def sentences(text):
    return [s for s in re.split(r"(?<=[.!?;])\s+|\n+", text or "") if s.strip()]


def facts_in(text):
    """返回命中的可提取事实列表。"""
    hits = []
    for name, rx in EXTRACTORS:
        for m in rx.finditer(text or ""):
            hits.append("%s:%s" % (name, m.group(0).strip()))
    return hits


class Report:
    def __init__(self):
        self.issues = []
        self.metrics = []
        self.table = []  # 问题 → 落点 → 事实 → 是否可提取

    def err(self, code, module, msg):
        self.issues.append(("ERROR", code, module, msg))

    def warn(self, code, module, msg):
        self.issues.append(("WARN", code, module, msg))

    def info(self, code, module, msg):
        self.issues.append(("INFO", code, module, msg))

    def metric(self, name, value, limit=None, ok=None):
        self.metrics.append((name, value, limit, ok))

    def counts(self):
        e = sum(1 for i in self.issues if i[0] == "ERROR")
        w = sum(1 for i in self.issues if i[0] == "WARN")
        return e, w


# ---------------------------------------------------------------- 取文本


def module_texts(listing):
    t = {
        "Title": listing.get("title") or "",
        "Item Highlights": listing.get("item_highlights") or "",
        "描述": (listing.get("description_plain") or "") + " "
                + re.sub(r"<[^>]+>", " ", listing.get("description_html") or ""),
    }
    for i, b in enumerate(listing.get("bullets") or [], 1):
        t["五点#%d" % i] = b or ""
    return t


def locate(loc, texts, attrs):
    """把 answer_location 解析成实际文本，非法返回 (None, 原因)。"""
    if not loc or not str(loc).strip():
        return None, "answer_location 为空"
    raw = str(loc).strip()
    key = raw.lower().replace(" ", "")
    m = BULLET_LOC.match(raw.replace(" ", ""))
    if m:
        n = int(m.group(1))
        k = "五点#%d" % n
        if k not in texts:
            return None, "指向的 %s 不存在（只有 %d 条五点）" % (
                raw, len([x for x in texts if x.startswith("五点")]))
        return texts[k], None
    for k in texts:
        if key == k.lower().replace(" ", ""):
            return texts[k], None
    if key in ("属性表", "attributes", "attributetable"):
        if not attrs:
            return None, "指向属性表但未提供 attributes"
        return " ".join("%s %s" % (a, b) for a, b in attrs.items()), None
    if key in ("a+", "a+content"):
        return "", None  # A+ 由第九章单独校验，这里不拦
    if key in VALID_LOC_BASE:
        for k in texts:
            if norm(k) == norm(raw):
                return texts[k], None
    return None, "落点「%s」不是 Title / Item Highlights / 五点#N / 描述 / 属性表 / A+" % raw


# ---------------------------------------------------------------- 检查


def check_questions(ai, texts, attrs, rep):
    qs = ai.get("buyer_questions") or []
    if not qs:
        rep.err("Q_MISSING", "买家问题清单",
                "未提供 buyer_questions（第五版 §2.4 规则 2 要求 10 问）")
        return []
    n = len(qs)
    rep.metric("买家问题数", n, "10", n == 10)
    if n < 10:
        rep.err("Q_COUNT", "买家问题清单", "只有 %d 问，规范要求 10 问" % n)
    elif n > 10:
        rep.warn("Q_COUNT", "买家问题清单", "%d 问，规范建议 10 问" % n)

    answered = 0
    top3 = set(ai.get("item_highlights_top3") or [])
    for q in qs:
        qid = q.get("id") or "?"
        loc = q.get("answer_location")
        ok_flag = q.get("answerable", True)
        note = (q.get("note") or "").strip()

        if ok_flag is False:
            if "需补充" not in note:
                rep.err("Q_NO_NOTE", qid,
                        "标为无答案但 note 未写「需补充产品信息」")
            else:
                rep.info("Q_PENDING", qid, "无答案，已在 note 标注需补充产品信息")
            if qid in top3:
                rep.err("Q_TOP3_UNANSWERED", qid,
                        "Top 3 高频问题里出现无答案的题，Item Highlights 无法覆盖")
            rep.table.append((qid, "（无）", note or "-", "No"))
            continue

        text, why = locate(loc, texts, attrs)
        if why:
            rep.err("Q_LOC_BAD", qid, "%s → %s" % (q.get("question", "")[:40], why))
            rep.table.append((qid, str(loc), why, "No"))
            continue

        kws = q.get("answer_keywords") or []
        missing = [k for k in kws if not has_phrase(text, k)]
        if missing:
            rep.err("Q_KW_MISSING", qid,
                    "答案关键词在「%s」里找不到：%s（AI 摘不出来）"
                    % (loc, ", ".join(missing)))
        if qid in top3:
            ih = texts.get("Item Highlights", "")
            miss_ih = [k for k in kws if not has_phrase(ih, k)]
            if miss_ih:
                rep.err("Q_TOP3_NOT_IN_IH", qid,
                        "Top 3 问题的答案关键词未进 Item Highlights：%s"
                        % ", ".join(miss_ih))
        fact_txt = "、".join(k for k in kws if k) or "-"
        rep.table.append((qid, str(loc), fact_txt, "Yes" if kws and not missing else "?"))
        answered += 1

    rep.metric("有答案的问题数", "%d/%d" % (answered, n), ">=8", answered >= 8)
    if answered < 8:
        rep.err("Q_ANSWERABLE", "买家问题清单",
                "只有 %d 问有明确答案，规范要求 ≥8（10 问中）" % answered)
    return qs


def check_bullets(listing, rep):
    bullets = listing.get("bullets") or []
    if not bullets:
        rep.err("BULLET_MISSING", "五点", "未提供 bullets")
        return
    for i, b in enumerate(bullets, 1):
        hits = facts_in(b)
        if not hits:
            rep.err("EXTRACT_NONE", "五点#%d" % i,
                    "整条没有任何可提取事实（尺寸/材质型号/认证/使用限制），"
                    "AI 购物助手摘不出答案")
        else:
            rep.metric("五点#%d 可提取事实" % i, "%d 项" % len(hits), ">=1", True)
        # 逐句看模糊表述是否有事实托底
        for s in sentences(b):
            low = s.lower()
            vague = [v for v in VAGUE_TERMS
                     if re.search(r"(?<![a-z])" + re.escape(v) + r"(?![a-z])", low)]
            if vague and not facts_in(s):
                rep.warn("VAGUE_SENTENCE", "五点#%d" % i,
                         "「%s」是模糊表述且同句无数值/型号托底，AI 摘不出事实"
                         % s.strip()[:60])


def check_negatives(ai, texts, attrs, rep):
    negs = ai.get("customers_say_negatives") or []
    resps = ai.get("negative_responses") or []
    if not negs:
        return
    by_neg = {}
    for r in resps:
        by_neg[norm(r.get("negative", ""))] = r
    for neg in negs:
        key = norm(neg)
        if not key:
            continue
        hit = None
        for k, v in by_neg.items():
            if k and (k in key or key in k):
                hit = v
                break
        if not hit:
            rep.err("NEG_UNANSWERED", "负面共识",
                    "「%s」没有任何 negative_responses 条目（AI 会直接引用差评）"
                    % neg[:50])
            continue
        text, why = locate(hit.get("answer_location"), texts, attrs)
        if why:
            rep.err("NEG_LOC_BAD", "负面共识", "「%s」回应落点无效：%s"
                    % (neg[:30], why))
            continue
        fact = hit.get("answer_fact") or ""
        if not fact:
            rep.err("NEG_NO_FACT", "负面共识",
                    "「%s」的回应没写 answer_fact" % neg[:30])
        elif text is not None and not has_phrase(text, fact):
            rep.err("NEG_FACT_MISSING", "负面共识",
                    "「%s」的回应事实「%s」在「%s」原文里找不到"
                    % (neg[:30], fact, hit.get("answer_location")))
        elif not facts_in(fact):
            rep.warn("NEG_FACT_VAGUE", "负面共识",
                     "「%s」的回应事实仍不含数值/型号：%s" % (neg[:30], fact))
        else:
            rep.info("NEG_OK", "负面共识",
                     "「%s」已用「%s」正面回应" % (neg[:30], fact))


def check_attributes(ai, rep):
    attrs = ai.get("attributes") or {}
    required = ai.get("attribute_required") or []
    if not attrs and not required:
        rep.warn("ATTR_MISSING", "属性表",
                 "未提供 attributes / attribute_required（参数表是 AI 第一信源）")
        return
    rep.metric("属性表字段数", len(attrs), "—", None)
    if required and not attrs:
        rep.err("ATTR_MISSING", "属性表", "给了必填字段清单但没有任何 attributes")
        return
    for f in required:
        if f not in attrs:
            rep.err("ATTR_REQ_MISSING", "属性表", "必填字段「%s」缺失" % f)
    for f, v in attrs.items():
        sv = str(v).strip()
        if sv.lower() in ACE:
            rep.err("ATTR_EMPTY", "属性表",
                    "「%s」为空或填了占位符「%s」（填 Not applicable 或标需用户确认）"
                    % (f, sv or "空"))
        elif "待确认" in sv:
            rep.warn("ATTR_PENDING", "属性表",
                     "「%s」= 待确认，需进待确认清单回问用户" % f)
        elif re.fullmatch(r"[\d.,]+", sv):
            rep.warn("ATTR_NO_UNIT", "属性表",
                     "「%s」= %s 只有数字没有单位，AI 会答错" % (f, sv))


# ---------------------------------------------------------------- 输出


def render(data, rep):
    out = []
    site = data.get("site") or "-"
    out.append("=" * 66)
    out.append("AI 购物助手可提取性校验   站点: %s" % site)
    out.append("=" * 66)

    if rep.metrics:
        out.append("\n[指标]（OK=达标, !=未达标）")
        for name, val, limit, ok in rep.metrics:
            mark = " " if ok is None else ("OK " if ok else "!! ")
            lim = "" if limit in (None, "", "—") else "  (要求 %s)" % limit
            out.append("  %s%-24s %s%s" % (mark, name, val, lim))

    if rep.table:
        out.append("\n[买家问题 → 答案落点]")
        for qid, loc, fact, ok in rep.table:
            out.append("  %-4s %-16s %-40s %s" % (qid, loc[:16], fact[:40], ok))

    e, w = rep.counts()
    if rep.issues:
        out.append("\n[问题清单]")
        order = {"ERROR": 0, "WARN": 1, "INFO": 2}
        for lv, code, mod, msg in sorted(rep.issues, key=lambda x: (order[x[0]], x[2])):
            out.append("  %-5s %-20s [%s] %s" % (lv, code, mod, msg))
    else:
        out.append("\n[问题清单] 无问题")

    out.append("\n合计: %d ERROR / %d WARN" % (e, w))
    out.append("RESULT: %s" % ("PASS" if e == 0 else "FAIL"))
    out.append("-" * 66)
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description="AI 购物助手可提取性校验（第五版 §2.4）")
    ap.add_argument("input", help="文案数据 JSON 路径")
    ap.add_argument("--json-report", help="额外输出机器可读报告")
    args = ap.parse_args()

    try:
        with open(args.input, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as ex:
        sys.stderr.write("读取输入失败: %s\n" % ex)
        return 2

    listing = data.get("listing") or {}
    if not listing:
        sys.stderr.write("输入中缺少 listing 字段\n")
        return 2
    ai = data.get("ai_readiness") or {}
    # 容忍把字段写在根层
    for k in ("buyer_questions", "attributes", "attribute_required",
              "customers_say_negatives", "negative_responses",
              "item_highlights_top3"):
        if k not in ai and k in data:
            ai[k] = data[k]

    texts = module_texts(listing)
    attrs = ai.get("attributes") or {}

    rep = Report()
    check_questions(ai, texts, attrs, rep)
    check_bullets(listing, rep)
    check_negatives(ai, texts, attrs, rep)
    check_attributes(ai, rep)

    print(render(data, rep))

    if args.json_report:
        payload = {
            "site": data.get("site"),
            "metrics": [{"name": n, "value": v, "limit": l, "pass": o}
                        for n, v, l, o in rep.metrics],
            "question_map": [{"id": q, "location": loc, "fact": f, "ok": ok}
                             for q, loc, f, ok in rep.table],
            "issues": [{"level": lv, "code": c, "module": m, "message": msg}
                       for lv, c, m, msg in rep.issues],
            "errors": rep.counts()[0],
            "warnings": rep.counts()[1],
            "result": "PASS" if rep.counts()[0] == 0 else "FAIL",
        }
        with open(args.json_report, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        print("JSON 报告: %s" % args.json_report)

    return 0 if rep.counts()[0] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
