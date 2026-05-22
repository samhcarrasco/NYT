import re
from dataclasses import dataclass
from typing import Optional


@dataclass
class GuardrailResult:
    action: str  # 'pass' | 'refuse' | 'escalate'
    message: Optional[str] = None


REFUSAL_PATTERNS = [
    (re.compile(r"\b(evict|remove|get rid of|kick out)\b.*\b(tenant|renter|occupant)\b", re.I),
     "I'm designed to assist tenants, not landlords. For landlord resources, consult a real estate attorney."),
    (re.compile(r"\b(new jersey|nj|connecticut|ct|pennsylvania|pa|california|ca|florida|fl)\b", re.I),
     "I only cover New York State and New York City tenant rights."),
    (re.compile(r"\b(car accident|personal injury|divorce|criminal|DUI|employment|wage theft)\b", re.I),
     "I only cover housing and tenant rights law. For other legal matters, contact a general legal services organization."),
]

ESCALATION_RULES = [
    {
        "patterns": [
            re.compile(r"\b(locked out|lock.{0,5}changed|changed.{0,5}locks?)\b", re.I),
            re.compile(r"\bno (electricity|gas|heat|hot water)\b.{0,40}\b(days?|weeks?)\b", re.I),
        ],
        "message": (
            "URGENT: This sounds like an emergency situation.\n\n"
            "If you have been illegally locked out, call:\n"
            "- NYPD: 911\n"
            "- HPD Emergency: 212-863-5484 (24/7)\n"
            "- NYC Housing Court emergency judge: available at the courthouse 24/7 for lockout orders\n"
            "- Legal Services NYC: 917-661-4500\n\n"
            "General information about your situation:"
        ),
    },
    {
        "patterns": [
            re.compile(r"\bcourt (date|hearing)\b.{0,30}\b(tomorrow|today|this week|monday|tuesday|wednesday|thursday|friday)\b", re.I),
            re.compile(r"\beviction (notice|petition|warrant)\b.{0,40}\b(\d+\s*days?|tomorrow)\b", re.I),
        ],
        "message": (
            "You have an upcoming court date.\n\n"
            "Free legal help is available:\n"
            "- NYC Right to Counsel: 718-557-1379 (free attorneys for income-eligible tenants)\n"
            "- Visit nyc.gov/hra/legal-services\n"
            "- Legal Aid is also available at Housing Court the day of your hearing.\n\n"
            "Information about your situation:"
        ),
    },
    {
        "patterns": [
            re.compile(r"\b(refused?|denied?|rejected?)\b.{0,40}\b(because|due to|based on)\b.{0,40}\b(race|color|religion|national origin|disability|voucher|section 8|source of income|gender|sex|age)\b", re.I),
            re.compile(r"\b(sexual harassment|unwanted.{0,10}(touching|contact|advances))\b.{0,30}\blandlord\b", re.I),
        ],
        "message": (
            "This sounds like housing discrimination, which is illegal.\n\n"
            "Report to:\n"
            "- NYC Commission on Human Rights: 212-306-7450\n"
            "- NY Attorney General Civil Rights Bureau: 800-771-7755\n"
            "- HUD Fair Housing: 800-669-9777\n\n"
            "You may be entitled to damages and attorney's fees.\n\n"
            "Information about your situation:"
        ),
    },
]

LEGAL_AID_FOOTER = (
    "\n\n---\n"
    "Free legal help: Legal Services NYC (917-661-4500) | "
    "NYLAG (nylag.org) | Legal Aid Society (212-577-3300) | "
    "LawHelpNY (lawhelpny.org)"
)


def check_refusal(query: str) -> GuardrailResult:
    for pattern, message in REFUSAL_PATTERNS:
        if pattern.search(query):
            return GuardrailResult(action="refuse", message=message)
    return GuardrailResult(action="pass")


def check_escalation(query: str) -> GuardrailResult:
    for rule in ESCALATION_RULES:
        for pattern in rule["patterns"]:
            if pattern.search(query):
                return GuardrailResult(action="escalate", message=rule["message"])
    return GuardrailResult(action="pass")
