"""Strategic Memory & Failure Prevention service using metadata filtering and tag similarity."""

from typing import Optional

from sqlalchemy.orm import Session

from backend.database import repository as repo
from backend.schemas.player import RecordAttackRequest
from shared.contracts import BaseAnalysis


def retrieve_relevant_memory(
    db: Session,
    player_id: str,
    *,
    base: BaseAnalysis,
    preferred_strategy: Optional[str] = None,
    limit: int = 5,
) -> list[dict]:
    """Retrieve relevant historical lessons and similar past attacks using tag/strategy similarity."""
    base_tags = set(base.base_characteristics)
    memories = repo.list_memory_records(db, player_id=player_id, limit=50)
    attacks = repo.list_attacks(db, player_id=player_id, limit=50)

    scored: list[tuple[float, dict]] = []

    for m in memories:
        m_tags = set(m.base_tags_json or [])
        union = base_tags | m_tags
        jaccard = (len(base_tags & m_tags) / len(union)) if union else 0.0
        strat_bonus = 0.35 if preferred_strategy and preferred_strategy.lower() in m.strategy_name.lower() else 0.0
        failure_bonus = 0.2 if m.outcome_type == "failure" else 0.05
        score = round(jaccard + strat_bonus + failure_bonus, 3)

        if score > 0.05 or not base_tags:
            scored.append(
                (
                    score,
                    {
                        "source": "memory_record",
                        "score": score,
                        "strategy_name": m.strategy_name,
                        "outcome_type": m.outcome_type,
                        "lesson_summary": m.lesson_summary,
                        "warning_flag": m.warning_flag,
                        "matched_tags": sorted(base_tags & m_tags),
                    },
                )
            )

    for a in attacks:
        a_tags = set(a.base_tags_json or [])
        overlap = base_tags & a_tags
        if not overlap and not (preferred_strategy and preferred_strategy.lower() in a.strategy_used.lower()):
            continue
        union = base_tags | a_tags
        jaccard = (len(overlap) / len(union)) if union else 0.0
        th_bonus = 0.15 if a.enemy_th_level == base.town_hall_level else 0.0
        score = round(jaccard + th_bonus, 3)
        note = a.outcome_notes or f"{a.stars}★ ({a.destruction_pct:.0f}%)"
        scored.append(
            (
                score,
                {
                    "source": "similar_attack",
                    "score": score,
                    "strategy_name": a.strategy_used,
                    "outcome_type": "success" if a.stars == 3 else ("failure" if a.stars <= 1 else "partial"),
                    "lesson_summary": f"Similar past TH{a.enemy_th_level} attack ({a.strategy_used}, {a.stars}★ {a.destruction_pct:.0f}%): {note}",
                    "warning_flag": note if a.stars <= 1 else None,
                    "matched_tags": sorted(overlap),
                },
            )
        )

    scored.sort(key=lambda item: item[0], reverse=True)
    # Deduplicate by lesson_summary while preserving top relevance order
    seen: set[str] = set()
    results: list[dict] = []
    for _, entry in scored:
        text = entry["lesson_summary"]
        if text not in seen:
            seen.add(text)
            results.append(entry)
        if len(results) >= limit:
            break
    return results


def record_attack_with_lesson(
    db: Session,
    player_id: str,
    payload: RecordAttackRequest,
):
    """Persist a new attack record and extract a reusable strategic memory lesson."""
    atk = repo.create_attack(
        db,
        player_id=player_id,
        enemy_th_level=payload.enemy_th_level,
        strategy_used=payload.strategy_used,
        army_composition=payload.army_composition,
        destruction_pct=payload.destruction_pct,
        stars=payload.stars,
        base_tags=payload.base_tags,
        outcome_notes=payload.outcome_notes,
        base_analysis_id=payload.base_analysis_id,
    )

    if payload.stars == 3 or payload.destruction_pct >= 96.0:
        outcome_type = "success"
        warning_flag = None
        default_note = f"{payload.strategy_used} achieved {payload.stars}★ ({payload.destruction_pct:.0f}%) against TH{payload.enemy_th_level}."
    elif payload.stars <= 1 or payload.destruction_pct < 70.0:
        outcome_type = "failure"
        warning_flag = f"Low outcome ({payload.stars}★ {payload.destruction_pct:.0f}%) with {payload.strategy_used}."
        default_note = f"Caution using {payload.strategy_used} on {', '.join(payload.base_tags) or 'similar layouts'} ({payload.stars}★ {payload.destruction_pct:.0f}%)."
    else:
        outcome_type = "partial"
        warning_flag = None
        default_note = f"{payload.strategy_used} scored {payload.stars}★ ({payload.destruction_pct:.0f}%); tighten cleanup/spell timing."

    lesson_summary = payload.outcome_notes.strip() if payload.outcome_notes else default_note
    if payload.base_tags:
        lesson_summary = f"[{', '.join(payload.base_tags)}] {lesson_summary}"

    repo.create_memory_record(
        db,
        player_id=player_id,
        attack_id=atk.id,
        strategy_name=payload.strategy_used,
        base_tags=payload.base_tags,
        outcome_type=outcome_type,
        lesson_summary=lesson_summary,
        warning_flag=warning_flag,
    )
    return atk
