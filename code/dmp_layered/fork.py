"""All-or-nothing snapshot forks for branching an E0 / E0Claims state into N isolated proposer branches.

Adapted from gke-labs/env-rl's ForkEnvironment pattern (proto/ateenv/v1alpha/env.proto):
  * Suspend / freeze the source E0 state into a hash-pinned SnapshotTag.
  * Spin up N isolated ProposerBranch copies from that tag.
  * All-or-nothing rollback: if creating any branch fails (name collision, validation error, or
    backend hook failure), delete every branch created by this fork call and delete the snapshot
    tag, leaving any pre-existing branches (including a pre-existing holder of a colliding ID)
    untouched.
  * Recovery invariant (matching env-rl TestForkEnvironmentKeepsTagOfUndeletedCopy): if deleting
    one of the newly created branches fails during rollback, keep the snapshot tag so that the
    undeleted copy never becomes orphaned/unrecoverable.
"""
from __future__ import annotations

import copy
import re
import secrets
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from .vetm import E0Claims

MAX_FORK_COUNT = 64
_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")


class ForkError(RuntimeError):
    """Raised when a fork request is rejected or rolls back on partial failure."""


def _valid_label(name: str) -> bool:
    return isinstance(name, str) and bool(_LABEL_RE.fullmatch(name))


@dataclass(frozen=True)
class SnapshotTag:
    """Immutable, hash-pinned snapshot of an E0Claims state."""
    tag: str
    source_id: str
    e0_sha256: str
    n_docs: int
    n_attrs: int
    doc: np.ndarray
    attr: np.ndarray
    start: np.ndarray
    end: np.ndarray

    def materialize(self) -> E0Claims:
        """Create an independent E0Claims copy from this frozen snapshot."""
        return E0Claims(
            self.n_docs,
            self.n_attrs,
            self.doc.copy(),
            self.attr.copy(),
            self.start.copy(),
            self.end.copy(),
        )


@dataclass
class ProposerBranch:
    """An isolated working branch forked from a SnapshotTag."""
    branch_id: str
    source_tag: str
    e0: E0Claims
    metadata: Dict[str, str] = field(default_factory=dict)
    pending_units: List[Tuple[int, int, int, int]] = field(default_factory=list)

    def add_unit(self, doc: int, attr: int, start: int, end: int) -> None:
        """Stage a verified unit on this branch and rebuild its local E0Claims view."""
        self.pending_units.append((doc, attr, start, end))
        doc_arr = np.concatenate([self.e0.doc, np.array([doc], dtype=np.int64)])
        attr_arr = np.concatenate([self.e0.attr, np.array([attr], dtype=np.int64)])
        start_arr = np.concatenate([self.e0.start, np.array([start], dtype=np.int64)])
        end_arr = np.concatenate([self.e0.end, np.array([end], dtype=np.int64)])
        self.e0 = E0Claims(self.e0.n_docs, self.e0.n_attrs, doc_arr, attr_arr, start_arr, end_arr)


@dataclass(frozen=True)
class ForkRequest:
    """Parameters for an all-or-nothing snapshot fork (mirrors env-rl ForkEnvironmentRequest)."""
    source_id: str
    count: int = 0
    ids: Tuple[str, ...] = ()
    id_prefix: str = ""
    metadata: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ForkResult:
    """Result of a successful ForkEnvironment-style snapshot fork."""
    branches: Tuple[ProposerBranch, ...]
    source_tag: str
    e0_sha256: str


class BranchStore:
    """In-memory store of E0 sources, frozen SnapshotTags, and forked ProposerBranches."""

    def __init__(
        self,
        *,
        on_create: Optional[Callable[[ProposerBranch], None]] = None,
        on_delete: Optional[Callable[[str], None]] = None,
    ):
        self._sources: Dict[str, E0Claims] = {}
        self._tags: Dict[str, SnapshotTag] = {}
        self._branches: Dict[str, ProposerBranch] = {}
        self._on_create = on_create
        self._on_delete = on_delete

    def register_source(self, source_id: str, e0: E0Claims) -> None:
        if not _valid_label(source_id):
            raise ForkError(f"invalid source_id {source_id!r}: must be a DNS-1123 label")
        self._sources[source_id] = e0

    def has_source(self, source_id: str) -> bool:
        return source_id in self._sources

    def get_branch(self, branch_id: str) -> Optional[ProposerBranch]:
        return self._branches.get(branch_id)

    def get_tag(self, tag: str) -> Optional[SnapshotTag]:
        return self._tags.get(tag)

    @property
    def branch_ids(self) -> Tuple[str, ...]:
        return tuple(self._branches.keys())

    @property
    def tag_names(self) -> Tuple[str, ...]:
        return tuple(self._tags.keys())

    def _resolve_target_ids(self, req: ForkRequest) -> List[str]:
        if not req.source_id or req.source_id not in self._sources:
            raise ForkError(f"source {req.source_id!r} not found")
        if req.ids and req.id_prefix:
            raise ForkError("ids and id_prefix are mutually exclusive")

        if req.ids:
            count = len(req.ids) if req.count == 0 else req.count
            if count != len(req.ids):
                raise ForkError(f"count ({req.count}) must be 0 or equal len(ids) ({len(req.ids)})")
            if not (1 <= count <= MAX_FORK_COUNT):
                raise ForkError(f"count ({count}) must be in 1..{MAX_FORK_COUNT}")
            if len(set(req.ids)) != len(req.ids):
                raise ForkError("ids must be distinct")
            for bid in req.ids:
                if not _valid_label(bid):
                    raise ForkError(f"invalid branch id {bid!r}: must be a DNS-1123 label")
            return list(req.ids)

        if not (1 <= req.count <= MAX_FORK_COUNT):
            raise ForkError(f"count ({req.count}) must be in 1..{MAX_FORK_COUNT}")

        if req.id_prefix:
            prefix = req.id_prefix
        else:
            base = req.source_id[:50].rstrip("-")
            prefix = f"{base}-{secrets.token_hex(3)}"

        target_ids = [f"{prefix}-{i}" for i in range(req.count)]
        for bid in target_ids:
            if not _valid_label(bid):
                raise ForkError(f"generated branch id {bid!r} is not a valid DNS-1123 label")
        return target_ids

    def _create_tag(self, source_id: str) -> SnapshotTag:
        src = self._sources[source_id]
        tag_name = f"snap-{source_id[:40].rstrip('-')}-{secrets.token_hex(4)}"
        doc = src.doc.copy()
        attr = src.attr.copy()
        start = src.start.copy()
        end = src.end.copy()
        for arr in (doc, attr, start, end):
            arr.setflags(write=False)
        snap = SnapshotTag(
            tag=tag_name,
            source_id=source_id,
            e0_sha256=src.sha256(),
            n_docs=src.n_docs,
            n_attrs=src.n_attrs,
            doc=doc,
            attr=attr,
            start=start,
            end=end,
        )
        self._tags[tag_name] = snap
        return snap

    def delete_branch(self, branch_id: str) -> None:
        if branch_id not in self._branches:
            return
        if self._on_delete is not None:
            self._on_delete(branch_id)
        del self._branches[branch_id]

    def delete_tag(self, tag: str) -> None:
        self._tags.pop(tag, None)

    def fork(self, req: ForkRequest) -> ForkResult:
        """Freeze source E0 into a SnapshotTag and spin up N isolated branches all-or-nothing."""
        target_ids = self._resolve_target_ids(req)
        snap = self._create_tag(req.source_id)
        created: List[str] = []
        branches: List[ProposerBranch] = []
        meta_template = dict(req.metadata)

        try:
            for bid in target_ids:
                if bid in self._branches:
                    raise ForkError(f"branch id {bid!r} already exists")
                branch = ProposerBranch(
                    branch_id=bid,
                    source_tag=snap.tag,
                    e0=snap.materialize(),
                    metadata=copy.deepcopy(meta_template),
                )
                # Register before invoking hook so hook failures clean up accurately
                self._branches[bid] = branch
                created.append(bid)
                if self._on_create is not None:
                    self._on_create(branch)
                branches.append(branch)
        except Exception as exc:
            # Roll back ONLY branches created by this fork call; never touch pre-existing holders.
            all_deleted = True
            rollback_errors: List[str] = []
            for bid in reversed(created):
                try:
                    self.delete_branch(bid)
                except Exception as del_exc:
                    all_deleted = False
                    rollback_errors.append(f"{bid}: {del_exc}")
            # Keep the snapshot tag if any newly created copy failed to delete so it remains recoverable.
            if all_deleted:
                self.delete_tag(snap.tag)
            msg = f"fork of {req.source_id!r} failed and rolled back: {exc}"
            if rollback_errors:
                msg += f" (kept tag {snap.tag!r}; rollback errors: {'; '.join(rollback_errors)})"
            raise ForkError(msg) from exc

        return ForkResult(
            branches=tuple(branches),
            source_tag=snap.tag,
            e0_sha256=snap.e0_sha256,
        )
