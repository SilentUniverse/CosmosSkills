#!/usr/bin/env python3
"""Parse and validate `.scratch/<feat>/FEATURE.md` contracts for spec-review."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

FILE = "FEATURE.md"
REVIEWS = "reviews"
ENGINEERING_SECTIONS = ("共享验证", "任务", "变更记录")
KNOWN_SECTIONS = ("目标与边界", "需求", "决策", "不变量", "状态图", "端到端验证", "尚未明确") + ENGINEERING_SECTIONS
FENCE = re.compile(r"^\s*(```|~~~)")
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
FM_KEY = re.compile(r"^([A-Za-z][A-Za-z0-9_-]*):\s*(.*)$")
R_BULLET = re.compile(r"^\s*[-*]\s+(R\d+)\s*[—\-–]\s*(.+)$")
SUB_LINE = re.compile(r"^\s+(Before|验收)\s*[:：]\s*(.+)$", re.IGNORECASE)
D_HEAD = re.compile(r"^###\s+(D\d+)\s*[—\-–:>]?\s*(.*)$")
META_LINE = re.compile(r"^\s*(?:[-*]\s+)?(Refs|Door|Blast\s+radius|Review|Confirmed)\s*[:：]", re.IGNORECASE)
REFS_LINE = re.compile(r"^\s*(?:[-*]\s+)?Refs\s*[:：]\s*(.*)$", re.IGNORECASE)
META_DOOR = re.compile(r"Door\s*[:：]\s*(one-way|two-way)", re.IGNORECASE)
META_BLAST = re.compile(r"Blast\s+radius\s*[:：]\s*([^\s;；]+)", re.IGNORECASE)
META_HUMAN = re.compile(r"Review\s*[:：]\s*human\b", re.IGNORECASE)
META_CONFIRMED = re.compile(r"Confirmed\s*[:：]\s*(\S+)", re.IGNORECASE)
C_BULLET = re.compile(r"^\s*[-*]\s+(C\d+)\s*[—\-–]\s*(.+)$")
Q_BULLET = re.compile(r"^\s*[-*]\s+(Q\d+)\s*(?:\[(blocking)\]|（(阻断)）)?\s*[—\-–]\s*(.+)$", re.IGNORECASE)
Q_BLOCKING = re.compile(r"^(?:\[blocking\]\s*|（阻断）\s*|阻断\s*[:：]\s*)", re.IGNORECASE)
GOAL_LINE = re.compile(r"^\s*[-*]\s+(问题|结果|IN|OUT)\s*[:：]\s*(.+)$", re.IGNORECASE)
ID_TOKEN = re.compile(r"^(R|D)\d+$")
NON_GLOBAL_TOKEN = re.compile(r"^(R|D|Q)\d+$")
SECTION_LABELS = {"section:goal": "目标与边界", "section:acceptance": "端到端验证",
                  "section:context": "补充约束与正文", "section:layout": "标题与版式"}


def normalize(text):
    return text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def encoded(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


@contextlib.contextmanager
def file_lock(path):
    """Short-lived exclusion for one engineering file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise ValueError("lock cannot be a symlink")
    with path.open("a+b") as stream:
        if os.name == "nt":
            import msvcrt
            stream.seek(0)
            if not stream.read(1):
                stream.write(b"\0")
                stream.flush()
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == "nt":
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


def atomic_write(path, content):
    path = Path(path)
    if path.is_symlink():
        raise ValueError("engineering record cannot be a symlink")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix="." + path.name + ".", dir=path.parent)
    try:
        if path.exists():
            os.chmod(temporary, path.stat().st_mode & 0o7777)
        with os.fdopen(fd, "wb") as stream:
            stream.write(content.encode("utf-8") if isinstance(content, str) else content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def write_record(path, value):
    value = dict(value)
    value.pop("digest", None)
    value["digest"] = digest(value)
    content = encoded(value) + b"\n"
    path = Path(path)
    with file_lock(path.with_name(path.name + ".lock")):
        if path.exists():
            if path.read_bytes() != content:
                raise ValueError("immutable record already exists with different content: " + str(path))
        else:
            atomic_write(path, content)
    return value


def read_record(path, kind=None):
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict) or value.get("digest") != digest({k: v for k, v in value.items() if k != "digest"}):
        raise ValueError("record digest mismatch: " + str(path))
    if kind and value.get("kind") != kind:
        raise ValueError("unexpected evidence kind")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise ValueError("unsupported evidence schema")
    return value


def tokens(value):
    return [token for token in re.split(r"[\s,，、;；/]+", (value or "").strip().strip("`")) if token]


def frontmatter(text):
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        raise ValueError("FEATURE.md needs YAML frontmatter")
    data = {}
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            return data, index + 1
        match = FM_KEY.match(line)
        if match:
            data[match.group(1)] = match.group(2).strip().strip("\"'")
    raise ValueError("FEATURE.md frontmatter is not closed")


def fenced_flags(lines):
    """Per line: True inside (or on) a fenced code block, where headings and anchors do not count."""
    flags, fence = [], None
    for line in lines:
        match = FENCE.match(line)
        if fence is None and match:
            fence = match.group(1)
            flags.append(True)
        elif fence is not None:
            flags.append(True)
            if match and match.group(1) == fence:
                fence = None
        else:
            flags.append(False)
    return flags


def section_kind(heading):
    """A heading names a known section only by its leading word: `## 不变量（硬）` is 不变量."""
    return re.split(r"[\s（(:：]", heading.strip(), 1)[0]


def h2_sections(lines):
    """[(heading, [lines])] in document order; deeper and fenced headings stay in the body."""
    sections = []
    for line, fenced in zip(lines, fenced_flags(lines)):
        if line.startswith("## ") and not fenced:
            sections.append((line[3:].strip(), []))
        elif sections:
            sections[-1][1].append(line)
    return sections


def section(sections, kind):
    for heading, lines in sections:
        if section_kind(heading) == kind:
            return lines
    return None


def anchor_lines(lines):
    """Lines that may carry anchors: everything outside fenced code blocks."""
    return [line for line, fenced in zip(lines, fenced_flags(lines)) if not fenced]


def contract_text(text):
    """Canonical human-reviewed contract: every non-engineering H2 section, blank lines dropped,
    so every byte of the digest is attributable to a reviewed item."""
    _, body = frontmatter(normalize(text))
    lines = normalize(text).split("\n")[body:]
    kept = []
    for heading, rows in h2_sections(lines):
        if section_kind(heading) in ENGINEERING_SECTIONS:
            continue
        kept.append("## " + heading)
        kept.extend(row.rstrip() for row in rows if row.strip())
    return "\n".join(kept).strip() + "\n"


def statechart_digest(text):
    """Digest of Mermaid text ignoring blank lines and trailing spaces."""
    lines = [line.rstrip() for line in normalize(text).split("\n") if line.strip()]
    return sha256_text("\n".join(lines))


def item_hash(item_id, canonical):
    return sha256_text("%s\n%s" % (item_id, canonical))


class Model(object):
    """Anchored, human-reviewable items of a feature contract."""

    def __init__(self):
        self.problem, self.outcome, self.scope_in, self.scope_out = [], [], [], []
        self.requirements, self.decisions, self.contracts, self.questions = [], [], [], []
        self.controls = {key: "" for key in SECTION_LABELS}
        self.acceptance = []
        self.statechart = None
        self.context_lines = []
        self.problems = []

    def item_texts(self):
        table = dict(self.controls)
        for item in self.requirements:
            table[item["id"]] = "\n".join((item["text"], item["before"], item["check"]))
        for item in self.decisions:
            table[item["id"]] = "\n".join(line.rstrip() for line in item["lines"]).strip()
        table.update({item["id"]: item["text"] for item in self.contracts})
        table.update({item["id"]: ("[blocking] " if item["blocking"] else "") + item["text"]
                      for item in self.questions})
        return table

    def hashes(self):
        return {key: item_hash(key, value) for key, value in self.item_texts().items()}

    def refs_of(self, item_id):
        for item in self.decisions:
            if item["id"] == item_id:
                return set(item["refs"])
        return set()

    def review_required_items(self):
        """Decisions needing human decision on the review surface: unconfirmed direction decisions and one-way doors."""
        return [item for item in self.decisions if (item["human"] and not item["confirmed"]) or item["door"] == "one-way"]

    def confirmed_human_items(self):
        """Direction decisions already confirmed in conversation (shown read-only unless changed in delta)."""
        return [item for item in self.decisions if item["human"] and item["confirmed"] and item["door"] != "one-way"]

    def blocking_questions(self):
        """Open questions marked blocking that must be answered before approving the contract."""
        return [item for item in self.questions if item["blocking"]]

    def gate_items(self):
        """Decisions whose acceptance must be recorded before execution: one-way doors only."""
        return [item for item in self.decisions if item["door"] == "one-way"]


def parse_model(text):
    """Parse the contract text (FEATURE.md or its canonical contract_text)."""
    text = normalize(text)
    if text.startswith("---\n"):
        text = contract_text(text)
    sections = h2_sections(text.split("\n"))
    model = Model()
    goal = section(sections, "目标与边界")
    for line in anchor_lines(goal or []):
        match = GOAL_LINE.match(line)
        if match:
            key, value = match.group(1).upper(), match.group(2).strip()
            {"问题": model.problem, "结果": model.outcome, "IN": model.scope_in,
             "OUT": model.scope_out}[key].append(value)
    requirements = section(sections, "需求")
    for line in anchor_lines(requirements or []):
        match = R_BULLET.match(line)
        if match:
            model.requirements.append({"id": match.group(1), "text": match.group(2).strip(),
                                       "before": "", "check": ""})
            continue
        sub = SUB_LINE.match(line)
        if sub:
            key = "before" if sub.group(1).lower() == "before" else "check"
            if not model.requirements or model.requirements[-1][key]:
                model.problems.append("%s line must follow its R# once" % sub.group(1))
            else:
                model.requirements[-1][key] = sub.group(2).strip()
    decisions = section(sections, "决策")
    current = None
    for line, fenced in zip(decisions or [], fenced_flags(decisions or [])):
        head = None if fenced else D_HEAD.match(line)
        if head:
            current = {"id": head.group(1), "title": head.group(2).strip(), "lines": [line.rstrip()],
                       "refs": [], "door": "", "blast": "", "human": False, "confirmed": ""}
            model.decisions.append(current)
            continue
        if current is None:
            continue
        current["lines"].append(line.rstrip())
        if fenced or not META_LINE.match(line):
            continue
        refs = REFS_LINE.match(line)
        if refs:
            if current["refs"]:
                model.problems.append("%s repeats Refs; use one declaration" % current["id"])
            current["refs"] = tokens(refs.group(1))
        door, blast = META_DOOR.search(line), META_BLAST.search(line)
        if door and not current["door"]:
            current["door"] = door.group(1).lower()
        if blast and not current["blast"]:
            current["blast"] = blast.group(1)
        if META_HUMAN.search(line):
            current["human"] = True
        confirmed = META_CONFIRMED.search(line)
        if confirmed:
            if current["confirmed"]:
                model.problems.append("%s repeats Confirmed; use one declaration" % current["id"])
            elif not ISO_DATE.match(confirmed.group(1)):
                model.problems.append("%s Confirmed must be ISO YYYY-MM-DD" % current["id"])
            else:
                current["confirmed"] = confirmed.group(1)
    for line in anchor_lines(section(sections, "不变量") or []):
        match = C_BULLET.match(line)
        if match:
            model.contracts.append({"id": match.group(1), "text": match.group(2).strip()})
    raw_questions = [line for line in anchor_lines(section(sections, "尚未明确") or []) if line.strip()]
    used_q = {m.group(1) for line in raw_questions for m in [Q_BULLET.match(line)] if m}
    next_q = 1
    for line in raw_questions:
        match = Q_BULLET.match(line)
        if match:
            body = match.group(4).strip()
            blocking = bool(match.group(2) or match.group(3) or Q_BLOCKING.match(body))
            if Q_BLOCKING.match(body):
                body = Q_BLOCKING.sub("", body).strip()
            model.questions.append({"id": match.group(1), "text": body, "blocking": blocking})
            continue
        stripped = re.sub(r"^[-*]\s+", "", line.strip())
        if not stripped:
            continue
        while ("Q%d" % next_q) in used_q:
            next_q += 1
        qid = "Q%d" % next_q
        used_q.add(qid)
        next_q += 1
        blocking = bool(Q_BLOCKING.match(stripped))
        body = Q_BLOCKING.sub("", stripped).strip() if blocking else stripped
        model.questions.append({"id": qid, "text": body, "blocking": blocking})
    model.acceptance = [line for line in section(sections, "端到端验证") or [] if line.strip()]
    chart = section(sections, "状态图")
    if chart is not None:
        flags = fenced_flags(chart)
        opens = [n for n, line in enumerate(chart) if flags[n] and line.strip().startswith(("```mermaid", "~~~mermaid"))]
        mermaid = []
        if opens:
            for line, fenced in zip(chart[opens[0] + 1:], flags[opens[0] + 1:]):
                if not fenced or FENCE.match(line):
                    break
                mermaid.append(line.rstrip())
        else:
            model.problems.append("状态图 needs one ```mermaid block")
        inside = set(range(opens[0], opens[0] + len(mermaid) + 2)) if opens else set()
        model.statechart = {"mermaid": "\n".join(line for line in mermaid if line.strip()),
                            "notes": [line.rstrip() for n, line in enumerate(chart)
                                      if n not in inside and line.strip()]}
    residual = []
    for heading, lines in sections:
        if lines is goal:
            model.controls["section:goal"] = "\n".join(line.rstrip() for line in lines).strip()
            lines = [line for line in lines if line.strip() and not GOAL_LINE.match(line)]
        elif lines is requirements:
            anchored = set(id(line) for line in anchor_lines(lines) if R_BULLET.match(line) or SUB_LINE.match(line))
            lines = [line for line in lines if id(line) not in anchored]
        elif lines is decisions:
            lines = lines[:next((n for n, (line, fenced) in enumerate(zip(lines, fenced_flags(lines)))
                                 if not fenced and D_HEAD.match(line)), len(lines))]
        elif section_kind(heading) == "不变量":
            lines = [line for line in lines if not C_BULLET.match(line)]
        elif section_kind(heading) == "尚未明确":
            continue
        elif section_kind(heading) == "端到端验证":
            model.controls["section:acceptance"] = "\n".join(model.acceptance)
            continue
        lines = [line.rstrip() for line in lines if line.strip()]
        if lines:
            residual.extend([heading] + lines)
            if section_kind(heading) != "状态图":
                model.context_lines.extend([heading] + lines)
    model.controls["section:context"] = "\n".join(residual)
    # Section headings are reviewed text that no other item carries.
    model.controls["section:layout"] = "\n".join(heading for heading, _ in sections)
    return model


def validate_model(model):
    problems = list(model.problems)
    for family in (model.requirements, model.decisions, model.contracts, model.questions):
        seen = set()
        for item in family:
            if item["id"] in seen:
                problems.append("duplicate id %s" % item["id"])
            seen.add(item["id"])
    requirement_ids = {item["id"] for item in model.requirements}
    for item in model.decisions:
        for token in item["refs"]:
            if not re.fullmatch(r"R\d+", token):
                problems.append("%s refs %r must reference R#" % (item["id"], token))
            elif token not in requirement_ids:
                problems.append("%s references undeclared %s" % (item["id"], token))
    return problems


def design_matches(current, accepted, needed):
    """Covered R/D anchors (with their refs) and every global item equal the accepted contract."""
    expanded = set(needed)
    while True:
        more = expanded | set().union(*(current.refs_of(key) for key in expanded), set())
        if more == expanded:
            break
        expanded = more
    left, right = current.hashes(), accepted.hashes()
    globals_ = {key for key in set(left) | set(right) if not NON_GLOBAL_TOKEN.fullmatch(key)}
    return all(left.get(key) == right.get(key) for key in expanded | globals_)


class Feature(object):
    def __init__(self, root, name, path, text):
        self.root, self.name, self.path, self.text = Path(root), name, Path(path), normalize(text)
        self.problems = []
        try:
            self.meta, body = frontmatter(self.text)
        except ValueError as exc:
            self.meta, body = None, 0
            self.problems.append(str(exc))
        self.lines = self.text.split("\n")
        self.sections = h2_sections(self.lines[body:])
        kinds = [section_kind(heading) for heading, _ in self.sections]
        for kind in sorted({kind for kind in kinds if kind in KNOWN_SECTIONS and kinds.count(kind) > 1}):
            self.problems.append("section %s appears more than once" % kind)
        self.model = parse_model(contract_text(self.text) if self.meta is not None else "")

    @property
    def directory(self):
        return self.path.parent


def load(root, name):
    if not name or name in (".", "..") or "/" in name or "\\" in name:
        raise ValueError("feature must be one directory name")
    root = Path(root).resolve()
    path = root / ".scratch" / name / FILE
    if not path.is_file():
        raise ValueError("feature '%s' has no %s" % (name, FILE))
    return Feature(root, name, path, path.read_bytes().decode("utf-8-sig"))


def feature_names(root):
    scratch = Path(root) / ".scratch"
    if not scratch.is_dir():
        return []
    return sorted(p.name for p in scratch.iterdir() if (p / FILE).is_file())


def review_records(feature):
    """Digest-checked review decisions; malformed records are problems, never ignored."""
    directory = feature.directory / REVIEWS
    records, problems = [], []
    if not directory.is_dir():
        return records, problems
    for path in sorted(directory.glob("*.json")):
        try:
            record = read_record(path, "spec_decision")
            if record.get("accepted") is True and (not isinstance(record.get("text"), str)
                                                   or sha256_text(record["text"]) != record.get("spec_digest")):
                raise ValueError("accepted text does not match its digest")
            records.append(record)
        except (OSError, ValueError, KeyError) as exc:
            problems.append("%s: %s" % (path.name, exc))
    return records, problems


def accepted_record(feature):
    records, problems = review_records(feature)
    if problems:
        raise ValueError("review record is invalid: " + "; ".join(problems))
    accepted = [record for record in records if record.get("accepted") is True]
    return max(accepted, key=lambda record: record.get("decided_at", 0)) if accepted else None
