"""
Agent 3 — Halal Screening Agent  (single-purpose filter)

Responsibilities:
  • Given the investable universe from Agent 2, run deterministic
    Shariah compliance screening.
  • Works with InstrumentCandidate objects (dynamic universe).
  • Output: Eligible / Ineligible / Unknown with reason codes.

This agent is 100 % deterministic — no LLM calls.
The rules engine lives in tools.py.
"""

from __future__ import annotations

import logging

from app.agents.v2.schemas import (
    EvidencePack,
    HalalScreenPack,
)
from app.agents.v2.tools import screen_halal

logger = logging.getLogger(__name__)


def run(evidence: EvidencePack, halal_only: bool = False) -> HalalScreenPack:
    """
    Screen every instrument in the evidence pack for Shariah compliance.

    If halal_only is False, the screen still runs (for UI labelling)
    but the pipeline won't filter instruments out.
    """
    pack = screen_halal(evidence.instruments)

    eligible = sum(1 for r in pack.results if r.eligibility.value == "eligible")
    ineligible = sum(1 for r in pack.results if r.eligibility.value == "ineligible")
    unknown = sum(1 for r in pack.results if r.eligibility.value == "unknown")

    logger.info(
        "Halal screen: %d eligible, %d ineligible, %d unknown (halal_only=%s)",
        eligible, ineligible, unknown, halal_only,
    )

    return pack
