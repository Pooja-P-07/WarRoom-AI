"""Strategist Agent: generates and revises AttackProposal using base, profile, and memory."""

from typing import Optional

from backend.agents.llm_client import call_structured_llm
from backend.agents.scout import ScoutReport
from shared.contracts import AttackProposal, BaseAnalysis, CriticObjection, PlayerProfile

# Housing space lookup used to validate/enforce player army_capacity deterministically
TROOP_HOUSING: dict[str, int] = {
    "Healer": 14,
    "Hog Rider": 5,
    "Miner": 5,
    "Balloon": 5,
    "Lava Hound": 30,
    "Baby Dragon": 10,
    "Wizard": 4,
    "Wall Breaker": 2,
    "Headhunter": 6,
    "Minion": 2,
    "Electro Dragon": 30,
    "Yeti": 18,
    "Sneaky Goblin": 3,
}


def compute_housing_space(army: dict[str, int]) -> int:
    """Compute deterministic housing space from troop counts."""
    return sum(TROOP_HOUSING.get(unit, 5) * count for unit, count in army.items())


def _scale_army_to_capacity(army: dict[str, int], capacity: int) -> dict[str, int]:
    """Deterministically trim excess filler troops if housing space exceeds army_capacity."""
    scaled = dict(army)
    trim_order = ["Hog Rider", "Miner", "Balloon", "Minion", "Wizard", "Electro Dragon"]
    while compute_housing_space(scaled) > capacity:
        changed = False
        for unit in trim_order:
            if scaled.get(unit, 0) > 1:
                scaled[unit] -= 1
                changed = True
                if compute_housing_space(scaled) <= capacity:
                    break
        if not changed:
            break
    return scaled


def _pick_strategy_and_coords(
    base: BaseAnalysis,
    profile: PlayerProfile,
    preferred_strategy: Optional[str],
) -> tuple[str, str, tuple[int, int]]:
    chars = set(base.base_characteristics)
    w, h = base.image_dimensions.width, base.image_dimensions.height
    eagle = next((s for s in base.structures if "eagle" in s.name.lower()), None)
    th = next((s for s in base.structures if "town hall" in s.name.lower()), None)

    if preferred_strategy:
        chosen = preferred_strategy
    elif "spread_layout" in chars and "Zap Lalo" in profile.preferred_strategies and "single_inferno" in chars:
        chosen = "Zap Lalo"
    elif "Queen Charge Hybrid" in profile.preferred_strategies:
        chosen = "Queen Charge Hybrid"
    elif profile.preferred_strategies:
        chosen = profile.preferred_strategies[0]
    else:
        chosen = "Queen Charge Hybrid"

    # Ground entry coordinates near Eagle/core flank
    if eagle:
        entry_x = max(80, eagle.x - 160) if eagle.x < w * 0.5 else min(w - 80, eagle.x + 160)
        entry_y = eagle.y
        side = "9 o'clock" if eagle.x < w * 0.5 else "3 o'clock"
    elif th:
        entry_x = max(80, th.x - 220)
        entry_y = min(h - 80, th.y + 120)
        side = "7 o'clock"
    else:
        entry_x, entry_y = int(w * 0.22), int(h * 0.5)
        side = "9 o'clock"

    return chosen, side, (int(entry_x), int(entry_y))


def run_strategist_initial(
    base: BaseAnalysis,
    scout: ScoutReport,
    profile: PlayerProfile,
    memory_lessons: list[str],
    army_capacity: int = 300,
    preferred_strategy: Optional[str] = None,
) -> AttackProposal:
    """Create initial personalised AttackProposal grounded in BaseAnalysis and PlayerProfile."""
    strategy_name, entry_side, entry_coords = _pick_strategy_and_coords(base, profile, preferred_strategy)

    if "lalo" in strategy_name.lower():
        raw_army = {"Lava Hound": 2, "Balloon": 26, "Minion": 10, "Baby Dragon": 2, "Headhunter": 2}
        spells = {"Lightning": 6, "Earthquake": 1, "Haste": 2, "Freeze": 2}
        funnel_plan = [
            "Drop 1 Baby Dragon on outer edge opposite Sui Hero push to establish air pathing.",
            "Send Barbarian King + Archer Queen to clear corner defense and pull CC if reachable.",
        ]
        spell_plan = [
            "Use 6 Lightning + 1 Earthquake to eliminate high-value Scattershot / Air Defense cluster.",
            "Use Haste spells to accelerate Balloons through outer defenses.",
            "Reserve Freeze for Multi-Inferno or Town Hall Giga Inferno.",
        ]
        steps = [
            f"1. Zap target cluster identified by Scout ({scout.attack_opportunities[0] if scout.attack_opportunities else 'high-value splash'}).",
            f"2. Deploy Sui Heroes at {entry_side} flank to set Lalo pathing.",
            "3. Launch Lava Hounds followed by staggered Balloon groups + Grand Warden (Air).",
            "4. Trigger Royal Champion on back-end defenses and clean up with Minions.",
        ]
    elif "electro" in strategy_name.lower():
        raw_army = {"Electro Dragon": 8, "Balloon": 8, "Baby Dragon": 1}
        spells = {"Rage": 3, "Freeze": 5}
        funnel_plan = [
            "Clear outer corner buildings with Heroes before dropping main Electro Dragon line.",
        ]
        spell_plan = [
            "Drop Rage early over core Air Defenses and Sweepers.",
            "Hold Freeze spells strictly for Single-Target Inferno Towers.",
        ]
        steps = [
            f"1. Funnel corners around {entry_side}.",
            "2. Deploy Balloons to soak Seeking Air Mines, then line Electro Dragons + Warden.",
            "3. Use Warden Eternal Tome through Town Hall Giga Inferno explosion.",
        ]
    else:
        raw_army = {
            "Healer": 5,
            "Hog Rider": 14,
            "Miner": 14,
            "Wizard": 4,
            "Balloon": 3,
            "Wall Breaker": 3,
        }
        spells = {"Rage": 2, "Heal": 2, "Freeze": 2, "Poison": 1}
        funnel_plan = [
            f"Start Queen Charge + 5 Healers at {entry_side} toward Eagle Artillery / core compartment.",
            "Deploy Barbarian King + Siege Barracks on adjacent flank to create a clean L-shaped path.",
        ]
        spell_plan = [
            "Use Rage on Archer Queen + Healers under Eagle/Scattershot fire.",
            "Drop Poison + Rage when enemy Clan Castle troops engage Queen.",
            "Layer Heal spells for Hog/Miner pack across multi-target splash zones.",
        ]
        steps = [
            f"1. Deploy Archer Queen + 5 Healers + Coco Loon at {entry_side} ({entry_coords[0]}, {entry_coords[1]}).",
            "2. Funnel side buildings with Wizard/Baby Dragon and break outer wall with Wall Breakers.",
            "3. Once Eagle & CC fall, release Barbarian King + Siege Barracks on opposite flank.",
            "4. Send Miners + Hog Riders + Grand Warden (Ground) + Royal Champion into remaining core.",
        ]

    army = _scale_army_to_capacity(raw_army, army_capacity)

    # Check optional LLM refinement only when explicitly enabled
    llm_payload = call_structured_llm(
        "You are the Strategist Agent for WARROOM AI. Return strict JSON for keys: reasoning_summary (str), risks (list[str]), extra_tip (str).",
        f"Base TH{base.town_hall_level}, characteristics={base.base_characteristics}, strategy={strategy_name}, memory={memory_lessons[:3]}",
        max_tokens=400,
    )

    risks = [
        "Town Hall 13 Giga Inferno death explosion can wipe grouped Miners/Balloons without Warden Tome or Freeze.",
    ]
    if scout.unresolved_uncertainties:
        risks.append(f"Unverified traps/CC: {scout.unresolved_uncertainties[0]}")
    if llm_payload and isinstance(llm_payload.get("risks"), list):
        risks.extend([str(r) for r in llm_payload["risks"][:2]])

    reasoning = (
        f"Selected {strategy_name} from {entry_side} because it aligns with player strengths "
        f"({', '.join(profile.preferred_strategies) or 'balanced ground/air'}) and targets key threats: "
        f"{scout.key_threats[0] if scout.key_threats else 'core defenses'}."
    )
    if memory_lessons:
        reasoning += f" Informed by strategic memory: {memory_lessons[0]}"
    if llm_payload and isinstance(llm_payload.get("reasoning_summary"), str):
        reasoning = llm_payload["reasoning_summary"]

    return AttackProposal(
        strategy_name=strategy_name,
        army_composition=army,
        spells=spells,
        entry_point=entry_side,
        entry_coords=entry_coords,
        funnel_plan=funnel_plan,
        spell_plan=spell_plan,
        execution_steps=steps,
        risks=risks,
        reasoning_summary=reasoning,
    )


def run_strategist_revision(
    initial: AttackProposal,
    objections: list[CriticObjection],
    base: BaseAnalysis,
    army_capacity: int = 300,
) -> AttackProposal:
    """Revise AttackProposal deterministically to address Critic objections."""
    revised = initial.model_copy(deep=True)
    changes_applied: list[str] = []

    for obj in objections:
        cat = obj.category.lower()
        if "capacity" in cat:
            revised.army_composition = _scale_army_to_capacity(revised.army_composition, army_capacity)
            changes_applied.append(f"Trimmed troop counts to fit <= {army_capacity} housing space.")
        elif "electro" in cat or "spread_layout" in cat:
            # Switch away from Electro Dragons on spread + single-inferno bases
            revised.strategy_name = "Queen Charge Hybrid"
            revised.army_composition = _scale_army_to_capacity(
                {"Healer": 5, "Hog Rider": 14, "Miner": 14, "Wizard": 4, "Balloon": 3, "Wall Breaker": 3},
                army_capacity,
            )
            revised.spells = {"Rage": 2, "Heal": 2, "Freeze": 2, "Poison": 1}
            changes_applied.append("Switched from Electro Dragon Spam to Queen Charge Hybrid to counter spread spacing & single Infernos.")
        elif "giga_inferno" in cat or "island_th" in cat:
            if revised.spells.get("Freeze", 0) < 2:
                revised.spells["Freeze"] = 2
            revised.spell_plan.append("Hold 1 Freeze + Grand Warden Eternal Tome exclusively for TH13 Giga Inferno core.")
            revised.funnel_plan.append("Use Battle Blimp or Siege Barracks edge funnel to prevent troops circling the TH island.")
            changes_applied.append("Added dedicated Freeze + Warden Tome timing and island funneling safeguard.")
        elif "clan_castle" in cat:
            if revised.spells.get("Poison", 0) < 1:
                revised.spells["Poison"] = 1
            revised.spell_plan.append("Drop Poison + Freeze immediately when enemy CC troops emerge.")
            changes_applied.append("Reserved Poison spell for unverified Clan Castle defenders.")
        elif "uncertainty" in cat:
            revised.execution_steps.append("Scout suspected trap/Tesla pocket with 1 Coco Balloon / Hog before full commit.")
            changes_applied.append("Added trap-probe micro-step for unresolved base uncertainties.")

    if changes_applied:
        revised.reasoning_summary = (
            f"{initial.reasoning_summary} [REVISED]: " + " ".join(changes_applied)
        )
    return revised
