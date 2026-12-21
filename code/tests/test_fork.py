"""Unit tests for all-or-nothing snapshot forks (code/dmp_layered/fork.py)."""
import numpy as np
import pytest

from dmp_layered.fork import BranchStore, ForkError, ForkRequest, MAX_FORK_COUNT
from dmp_layered.vetm import E0Claims


def _sample_e0() -> E0Claims:
    return E0Claims(
        n_docs=5,
        n_attrs=4,
        doc=[1, 2, 3],
        attr=[1, 2, 3],
        start=[10, 12, 14],
        end=[16, 18, 20],
    )


def test_fork_isolated_branches_and_pinned_tag():
    src = _sample_e0()
    src_hash = src.sha256()
    store = BranchStore()
    store.register_source("e0-root", src)

    res = store.fork(ForkRequest(source_id="e0-root", ids=("prop-a", "prop-b", "prop-c")))
    assert len(res.branches) == 3
    assert [b.branch_id for b in res.branches] == ["prop-a", "prop-b", "prop-c"]
    assert res.e0_sha256 == src_hash
    assert store.get_tag(res.source_tag) is not None
    assert store.get_tag(res.source_tag).e0_sha256 == src_hash

    # Mutating one branch must not affect source or sibling branches
    res.branches[0].add_unit(4, 4, 20, 25)
    assert len(res.branches[0].e0) == 4
    assert len(res.branches[1].e0) == 3
    assert len(res.branches[2].e0) == 3
    assert len(src) == 3
    assert src.sha256() == src_hash
    assert res.branches[1].e0.sha256() == src_hash
    assert res.branches[0].e0.sha256() != src_hash


def test_fork_with_prefix_and_default_ids():
    store = BranchStore()
    store.register_source("e0-root", _sample_e0())

    res_pref = store.fork(ForkRequest(source_id="e0-root", count=2, id_prefix="run"))
    assert [b.branch_id for b in res_pref.branches] == ["run-0", "run-1"]

    res_auto = store.fork(ForkRequest(source_id="e0-root", count=2))
    assert len(res_auto.branches) == 2
    assert res_auto.branches[0].branch_id.startswith("e0-root-")
    assert res_auto.branches[0].branch_id.endswith("-0")
    assert res_auto.branches[1].branch_id.endswith("-1")


def test_fork_partial_failure_rolls_back_all_and_deletes_tag():
    seen = []

    def fail_on_third(branch):
        seen.append(branch.branch_id)
        if branch.branch_id == "p-2":
            raise RuntimeError("simulated proposer init failure")

    store = BranchStore(on_create=fail_on_third)
    store.register_source("e0-root", _sample_e0())

    with pytest.raises(ForkError, match="rolled back"):
        store.fork(ForkRequest(source_id="e0-root", ids=("p-0", "p-1", "p-2")))

    assert seen == ["p-0", "p-1", "p-2"]
    assert store.branch_ids == ()
    assert store.tag_names == ()


def test_fork_collision_keeps_preexisting_holder_and_rolls_back_new():
    store = BranchStore()
    store.register_source("e0-root", _sample_e0())

    first = store.fork(ForkRequest(source_id="e0-root", ids=("existing",)))
    first.branches[0].add_unit(5, 1, 0, 5)
    existing_hash = first.branches[0].e0.sha256()

    with pytest.raises(ForkError, match="already exists"):
        store.fork(ForkRequest(source_id="e0-root", ids=("new-0", "existing", "new-1")))

    # Pre-existing branch and its tag are untouched; new-0 and the failed fork's tag are gone.
    assert store.branch_ids == ("existing",)
    assert store.get_branch("existing").e0.sha256() == existing_hash
    assert store.tag_names == (first.source_tag,)


def test_fork_keeps_tag_if_rollback_delete_fails():
    def fail_create(branch):
        if branch.branch_id == "b-1":
            raise RuntimeError("create boom")

    def fail_delete(bid):
        if bid == "b-0":
            raise RuntimeError("delete boom")

    store = BranchStore(on_create=fail_create, on_delete=fail_delete)
    store.register_source("e0-root", _sample_e0())

    with pytest.raises(ForkError, match="kept tag"):
        store.fork(ForkRequest(source_id="e0-root", ids=("b-0", "b-1")))

    # b-0 could not be deleted, so its SnapshotTag MUST be retained for recoverability
    assert store.branch_ids == ("b-0",)
    assert len(store.tag_names) == 1
    assert store.get_branch("b-0").source_tag == store.tag_names[0]


def test_fork_rejects_invalid_requests():
    store = BranchStore()
    store.register_source("e0-root", _sample_e0())

    # Unknown source
    with pytest.raises(ForkError, match="not found"):
        store.fork(ForkRequest(source_id="missing", count=1))
    # Mutually exclusive ids and id_prefix
    with pytest.raises(ForkError, match="mutually exclusive"):
        store.fork(ForkRequest(source_id="e0-root", ids=("a",), id_prefix="p"))
    # Out-of-range count
    with pytest.raises(ForkError, match="must be in"):
        store.fork(ForkRequest(source_id="e0-root", count=0))
    with pytest.raises(ForkError, match="must be in"):
        store.fork(ForkRequest(source_id="e0-root", count=MAX_FORK_COUNT + 1))
    # Duplicate ids
    with pytest.raises(ForkError, match="distinct"):
        store.fork(ForkRequest(source_id="e0-root", ids=("dup", "dup")))
    # Invalid label
    with pytest.raises(ForkError, match="DNS-1123"):
        store.fork(ForkRequest(source_id="e0-root", ids=("Bad_Label",)))
    # Mismatched count vs len(ids)
    with pytest.raises(ForkError, match="equal len"):
        store.fork(ForkRequest(source_id="e0-root", count=3, ids=("a", "b")))

    assert store.branch_ids == ()
    assert store.tag_names == ()


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
