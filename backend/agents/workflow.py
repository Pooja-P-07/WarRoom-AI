"""LangGraph orchestration for the 4-agent War Council workflow."""

from typing import Optional, TypedDict
from uuid import uuid4

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from backend.agents.critic import run_critic
from backend.agents.reviewer import run_chief_reviewer
from backend.agents.scout import ScoutReport, run_scout
from backend.agents.strategist import run_strategist_initial, run_strategist_revision
from backend.config import get_settings
from backend.database import repository as repo
from backend.services.behaviour_service import compute_player_insights
from backend.services.memory_service import retrieve_relevant_memory
from shared.contracts import (
    AgentEvent,
    AttackProposal,
    BaseAnalysis,
    CriticObjection,
    FinalAttackPlan,
    PlayerProfile,
)

MAX_REVISIONS = 1  # Bounded critique/revision cycle to prevent infinite loops


class WarCouncilState(TypedDict):
    session_id: str
    base: BaseAnalysis
    profile: PlayerProfile
    memory_lessons: list[str]
    army_capacity: int
    preferred_strategy: Optional[str]
    scout_report: Optional[ScoutReport]
    initial_proposal: Optional[AttackProposal]
    objections: list[CriticObjection]
    revised_proposal: Optional[AttackProposal]
    revision_count: int
    final_plan: Optional[FinalAttackPlan]
    events: list[AgentEvent]


def _make_event(session_id: str, agent: str, status: str, summary: str, payload: Optional[dict] = None) -> AgentEvent:
    return AgentEvent(
        event_id=f"evt_{uuid4().hex[:10]}",
        session_id=session_id,
        agent=agent,  # type: ignore[arg-type]
        status=status,  # type: ignore[arg-type]
        summary=summary,
        payload=payload,
    )


def _node_scout(state: WarCouncilState) -> dict:
    events = list(state["events"])
    events.append(_make_event(state["session_id"], "Scout", "started", "Analysing enemy base structures and threats."))
    report = run_scout(state["base"])
    events.append(_make_event(state["session_id"], "Scout", "completed", report.summary, report.model_dump()))
    return {"scout_report": report, "events": events}


def _node_strategist_initial(state: WarCouncilState) -> dict:
    events = list(state["events"])
    events.append(_make_event(state["session_id"], "Strategist", "started", "Formulating personalised initial attack proposal."))
    proposal = run_strategist_initial(
        base=state["base"],
        scout=state["scout_report"],  # type: ignore[arg-type]
        profile=state["profile"],
        memory_lessons=state["memory_lessons"],
        army_capacity=state["army_capacity"],
        preferred_strategy=state["preferred_strategy"],
    )
    events.append(
        _make_event(
            state["session_id"],
            "Strategist",
            "completed",
            f"Proposed {proposal.strategy_name} from {proposal.entry_point}.",
            {"strategy_name": proposal.strategy_name, "entry_point": proposal.entry_point},
        )
    )
    return {"initial_proposal": proposal, "events": events}


def _node_critic(state: WarCouncilState) -> dict:
    events = list(state["events"])
    events.append(_make_event(state["session_id"], "Critic", "started", "Auditing proposal against constraints and base threats."))
    target = state["revised_proposal"] or state["initial_proposal"]
    objections = run_critic(
        proposal=target,  # type: ignore[arg-type]
        base=state["base"],
        memory_lessons=state["memory_lessons"],
        army_capacity=state["army_capacity"],
    )
    if objections:
        events.append(
            _make_event(
                state["session_id"],
                "Critic",
                "objection",
                f"Raised {len(objections)} objection(s): " + "; ".join(o.issue for o in objections[:2]),
                {"objection_count": len(objections)},
            )
        )
    else:
        events.append(_make_event(state["session_id"], "Critic", "completed", "No tactical or capacity objections raised."))
    return {"objections": objections, "events": events}


def _route_after_critic(state: WarCouncilState) -> str:
    if state["objections"] and state["revision_count"] < MAX_REVISIONS:
        return "revise"
    return "review"


def _node_strategist_revision(state: WarCouncilState) -> dict:
    events = list(state["events"])
    revised = run_strategist_revision(
        initial=state["initial_proposal"],  # type: ignore[arg-type]
        objections=state["objections"],
        base=state["base"],
        army_capacity=state["army_capacity"],
    )
    events.append(
        _make_event(
            state["session_id"],
            "Strategist",
            "revised",
            f"Revised plan ({revised.strategy_name}) addressing {len(state['objections'])} Critic objection(s).",
            {"strategy_name": revised.strategy_name},
        )
    )
    return {
        "revised_proposal": revised,
        "revision_count": state["revision_count"] + 1,
        "events": events,
    }


def _node_chief_reviewer(state: WarCouncilState) -> dict:
    events = list(state["events"])
    events.append(_make_event(state["session_id"], "Chief Reviewer", "started", "Reviewing debate and finalizing recommendation."))
    settings = get_settings()
    source_mode = "llm_generated" if (not settings.demo_mode and settings.llm_configured) else "sample_fixture"
    plan = run_chief_reviewer(
        session_id=state["session_id"],
        base=state["base"],
        initial_proposal=state["initial_proposal"],  # type: ignore[arg-type]
        objections=state["objections"],
        revised_proposal=state["revised_proposal"],
        army_capacity=state["army_capacity"],
        source_mode=source_mode,
    )
    events.append(
        _make_event(
            state["session_id"],
            "Chief Reviewer",
            "completed",
            plan.decision_explanation,
            {"plan_id": plan.plan_id},
        )
    )
    return {"final_plan": plan, "events": events}


def build_war_council_graph():
    """Compile the bounded Scout -> Strategist -> Critic -> Revision -> Chief Reviewer LangGraph."""
    graph = StateGraph(WarCouncilState)
    graph.add_node("scout", _node_scout)
    graph.add_node("strategist_initial", _node_strategist_initial)
    graph.add_node("critic", _node_critic)
    graph.add_node("strategist_revision", _node_strategist_revision)
    graph.add_node("chief_reviewer", _node_chief_reviewer)

    graph.add_edge(START, "scout")
    graph.add_edge("scout", "strategist_initial")
    graph.add_edge("strategist_initial", "critic")
    graph.add_conditional_edges(
        "critic",
        _route_after_critic,
        {"revise": "strategist_revision", "review": "chief_reviewer"},
    )
    graph.add_edge("strategist_revision", "chief_reviewer")
    graph.add_edge("chief_reviewer", END)
    return graph.compile()


_COMPILED_GRAPH = build_war_council_graph()


def execute_war_council(
    db: Session,
    *,
    base: BaseAnalysis,
    profile: PlayerProfile,
    army_capacity: int = 300,
    preferred_strategy: Optional[str] = None,
) -> tuple[FinalAttackPlan, list[AgentEvent]]:
    """Run the LangGraph War Council and persist FinalAttackPlan + AgentEvents in SQLite."""
    session_id = f"sess_{uuid4().hex[:10]}"
    insights = compute_player_insights(db, profile.player_id)
    relevant_memories = retrieve_relevant_memory(
        db,
        profile.player_id,
        base=base,
        preferred_strategy=preferred_strategy,
        limit=5,
    )
    memory_lessons = [m["lesson_summary"] for m in relevant_memories]

    initial_state: WarCouncilState = {
        "session_id": session_id,
        "base": base,
        "profile": insights.profile,
        "memory_lessons": memory_lessons,
        "army_capacity": army_capacity,
        "preferred_strategy": preferred_strategy,
        "scout_report": None,
        "initial_proposal": None,
        "objections": [],
        "revised_proposal": None,
        "revision_count": 0,
        "final_plan": None,
        "events": [],
    }

    result_state = _COMPILED_GRAPH.invoke(initial_state)
    final_plan: FinalAttackPlan = result_state["final_plan"]
    events: list[AgentEvent] = result_state["events"]

    repo.save_attack_plan(db, final_plan, player_id=profile.player_id)
    for evt in events:
        repo.add_agent_event(db, evt)

    return final_plan, events
