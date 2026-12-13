"""Universal catalogue structure shared by every catalogue version (P5: no tenant content)."""
import json
from pathlib import Path

from baseline.author.controls_a import CONTROLS_A
from baseline.author.controls_b import CONTROLS_B

BASE_VERSION = "0.1.0-draft"   # the v0.1 control set that v0.2 extends
DOMAIN_ARCHITECTURE = {
    "pillars": "Primary grouping (0.3.0, owner decision G1/G4 2026-12-02): the Microsoft Zero Trust Assessment pillars Identity, Devices, Network, Infrastructure, Data, Security Operations and AI. Each D-code sub-area belongs to exactly one pillar; Infrastructure has no control yet and AI is deferred",
    "D01-D13": "Individual security sub-areas (stable identifiers inside every control ID)",
    "D14": "Roll-up: overall Zero Trust architecture / security posture, computed from D01-D13 and D15; owns no controls and duplicates none",
    "D15": "Network Security (added domain)",
    "future": "AI / Agent Security - deferred; relevant ZTA tests are captured under the closest existing domain and flagged 'future_ai_domain'",
}
TIER_DEFINITIONS = {
    "mandatory": "Fundamental protections whose absence commonly enables account or tenant compromise.",
    "recommended": "Standard hardening expected in a reasonably secured tenant.",
    "advanced": "Defence-in-depth, optional-product or add-on controls.",
}


def _domains_file() -> dict:
    # The authoring scripts rebuild only the frozen 0.3.0 snapshot, so they read the area file as it was then.
    # The live baseline/domains.json moved on with 0.4.0 (Infrastructure and AI areas opened, 2026-12-09).
    return json.loads((Path("baseline") / "history" / "domains-0.3.0.json").read_text(encoding="utf-8"))


def domains() -> dict:
    return _domains_file()["domains"]


def pillars() -> dict:
    """Zero Trust Assessment pillars (primary grouping since catalogue 0.3.0)."""
    return _domains_file()["pillars"]


def domain_pillar() -> dict:
    """D-code sub-area -> pillar id (many-to-one; D14 is the roll-up and has no pillar)."""
    return _domains_file()["domain_pillar"]


def base_controls() -> list[dict]:
    return [dict(c) for c in CONTROLS_A + CONTROLS_B]
