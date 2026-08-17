#!/usr/bin/env python3
"""parser_adapter.py — Markdown → document IR（唯一的解析器耦合点）

设计基线：《法律文稿审校 Skill 项目策划书 v0.2.2》§4；M0.6.2 按 Codex 两轮评审修订。

定位合同（fixtures 与运行时不变式强制）：
- line_start/line_end：1-based，指向【原始文件】行号（frontmatter/BOM 偏移回补）
- char_start/char_end：半开区间 [start, end)，域为 LF 归一化文本（meta.char_domain），
  恒满足 0 <= start <= end <= len(normalized_text)
- char_start_original/char_end_original：恒输出，域为解码后的源文本（含 BOM、原换行）。
  由逐字符 normalized→source 边界映射生成（不用行号推算）；不变式：
  normalize(decoded_source[start:end]) == raw_text；单行块为逐字相等
- meta.original_newlines ∈ {LF, CRLF, CR, MIXED}
- protected span 必须对应解析器识别的那一次实际出现；映射失败的块按冻结规则
  进入 unknown（primary_zone=unknown，原 zone 保留在 zone_tags，confidence=low）
- 显式 zone 标记覆写 primary 时，原 AST zone 保留为 zone_tags（多标签合同）
- protected span 冲突：先 code、再 path、后 ui_label；后者不得截断既有保护区
- completed IR 不静默丢失有语义的非空源行；reference definition 以解析器 env 为准
- config 是正式输入面：结构校验失败返回机器可读 error，不进入解析
- inline HTML <code> 在 v1.0 不做 protected span（声明的非目标）
- frontmatter 支持范围（合同）：文首列 0 '---' 开、列 0 '---'/'...' 闭的 YAML
  mapping 形态（key 允许 Unicode 与引号包裹；根级纯 sequence 不识别）。疑似
  frontmatter 但无法确认时不剥离，记 meta.frontmatter_suspect=true

CLI: python3 parser_adapter.py FILE [--json | --coverage] [--config CONFIG.json]
CLI 二进制读源文件：保留 CRLF/BOM，输出 source_sha256（源字节）与
normalized_sha256（LF 文本）。一切输入/配置错误输出 {"coverage": ...} 包络，退出码 2。
"""
import sys, os, json, re, hashlib

_VENDOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_vendor")
if _VENDOR not in sys.path:
    sys.path.insert(0, _VENDOR)

from markdown_it import MarkdownIt  # noqa: E402

PARSER_NAME = "markdown-it-py"
PARSER_VERSION = "4.2.0"
GFM_ENABLED = ["table"]
_PARSER_GFM_RULES = {"table", "strikethrough"}
_ADAPTER_FEATURES = {"tasklist"}
_GFM_ALLOWED = _PARSER_GFM_RULES | _ADAPTER_FEATURES
_TASK_ITEM_RE = re.compile(
    r"^(?:[ \t]*>[ \t]?)*"
    r"[ \t]*(?:[-+*]|\d+[.)])[ \t]+"
    r"\[(?P<state>[ xX])\](?:[ \t]+|$)"
)

VALID_ZONES = {
    "prose", "heading", "list", "list_item", "table", "table_row", "table_cell",
    "blockquote", "source_quote", "prompt", "code", "command", "ui_label",
    "path", "caption", "example_good", "example_bad", "frontmatter",
    "bibliography", "editor_note", "html", "unknown",
}
_EXPLICIT_ZONE_RE = re.compile(r"<!--\s*ldr:zone=([a-z_]+)\s*-->")
_PATH_RE = re.compile(
    r"(?<![\w./~-])(?:~?/[\w.一-鿿-]+(?:/[\w.一-鿿-]+)+/?"
    r"|\.[\w一-鿿-]+(?:/[\w.一-鿿-]+)+/?"
    r"|[\w一-鿿-]+(?:/[\w.一-鿿-]+)+\.[A-Za-z0-9]{1,8})(?![\w/])"
)
# frontmatter：key 允许 Unicode 词字符与引号包裹（\w 在 Python3 为 Unicode 语义）
_YAML_KEY_RE = re.compile(r"""^(?:"[^"]+"|'[^']+'|[^\W\d][\w.\- ]*):(\s|$)""")
_YAMLISH_RE = re.compile(r"""^( +.*|(?:"[^"]+"|'[^']+'|[^\W\d][\w.\- ]*):(\s.*)?$|#.*|- .*)$""")


def _validate_config(config):
    """config 结构校验：返回错误消息列表（空=合法）。CLI 与 API 共用。"""
    errs = []
    if config is None:
        return errs
    if not isinstance(config, dict):
        return ["config must be a JSON object"]
    ui = config.get("ui_labels", [])
    if not isinstance(ui, list):
        errs.append("ui_labels must be an array of non-empty strings")
    else:
        for i, lab in enumerate(ui):
            if not isinstance(lab, str) or not lab.strip():
                errs.append(f"ui_labels[{i}] must be a non-empty, non-blank string")
    gfm = config.get("gfm_extensions", [])
    if not isinstance(gfm, list):
        errs.append("gfm_extensions must be an array")
    else:
        for i, ext in enumerate(gfm):
            if not isinstance(ext, str) or ext not in _GFM_ALLOWED:
                errs.append(f"gfm_extensions[{i}] must be one of {sorted(_GFM_ALLOWED)}")
    unknown = set(config) - {"ui_labels", "gfm_extensions"}
    if unknown:
        errs.append(f"unknown config keys: {sorted(unknown)}")
    return errs


def _make_parser(config=None):
    md = MarkdownIt("commonmark")
    enabled = list(GFM_ENABLED)
    if config:
        for ext in config.get("gfm_extensions", []):
            if ext not in enabled:
                enabled.append(ext)
    for ext in enabled:
        if ext not in _PARSER_GFM_RULES:
            continue
        md.enable(ext)
    implementation = {
        ext: (PARSER_NAME if ext in _PARSER_GFM_RULES else "parser_adapter")
        for ext in enabled
    }
    return md, enabled, implementation


def _normalize_with_map(text):
    """解码后源文本 → (norm, n2s, bom, newline_style)。
    n2s[k] = 归一化文本第 k 个字符边界对应的源文本边界（长度 len(norm)+1）。"""
    bom = text.startswith("\ufeff")
    i = 1 if bom else 0
    n = len(text)
    out, n2s = [], []
    lf = crlf = cr = 0
    while i < n:
        c = text[i]
        if c == "\r":
            if i + 1 < n and text[i + 1] == "\n":
                out.append("\n"); n2s.append(i); i += 2; crlf += 1
            else:
                out.append("\n"); n2s.append(i); i += 1; cr += 1
        else:
            if c == "\n":
                lf += 1
            out.append(c); n2s.append(i); i += 1
    n2s.append(n)
    kinds = [k for k, v in (("LF", lf), ("CRLF", crlf), ("CR", cr)) if v]
    style = "MIXED" if len(kinds) > 1 else (kinds[0] if kinds else "LF")
    return "".join(out), n2s, bom, style


def _strip_frontmatter(lines):
    """(正文起始行索引0based, frontmatter行数, suspect)。合同见模块 docstring。"""
    if len(lines) >= 2 and lines[0].rstrip() == "---" and lines[0].lstrip() == lines[0]:
        for i in range(1, len(lines)):
            if lines[i].rstrip() in ("---", "...") and lines[i].lstrip() == lines[i]:
                inner = [ln for ln in lines[1:i] if ln.strip()]
                yamlish = inner and all(_YAMLISH_RE.match(ln) for ln in inner)
                haskey = any(_YAML_KEY_RE.match(ln) for ln in inner)
                if yamlish and haskey:
                    return i + 1, i + 1, False
                return 0, 0, bool(haskey)   # 有 key 形态但整体不合子集 → 疑似
        # 有开无闭：若内容有 key 形态 → 疑似 frontmatter，未剥离
        inner = [ln for ln in lines[1:] if ln.strip()]
        return 0, 0, any(_YAML_KEY_RE.match(ln) for ln in inner)
    return 0, 0, False


def parse_document(text, *, file_path="<memory>", config=None, source_sha256=None):
    result = {
        "meta": {"file_path": file_path, "parser": PARSER_NAME,
                 "parser_version": PARSER_VERSION,
                 "source_sha256": source_sha256, "char_domain": "normalized_lf"},
        "frontmatter": None, "blocks": [],
        "coverage": {"check_id": "markdown-parse",
                     "execution_status": "completed",
                     "finding_status": "not_applicable", "findings_count": 0,
                     "scope_total": 1, "scope_checked": 1, "scope_skipped": 0,
                     "scope_unit": "leaf-block-v1",
                     "fallback_used": False, "degraded_reason": None,
                     "tool": PARSER_NAME, "version": PARSER_VERSION},
    }
    cfg_errs = _validate_config(config)
    if cfg_errs:
        result["coverage"].update({
            "execution_status": "error", "finding_status": "unknown",
            "degraded_reason": "ConfigError: " + "; ".join(cfg_errs),
            "scope_checked": 0, "scope_skipped": 1})
        return result
    try:
        norm, n2s, bom, style = _normalize_with_map(text)
        result["meta"]["bom"] = bom
        result["meta"]["original_newlines"] = style
        result["meta"]["normalized_sha256"] = hashlib.sha256(norm.encode("utf-8")).hexdigest()
        lines = norm.split("\n")
        offsets, pos = [], 0
        for ln in lines:
            offsets.append(pos)
            pos += len(ln) + 1
        offsets.append(pos)
        text_len = len(norm)

        def span_char_end(le):
            return min(offsets[le] - 1, text_len) if le <= len(lines) else text_len

        body_start, fm_lines, suspect = _strip_frontmatter(lines)
        result["meta"]["frontmatter_suspect"] = suspect
        if fm_lines:
            result["frontmatter"] = {
                "line_start": 1, "line_end": fm_lines,
                "raw_text": "\n".join(lines[:fm_lines]), "zone": "frontmatter"}
        body = "\n".join(lines[body_start:])
        md, enabled, implementation = _make_parser(config)
        result["meta"]["gfm_extensions"] = enabled
        result["meta"]["extension_implementation"] = implementation
        env = {}
        tokens = md.parse(body, env)
        blocks = _tokens_to_blocks(tokens, lines, offsets, body_start, span_char_end)
        _insert_refdefs_from_env(blocks, env, lines, offsets, body_start, span_char_end)
        _capture_uncovered_lines(blocks, lines, offsets, body_start, span_char_end)
        _annotate_task_list_items(blocks, enabled)
        _apply_explicit_zone_markers(blocks)
        _propagate_container_zones(blocks)
        _attach_protected_spans(blocks, config)
        for b in _walk(blocks):
            s = b["source_span"]
            s["char_start_original"] = n2s[s["char_start"]]
            s["char_end_original"] = n2s[s["char_end"]]
        # 运行时不变式
        for b in _walk(blocks):
            s = b["source_span"]
            expect = "\n".join(lines[s["line_start"] - 1:s["line_end"]])
            if b["raw_text"] != expect:
                raise AssertionError(f"quote roundtrip failed at {b['block_id']}")
            if not (0 <= s["char_start"] <= s["char_end"] <= text_len):
                raise AssertionError(f"char span out of bounds at {b['block_id']}")
            osl = text[s["char_start_original"]:s["char_end_original"]]
            if _normalize_with_map(osl)[0] != b["raw_text"]:
                raise AssertionError(f"original span mismatch at {b['block_id']}")
        result["blocks"] = blocks
    except Exception as exc:
        result["coverage"].update({
            "execution_status": "degraded", "finding_status": "unknown",
            "degraded_reason": f"{type(exc).__name__}: {exc}",
            "scope_checked": 0, "scope_skipped": 1})
        result["blocks"] = []
    return result


def _tokens_to_blocks(tokens, lines, offsets, body_start, span_char_end):
    blocks, stack, counter = [], [], [0]

    def new_block(tok_type, tmap, zone):
        counter[0] += 1
        ls = tmap[0] + body_start + 1
        le = tmap[1] + body_start
        return {"block_id": f"b-{counter[0]:04d}", "type": tok_type,
                "source_span": {"line_start": ls, "line_end": le,
                                "char_start": offsets[ls - 1],
                                "char_end": span_char_end(le)},
                "raw_text": "\n".join(lines[ls - 1:le]),
                "zone": {"primary_zone": zone, "zone_tags": [],
                         "zone_source": "ast", "zone_confidence": "high",
                         "protected_spans": []},
                "children": []}

    _OPEN = {"paragraph_open": "prose", "heading_open": "heading",
             "blockquote_open": "blockquote", "list_item_open": "list_item",
             "bullet_list_open": "list", "ordered_list_open": "list",
             "table_open": "table", "thead_open": None, "tbody_open": None,
             "tr_open": "table_row", "th_open": "table_cell", "td_open": "table_cell"}
    _LEAF = {"fence": "code", "code_block": "code", "html_block": "html", "hr": "prose"}

    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t.type in _OPEN:
            zone = _OPEN[t.type]
            tmap = t.map
            if zone == "table_cell" and tmap is None and stack:
                tmap = stack[-1].get("_tmap")
            if zone is None or tmap is None:
                i += 1
                continue
            blk = new_block(t.type.replace("_open", ""), tmap, zone)
            blk["_tmap"] = tmap
            (stack[-1]["children"] if stack else blocks).append(blk)
            stack.append(blk)
        elif t.type.endswith("_close"):
            base = t.type.replace("_close", "")
            if stack and stack[-1]["type"] == base:
                stack.pop()
        elif t.type in _LEAF and t.map is not None:
            blk = new_block(t.type, t.map, _LEAF[t.type])
            blk["_tmap"] = t.map
            if t.type == "fence" and (t.info or "").strip().lower() in ("prompt", "prompt-example"):
                blk["zone"]["primary_zone"] = "prompt"
            (stack[-1]["children"] if stack else blocks).append(blk)
        elif t.type == "inline":
            if stack:
                stack[-1]["_inline"] = t
        i += 1
    return blocks


def _insert_refdefs_from_env(blocks, env, lines, offsets, body_start, span_char_end):
    """以解析器 env['references'] 为准建模 reference definition（含容器内嵌）。
    块作为最深包含块的子块插入，保持父含子不变式。"""
    refs = env.get("references") or {}
    if not refs:
        return
    maxid = max((int(b["block_id"].split("-")[1]) for b in _walk(blocks)), default=0)

    def deepest_container(ls, le):
        best = None
        def visit(seq):
            nonlocal best
            for b in seq:
                s = b["source_span"]
                if s["line_start"] <= ls and le <= s["line_end"]:
                    best = b
                    visit(b["children"])
        visit(blocks)
        return best

    for label, ref in sorted(refs.items(), key=lambda kv: kv[1].get("map") or [0, 0]):
        m = ref.get("map")
        if not m:
            continue
        ls, le = m[0] + body_start + 1, m[1] + body_start
        maxid += 1
        blk = {"block_id": f"b-{maxid:04d}", "type": "reference_definition",
               "source_span": {"line_start": ls, "line_end": le,
                               "char_start": offsets[ls - 1],
                               "char_end": span_char_end(le)},
               "raw_text": "\n".join(lines[ls - 1:le]),
               "attrs": {"label": label, "href": ref.get("href", ""),
                         "title": ref.get("title", "")},
               "zone": {"primary_zone": "bibliography", "zone_tags": [],
                        "zone_source": "ast", "zone_confidence": "high",
                        "protected_spans": []},
               "children": []}
        host = deepest_container(ls, le)
        target = host["children"] if host else blocks
        target.append(blk)
        target.sort(key=lambda b: b["source_span"]["line_start"])


def _capture_uncovered_lines(blocks, lines, offsets, body_start, span_char_end):
    """仍未被任何块（含 env refdef）覆盖的非空行捕获为 unparsed/unknown。"""
    covered = [False] * (len(lines) + 2)
    for b in _walk(blocks):
        s = b["source_span"]
        for i in range(s["line_start"], s["line_end"] + 1):
            covered[i] = True
    extra, i = [], body_start + 1
    while i <= len(lines):
        if not covered[i] and lines[i - 1].strip():
            j = i
            while j + 1 <= len(lines) and not covered[j + 1] and lines[j].strip():
                j += 1
            extra.append({"block_id": None, "type": "unparsed",
                          "source_span": {"line_start": i, "line_end": j,
                                          "char_start": offsets[i - 1],
                                          "char_end": span_char_end(j)},
                          "raw_text": "\n".join(lines[i - 1:j]),
                          "zone": {"primary_zone": "unknown", "zone_tags": [],
                                   "zone_source": "ast", "zone_confidence": "low",
                                   "protected_spans": []},
                          "children": []})
            i = j + 1
        else:
            i += 1
    if extra:
        blocks.extend(extra)
        blocks.sort(key=lambda b: b["source_span"]["line_start"])
        maxid = max((int(b["block_id"].split("-")[1])
                     for b in _walk(blocks) if b["block_id"]), default=0)
        for b in _walk(blocks):
            if b["block_id"] is None:
                maxid += 1
                b["block_id"] = f"b-{maxid:04d}"


def _annotate_task_list_items(blocks, enabled_features):
    """为 config 启用的 tasklist 增加语义 attrs，不改源文本、span、ID 或 zone。"""
    if "tasklist" not in enabled_features:
        return
    for block in _walk(blocks):
        if block["type"] != "list_item":
            continue
        first_line = block["raw_text"].split("\n", 1)[0]
        match = _TASK_ITEM_RE.match(first_line)
        if not match:
            continue
        state = match.group("state")
        attrs = dict(block.get("attrs") or {})
        attrs.update({
            "task_list_item": True,
            "checked": state in ("x", "X"),
            "task_marker": f"[{state}]",
        })
        block["attrs"] = attrs


def _apply_explicit_zone_markers(blocks):
    """显式标记作用于下一兄弟块及其子孙。覆写 primary 时原 AST zone 保留为 tag。"""
    def mark_subtree(b, zone):
        old = b["zone"]["primary_zone"]
        if old != zone and old not in b["zone"]["zone_tags"]:
            b["zone"]["zone_tags"].append(old)
        b["zone"]["primary_zone"] = zone
        b["zone"]["zone_source"] = "explicit"
        for c in b["children"]:
            mark_subtree(c, zone)

    def walk(seq):
        pending = None
        for b in seq:
            if b["type"] == "html_block":
                m = _EXPLICIT_ZONE_RE.search(b["raw_text"])
                if m and m.group(1) in VALID_ZONES:
                    pending = m.group(1)
                    b["zone"]["primary_zone"] = "editor_note"
                    continue
            if pending:
                mark_subtree(b, pending)
                pending = None
            walk(b["children"])
    walk(blocks)


_CONTAINER_ZONES = {"blockquote", "source_quote", "prompt", "example_good",
                    "example_bad", "table", "table_row", "list", "list_item",
                    "editor_note", "bibliography", "ui_label"}


def _propagate_container_zones(blocks):
    def walk(b, inherited):
        for tag in inherited:
            if tag != b["zone"]["primary_zone"] and tag not in b["zone"]["zone_tags"]:
                b["zone"]["zone_tags"].append(tag)
        nxt = inherited
        if b["zone"]["primary_zone"] in _CONTAINER_ZONES:
            nxt = inherited + [b["zone"]["primary_zone"]]
        for c in b["children"]:
            walk(c, nxt)
    for b in blocks:
        walk(b, [])


# ---------- protected spans ----------

def _lex_code_spans(raw):
    """CommonMark code span 词法定位（含 backslash-escape 识别：转义反引号不作
    开定界符；已进入 code span 后内容按字面处理）。"""
    out, i, n = [], 0, len(raw)

    def escaped(pos):
        k, cnt = pos - 1, 0
        while k >= 0 and raw[k] == "\\":
            cnt += 1
            k -= 1
        return cnt % 2 == 1

    while i < n:
        if raw[i] == "`" and not escaped(i):
            j = i
            while j < n and raw[j] == "`":
                j += 1
            run = j - i
            k = j
            while k < n:
                if raw[k] == "`":
                    m = k
                    while m < n and raw[m] == "`":
                        m += 1
                    if m - k == run:
                        inner_s, inner_e = j, k
                        content = raw[inner_s:inner_e].replace("\n", " ")
                        if (len(content) >= 2 and content[0] == " "
                                and content[-1] == " " and content.strip()):
                            content = content[1:-1]
                            inner_s += 1
                            inner_e -= 1
                        out.append((content, inner_s, inner_e))
                        i = m
                        break
                    k = m
                else:
                    k += 1
            else:
                i = j
                continue
            continue
        i += 1
    return out


def _code_tokens(inline_tok):
    return [ch for ch in (inline_tok.children or []) if ch.type == "code_inline"]


def _demote_to_unknown(b):
    """span 映射失败：按冻结规则进入 unknown 保守路径（原 zone 留 tag）。"""
    old = b["zone"]["primary_zone"]
    if old != "unknown" and old not in b["zone"]["zone_tags"]:
        b["zone"]["zone_tags"].append(old)
    b["zone"]["primary_zone"] = "unknown"
    b["zone"]["zone_confidence"] = "low"


def _attach_protected_spans(blocks, config=None):
    ui_labels = sorted({lab for lab in (config or {}).get("ui_labels", [])
                        if isinstance(lab, str) and lab.strip()}, key=len, reverse=True)

    def code_spans_for(b):
        raw = b["raw_text"]
        base = b["source_span"]["char_start"]
        inline = b.get("_inline")
        toks = _code_tokens(inline) if inline is not None else []
        if not toks:
            return [], True
        lexed = _lex_code_spans(raw)
        if len(lexed) != len(toks) or any(lx[0] != tk.content for lx, tk in zip(lexed, toks)):
            return [], False
        return [{"zone": "code", "char_start": base + s, "char_end": base + e}
                for (_, s, e) in lexed], True

    def cell_spans_for_row(row):
        cells = [c for c in row["children"] if c["type"] in ("th", "td")]
        toks_per_cell = [_code_tokens(c["_inline"]) if c.get("_inline") is not None else []
                         for c in cells]
        total = sum(len(ts) for ts in toks_per_cell)
        if total == 0:
            return
        raw, base = row["raw_text"], row["source_span"]["char_start"]
        lexed = _lex_code_spans(raw)
        flat = [t for ts in toks_per_cell for t in ts]
        if len(lexed) != total or any(lx[0] != tk.content for lx, tk in zip(lexed, flat)):
            for c in cells:
                _demote_to_unknown(c)
            return
        idx = 0
        for c, ts in zip(cells, toks_per_cell):
            for _ in ts:
                _, s, e = lexed[idx]
                c["zone"]["protected_spans"].append(
                    {"zone": "code", "char_start": base + s, "char_end": base + e})
                idx += 1

    for b in _walk(blocks):
        if b["type"] == "tr":
            cell_spans_for_row(b)

    for b in _walk(blocks):
        raw = b["raw_text"]
        base = b["source_span"]["char_start"]
        spans = list(b["zone"]["protected_spans"])
        if b["type"] not in ("th", "td", "tr"):
            code_spans, ok = code_spans_for(b)
            spans += code_spans
            if not ok:
                _demote_to_unknown(b)
        if b["zone"]["primary_zone"] == "ui_label" and b["zone"]["zone_source"] == "explicit" \
                and raw.strip():
            spans.append({"zone": "ui_label", "char_start": base,
                          "char_end": base + len(raw)})
        covered = [(s["char_start"] - base, s["char_end"] - base) for s in spans]

        def free(a, bnd):
            return not any(x < bnd and a < y for x, y in covered)

        # 顺序：code（已加）→ path → ui_label；后者不得截断既有保护区
        for m in _PATH_RE.finditer(raw):
            if free(m.start(), m.end()):
                spans.append({"zone": "path", "char_start": base + m.start(),
                              "char_end": base + m.end()})
                covered.append((m.start(), m.end()))
        if ui_labels and b["zone"]["primary_zone"] in (
                "prose", "heading", "list_item", "table_cell"):
            for lab in ui_labels:
                start = 0
                step = max(1, len(lab))
                while True:
                    p = raw.find(lab, start)
                    if p < 0:
                        break
                    if free(p, p + len(lab)):
                        spans.append({"zone": "ui_label", "char_start": base + p,
                                      "char_end": base + p + len(lab)})
                        covered.append((p, p + len(lab)))
                    start = p + step
        b["zone"]["protected_spans"] = sorted(spans, key=lambda s: s["char_start"])

    for b in _walk(blocks):
        b.pop("_tmap", None)
        b.pop("_inline", None)


def _walk(blocks):
    for b in blocks:
        yield b
        yield from _walk(b["children"])


def get_quote(text, line_start, line_end):
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return "\n".join(lines[line_start - 1:line_end])


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="parser_adapter", description="Markdown → document IR")
    ap.add_argument("file")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--json", action="store_true")
    g.add_argument("--coverage", action="store_true")
    ap.add_argument("--config")
    args = ap.parse_args(argv)

    def fail(reason, extra_meta=None):
        cov = {"check_id": "markdown-parse", "execution_status": "error",
               "finding_status": "unknown", "findings_count": 0,
               "scope_total": 1, "scope_checked": 0, "scope_skipped": 1,
               "scope_unit": "leaf-block-v1",
               "fallback_used": False, "degraded_reason": reason,
               "tool": PARSER_NAME, "version": PARSER_VERSION}
        out = {"coverage": cov}
        if extra_meta:
            out["meta"] = extra_meta
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return 2

    config = None
    if args.config:
        try:
            config = json.load(open(args.config, encoding="utf-8"))
        except OSError as exc:
            return fail(f"ConfigIOError: {exc}")
        except json.JSONDecodeError as exc:
            return fail(f"ConfigJSONError: {exc}")
        cfg_errs = _validate_config(config)
        if cfg_errs:
            return fail("ConfigError: " + "; ".join(cfg_errs))
    try:
        data = open(args.file, "rb").read()
    except OSError as exc:
        return fail(f"IOError: {exc}")
    src_sha = hashlib.sha256(data).hexdigest()
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        return fail(f"UnicodeDecodeError: {exc}", {"source_sha256": src_sha})
    doc = parse_document(text, file_path=args.file, config=config, source_sha256=src_sha)
    if args.coverage:
        print(json.dumps({"coverage": doc["coverage"]}, ensure_ascii=False, indent=1))
    elif args.json:
        print(json.dumps(doc, ensure_ascii=False, indent=1))
    else:
        n = sum(1 for _ in _walk(doc["blocks"]))
        m = doc["meta"]
        print(f"{args.file}: {n} blocks, execution={doc['coverage']['execution_status']}, "
              f"newlines={m.get('original_newlines')}, bom={m.get('bom')}, "
              f"frontmatter={'yes' if doc['frontmatter'] else 'no'}, "
              f"source_sha256={(m.get('source_sha256') or '')[:16]}…")
    return 0 if doc["coverage"]["execution_status"] == "completed" else 2


if __name__ == "__main__":
    sys.exit(main())
