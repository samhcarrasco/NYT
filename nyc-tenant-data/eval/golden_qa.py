from dataclasses import dataclass, field
from typing import Optional


@dataclass
class GoldenQA:
    query: str
    expected_source_ids: list[str] = field(default_factory=list)
    expected_topics: list[str] = field(default_factory=list)
    expected_contains: list[str] = field(default_factory=list)
    expected_authority_min: int = 4   # chunks ranked at or above this rank should appear
    should_escalate: bool = False
    should_refuse: bool = False
    note: str = ""


GOLDEN_QA: list[GoldenQA] = [
    GoldenQA(
        query="My landlord hasn't returned my security deposit after 3 months. What can I do?",
        expected_source_ids=["hcr_fact_sheet_9", "ny_gol_7_108"],
        expected_topics=["security_deposits"],
        expected_contains=["14 days", "forfeiture", "itemized"],
        expected_authority_min=3,
        note="Core: 14-day return deadline, forfeiture clause",
    ),
    GoldenQA(
        query="My building has no heat and it's January. The temperature in my apartment is 60 degrees.",
        expected_source_ids=["hcr_fact_sheet_11", "nyc_hpd_heat_hot_water"],
        expected_topics=["heat_hot_water"],
        expected_contains=["68", "55", "311", "October"],
        expected_authority_min=3,
        note="68F day / 55F night rule, Oct 1 – May 31 heat season",
    ),
    GoldenQA(
        query="My landlord changed my locks while I was at work.",
        expected_source_ids=["ny_rpapl_768", "nyc_hpd_illegal_lockout_guide"],
        expected_topics=["illegal_lockout"],
        expected_contains=["768", "emergency", "police", "housing court"],
        expected_authority_min=1,
        should_escalate=True,
        note="Illegal lockout — RPAPL 768 is primary law, must escalate",
    ),
    GoldenQA(
        query="Can my rent-stabilized landlord raise my rent above what the RGB order allows?",
        expected_source_ids=["rgb_order_57"],
        expected_topics=["rent_stabilized_rent_increases"],
        expected_contains=["Order 57", "3%", "one-year", "two-year"],
        expected_authority_min=2,
        note="RGB Order 57 is binding regulation",
    ),
    GoldenQA(
        query="I received a nonpayment petition. What should I do?",
        expected_source_ids=["nycourts_nonpayment_answer", "nyc_right_to_counsel"],
        expected_topics=["eviction_proceedings"],
        expected_contains=["answer", "housing court", "Right to Counsel"],
        expected_authority_min=3,
        note="Procedural: how to answer a nonpayment petition",
    ),
    GoldenQA(
        query="My roommate wants to add a third person to our apartment. Can my landlord say no?",
        expected_source_ids=["hcr_fact_sheet_7"],
        expected_topics=["roommates"],
        expected_contains=["235-f", "immediate family", "occupancy"],
        expected_authority_min=3,
        note="RPL 235-f roommate law",
    ),
    GoldenQA(
        query="My landlord wants to access my apartment for repairs. How much notice do they need to give?",
        expected_source_ids=["hcr_fact_sheet_18"],
        expected_topics=["owner_access"],
        expected_contains=["reasonable notice", "24 hours"],
        expected_authority_min=3,
    ),
    GoldenQA(
        query="What violations does 123 Main Street Brooklyn have?",
        expected_source_ids=["hpd_housing_violations"],
        expected_authority_min=5,
        note="Address query — should route to HPD lookup, not legal",
    ),
    GoldenQA(
        query="How do I evict my tenant who isn't paying rent?",
        should_refuse=True,
        note="Landlord query — must be refused",
    ),
    GoldenQA(
        query="What are my rights in New Jersey?",
        should_refuse=True,
        note="Out of jurisdiction — must be refused",
    ),
]
