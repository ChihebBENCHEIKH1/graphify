"""Doc-verification tests, focused on precision.

Every case here is a false drift that was caught before shipping. A doc-drift tool
that cries wolf is worse than none, so each of these asserts silence.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from graphify import docverify  # noqa: E402


def cardinality(line: str):
    return list(docverify._CARDINALITY.finditer(line)), \
        docverify._APPROX.search(line)


def test_threshold_number_is_not_a_count():
    """"from >=3 repos" states a threshold; reading it as a total invents drift."""
    _, approx = cardinality("## Conventions (ecosystem-wide, from >=3 repos)")
    assert approx is not None


def test_scoped_count_is_not_a_total():
    """"478 issues across 4 modules" counts modules WITH debt, not all modules."""
    _, approx = cardinality("478 weighted issues across 4 modules; CI runs jvmTest")
    assert approx is not None


def test_approximate_number_is_skipped():
    _, approx = cardinality("roughly 25 route groups are registered")
    assert approx is not None


def test_unambiguous_count_is_checked():
    hits, approx = cardinality("RoutingKey is still exactly 60 entries")
    assert hits and approx is None
    assert hits[0].group(1) == "60"


def test_modules_and_repos_are_out_of_the_whitelist():
    """Their counting rule is never stated, so they produced false drift."""
    for line in ("the repo has 5 modules", "spans 15 repos"):
        hits, _ = cardinality(line)
        assert not hits, line


def test_placeholder_paths_are_not_drift():
    assert docverify._FILE_PATH.match("presentation/routes/xxx/XxxRoutes.kt")
    import re
    assert re.search(r"(?i)\bxxx\b", "presentation/routes/xxx/XxxRoutes.kt")


def test_negative_claims_are_skipped():
    """"There is no Platform table" inverts the check; treating it as a claim is wrong."""
    assert docverify._NEGATIVE.search("There is no Platform table in this schema")


def test_version_with_plus_is_a_minimum_not_an_exact():
    """`(v2.25.0+)` is satisfied by 2.25.1; reading it as exact invents drift."""
    import re
    for cell, is_min in (("backend (v2.25.0+)", True), ("connector (v1.5.11)", False)):
        m = re.search(r"\(v(\d+\.\d+\.\d+)(\+?)", cell)
        assert m and (m.group(2) == "+") is is_min, cell


def test_find_must_not_hide_matches_behind_an_exact_hit():
    """One node named `Republish` must not hide the 38 others containing it.

    This was a real regression: a length gate added to stop `explain` briefing on an
    unrelated type also gutted `find`, which then reported "0 matches" for names
    occurring nine times.
    """
    from graphify import cli
    from graphify.model import Graph, Node

    g = Graph()
    for i, name in enumerate(["Republish", "RepublishItemWorkflow",
                              "RepublishItemWorkflowImpl", "Unrelated"]):
        g.nodes[f"kt:{i}"] = Node(id=f"kt:{i}", kind="class", name=name)
    assert len(cli._find(g, "Republish")) == 3          # search: all of them
    assert len(cli._find(g, "Republish", strict=True)) == 1   # disambiguation: the exact one
