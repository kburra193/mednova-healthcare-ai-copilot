"""Split a policy into section-aware chunks with configurable size/overlap (characters)."""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.rag.policies import Policy

SENT = re.compile(r"(?<=[.;])\s+")


@dataclass
class Chunk:
    chunk_id: str
    policy_id: str
    section: str
    index: int
    text: str


def split_text(text: str, size: int, overlap: int) -> list[str]:
    if size <= overlap:
        raise ValueError("chunk_size must exceed chunk_overlap")
    pieces: list[str] = []
    for sent in SENT.split(" ".join(text.split())):          # sentence-ish units; also splits on ';'
        while len(sent) > size:                                # a single very long unit: hard split on a space
            cut = sent.rfind(" ", 0, size)
            cut = cut if cut > 0 else size
            pieces.append(sent[:cut]); sent = sent[cut:].strip()
        if sent:
            pieces.append(sent)
    chunks: list[str] = []
    cur: list[str] = []
    for p in pieces:
        if cur and len(" ".join(cur + [p])) > size:
            chunks.append(" ".join(cur))
            tail: list[str] = []
            for q in reversed(cur):                           # carry trailing sentences up to `overlap` chars
                if len(" ".join([q] + tail)) > overlap:
                    break
                tail.insert(0, q)
            cur = tail
        cur.append(p)
    if cur:
        chunks.append(" ".join(cur))
    return chunks


def chunk_policy(policy: Policy, size: int, overlap: int) -> list[Chunk]:
    out: list[Chunk] = []
    for s in policy.sections:
        for i, t in enumerate(split_text(s.text, size, overlap)):
            slug = re.sub(r"[^a-z0-9]+", "-", s.heading.lower()).strip("-")
            out.append(Chunk(f"{policy.policy_id}::v{policy.version}::{slug}::{i}", policy.policy_id, s.heading, i, t))
    return out
