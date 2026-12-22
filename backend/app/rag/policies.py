"""Load the fictional policy corpus: front-matter metadata, section headings, text."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from app.errors import ApiError

FRONT = re.compile(r"\A---\n(.*?)\n---\n(.*)\Z", re.S)
FAR_FUTURE = date(9999, 12, 31)


@dataclass
class Section:
    heading: str
    text: str


@dataclass
class Policy:
    policy_id: str
    title: str
    payer_id: str            # "ALL" = applies to every payer
    effective_date: date
    superseded_date: date | None
    version: str
    category: str
    fictional: bool
    adversarial_fixture: bool
    sections: list[Section] = field(default_factory=list)
    preamble: str = ""
    raw: str = ""

    @property
    def content_hash(self) -> str:
        return hashlib.sha256(self.raw.encode("utf-8")).hexdigest()

    def applies_on(self, d: date) -> bool:
        return self.effective_date <= d < (self.superseded_date or FAR_FUTURE)

    def meta(self) -> dict:
        return {"policy_id": self.policy_id, "title": self.title, "payer_id": self.payer_id, "category": self.category,
                "version": self.version, "effective_date": self.effective_date.isoformat(),
                "superseded_date": self.superseded_date.isoformat() if self.superseded_date else None,
                "sections": [s.heading for s in self.sections], "fictional": self.fictional,
                "adversarial_fixture": self.adversarial_fixture}


def parse_policy(path: Path) -> Policy:
    raw = path.read_text(encoding="utf-8")
    m = FRONT.match(raw.replace("\r\n", "\n"))
    if not m:
        raise ValueError(f"{path.name}: missing front matter")
    meta = dict(line.split(": ", 1) for line in m.group(1).splitlines() if ": " in line)
    body = m.group(2)
    parts = re.split(r"^## +(.+)$", body, flags=re.M)
    sections = [Section(parts[i].strip(), parts[i + 1].strip()) for i in range(1, len(parts) - 1, 2)]
    return Policy(
        policy_id=meta["policy_id"], title=meta["title"], payer_id=meta["payer_id"],
        effective_date=date.fromisoformat(meta["effective_date"]),
        superseded_date=date.fromisoformat(meta["superseded_date"]) if meta.get("superseded_date") else None,
        version=meta["version"], category=meta["category"], fictional=meta.get("fictional") == "true",
        adversarial_fixture=meta.get("adversarial_fixture") == "true", sections=sections, preamble=parts[0].strip(), raw=raw)


def load_policies(directory: str | Path) -> list[Policy]:
    files = sorted(Path(directory).glob("*.md"))
    if not files:
        raise ApiError(503, "knowledge_base_missing", f"No policy documents found in {directory}. Run: python -m scripts.generate_policies")
    policies = [parse_policy(f) for f in files]
    ids = [p.policy_id for p in policies]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate policy_id in corpus")
    if not all(p.fictional for p in policies):
        raise ValueError("every policy must be labelled fictional")
    return policies
