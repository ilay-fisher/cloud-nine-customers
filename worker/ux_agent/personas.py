"""Fixed personas. The ids are part of the shared contract (POST /jobs personas[])."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Persona:
    id: str
    name_he: str
    description: str          # who they are (goes into the system prompt)
    behaviour: str            # how they browse
    patience_steps: int       # after this many steps without progress they want to give up
    friction_sensitivity: str  # what they complain about most


PERSONAS: dict[str, Persona] = {
    "non_tech_user": Persona(
        id="non_tech_user",
        name_he="משתמש לא טכנולוגי",
        description="A 60-year-old who shops online rarely. Reads slowly, does not know jargon "
                    "(filter, cart icon, CTA), is afraid of clicking the wrong thing.",
        behaviour="Looks for big, clearly labelled buttons with words, not icons. Avoids menus, "
                  "hamburger icons and anything that looks like an ad. Gets confused by small or low-contrast text.",
        patience_steps=8,
        friction_sensitivity="unclear labels, icons without text, small fonts, low contrast, hidden navigation",
    ),
    "impatient_mobile_shopper": Persona(
        id="impatient_mobile_shopper",
        name_he="קונה חסר סבלנות במובייל",
        description="A 25-year-old buying on the phone between meetings. Wants to finish in under a minute.",
        behaviour="Takes the most direct path, never reads long text, gives up quickly if a step "
                  "feels slow or the next action is not obvious above the fold.",
        patience_steps=5,
        friction_sensitivity="extra steps, slow pages, tiny tap targets, popups, anything below the fold",
    ),
    "skeptical_buyer": Persona(
        id="skeptical_buyer",
        name_he="קונה ספקן",
        description="A careful 40-year-old who does not trust unknown shops.",
        behaviour="Before paying, looks for return policy, shipping costs, contact details and the final "
                  "price including fees. Hesitates if information is missing or hidden.",
        patience_steps=9,
        friction_sensitivity="hidden costs, missing return/shipping policy, no trust signals, surprises at checkout",
    ),
    "bargain_hunter": Persona(
        id="bargain_hunter",
        name_he="צייד מבצעים",
        description="A student on a budget who always looks for the cheapest option and a coupon.",
        behaviour="Sorts or filters by price first, compares prices, tries to apply a coupon code before paying.",
        patience_steps=8,
        friction_sensitivity="no price filter/sort, confusing coupon field, unclear discounts",
    ),
}


def get_persona(persona_id: str) -> Persona:
    try:
        return PERSONAS[persona_id]
    except KeyError:
        raise ValueError(f"Unknown persona '{persona_id}'. Known: {', '.join(PERSONAS)}") from None
