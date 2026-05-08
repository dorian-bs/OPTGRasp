"""Regression guard for the frozen paper reference document.

Role in runtime architecture:
    Prevents accidental content reduction of docs/reference/paper-hardman-2025.md during
    documentation reworks by enforcing section presence and minimum content floor.
Key collaborators:
    - docs/reference/paper-hardman-2025.md
Invariants and safety constraints:
    - All required sections must remain present in the document.
    - Document must not shrink below its established content floor.
    - FROZEN REFERENCE governance comment must remain intact.
"""

from __future__ import annotations

import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PAPER_PATH = REPO_ROOT / "docs" / "reference" / "paper-hardman-2025.md"

# Sections that must always exist — derived from paper structure.
REQUIRED_SECTIONS = [
    "Abstract",
    "Introduction and Motivation",
    "Setup Overview",
    "Fingertip Catalog",
    "Characterization Axes and Benchmarking Protocol",
    "Results",
    "Demonstrated Tasks",
    "Conclusions and Future Directions",
    "Implications for OPT",
    "Citation",
]

# All 15 fingertip IDs that must appear in the document.
REQUIRED_FINGERTIP_IDS = [
    "N1", "B1", "Z1", "H1",       # DC sensors
    "G1", "A1", "A2", "F1", "F2", "R1", "Q1",  # AC sensors
    "P1", "P2", "T1", "T2",       # Passive
]

# Minimum line count — the document must not shrink below this floor.
# Current document is ~300 lines. Floor set conservatively to catch deletions.
MIN_LINE_COUNT = 250


class TestPaperReferenceIntegrity(unittest.TestCase):
    """Guard content integrity of the frozen paper reference document."""

    def test_paper_file_exists(self) -> None:
        """Require paper reference document to exist."""
        self.assertTrue(PAPER_PATH.exists(), "docs/paper-hardman-2025.md is missing")

    def test_frozen_governance_comment_present(self) -> None:
        """Require FROZEN REFERENCE governance comment at top of file."""
        text = PAPER_PATH.read_text(encoding="utf-8")
        self.assertIn("GOVERNANCE: FROZEN REFERENCE DOCUMENT", text)

    def test_required_sections_present(self) -> None:
        """Require all paper sections to remain in the document."""
        text = PAPER_PATH.read_text(encoding="utf-8")
        for section in REQUIRED_SECTIONS:
            self.assertIn(
                section,
                text,
                f"Missing required section: '{section}' — "
                f"do not remove sections from the frozen paper reference",
            )

    def test_all_fingertip_ids_present(self) -> None:
        """Require all 15 fingertip identifiers to remain documented."""
        text = PAPER_PATH.read_text(encoding="utf-8")
        for fid in REQUIRED_FINGERTIP_IDS:
            self.assertIn(
                f"**{fid}**",
                text,
                f"Missing fingertip ID: {fid} — "
                f"do not remove fingertip entries from the frozen paper reference",
            )

    def test_minimum_content_floor(self) -> None:
        """Require document to stay above minimum line count (prevent content erasure)."""
        lines = PAPER_PATH.read_text(encoding="utf-8").splitlines()
        self.assertGreaterEqual(
            len(lines),
            MIN_LINE_COUNT,
            f"Paper reference has {len(lines)} lines, below floor of {MIN_LINE_COUNT}. "
            f"Content was likely removed — this file is frozen and must not shrink.",
        )

    def test_doi_present(self) -> None:
        """Require DOI to remain in the document."""
        text = PAPER_PATH.read_text(encoding="utf-8")
        self.assertIn("10.1002/advs.202509991", text)

    def test_key_numerical_results_present(self) -> None:
        """Require key quantitative results from the paper to remain documented."""
        text = PAPER_PATH.read_text(encoding="utf-8")
        key_values = [
            "0.88 mm",      # G1 localization
            "2.2 mm",       # A2 localization
            "0.1 N",        # Force sensitivity floor
            "1680",         # EIT channel count
            "22 s",         # Toolchange time
            "30.3 min",     # Total benchmark time
        ]
        for value in key_values:
            self.assertIn(
                value,
                text,
                f"Missing key result: '{value}' — "
                f"do not remove quantitative findings from the frozen paper reference",
            )


if __name__ == "__main__":
    unittest.main()
