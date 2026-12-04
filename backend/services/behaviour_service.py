"""Player Behaviour Intelligence service using deterministic statistics and rules."""

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from backend.database import repository as repo
from backend.schemas.player import MemoryLessonItem, PlayerInsightsResponse


def compute_player_insights(db: Session, player_id: str) -> PlayerInsightsResponse:
    """Calculate deterministic player metrics, trends, strengths, weaknesses, and recommendations."""
    player = repo.get_player(db, player_id)
    if player is None:
        raise ValueError(f"Player '{player_id}' not found.")

    attacks = repo.list_attacks(db, player_id=player_id, limit=500)
    metric = repo.recompute_basic_metrics(db, player_id)

    strengths: list[str] = []
    weaknesses: list[str] = []
    recommended: list[str] = []
    category_perf: dict[str, dict[str, float]] = {}
    recent_trend = "insufficient_data"

    if not attacks:
        data_quality_note = "No attack records available yet. Record attacks to generate evidence-backed insights."
    else:
        rows = [
            {
                "strategy": a.strategy_used,
                "destruction": float(a.destruction_pct),
                "stars": int(a.stars),
                "base_tags": a.base_tags_json or [],
                "recorded_at": a.recorded_at,
            }
            for a in attacks
        ]
        df = pd.DataFrame(rows)

        # Recent trend: compare newest 3 attacks against overall mean when >= 4 attacks exist
        if len(df) >= 4:
            recent_mean = float(np.mean(df.head(3)["destruction"]))
            overall_mean = float(np.mean(df["destruction"]))
            delta = recent_mean - overall_mean
            if delta >= 4.0:
                recent_trend = f"improving (+{delta:.1f}% vs overall avg)"
            elif delta <= -4.0:
                recent_trend = f"declining ({delta:.1f}% vs overall avg)"
            else:
                recent_trend = f"stable ({delta:+.1f}% vs overall avg)"

        # Strategy-level evidence rules
        strat_groups = df.groupby("strategy")
        ranked_strats: list[tuple[str, float, float, int]] = []
        for strat, grp in strat_groups:
            cnt = len(grp)
            avg_d = float(grp["destruction"].mean())
            three_rate = float((grp["stars"] == 3).mean())
            ranked_strats.append((str(strat), avg_d, three_rate, cnt))

        ranked_strats.sort(key=lambda x: (x[2], x[1], x[3]), reverse=True)

        for strat, avg_d, three_rate, cnt in ranked_strats:
            if cnt >= 2 and (avg_d >= 88.0 or three_rate >= 0.5):
                strengths.append(
                    f"Strong execution with {strat}: {avg_d:.1f}% avg destruction and {three_rate * 100:.0f}% 3-star rate ({cnt} attacks)."
                )
            elif avg_d < 78.0 or (cnt >= 2 and three_rate == 0.0):
                weaknesses.append(
                    f"Lower consistency with {strat}: {avg_d:.1f}% avg destruction and {three_rate * 100:.0f}% 3-star rate ({cnt} attack(s))."
                )
            if avg_d >= 80.0:
                recommended.append(strat)

        # Category / base_tag performance (only report tags with >= 2 samples)
        tag_rows: list[dict] = []
        for r in rows:
            for tag in r["base_tags"]:
                tag_rows.append({"tag": tag, "destruction": r["destruction"], "stars": r["stars"]})

        if tag_rows:
            tag_df = pd.DataFrame(tag_rows)
            for tag, grp in tag_df.groupby("tag"):
                cnt = int(len(grp))
                if cnt >= 2:
                    avg_d = round(float(grp["destruction"].mean()), 2)
                    avg_s = round(float(grp["stars"].mean()), 2)
                    category_perf[str(tag)] = {
                        "count": float(cnt),
                        "avg_destruction_pct": avg_d,
                        "avg_stars": avg_s,
                    }
                    if avg_d < 86.0 and avg_s < 2.0:
                        weaknesses.append(
                            f"Recurring drop against '{tag}' bases: {avg_d:.1f}% avg destruction, {avg_s:.2f} avg stars ({cnt} attacks)."
                        )

        if not strengths:
            top = ranked_strats[0]
            strengths.append(
                f"Highest observed output with {top[0]} ({top[1]:.1f}% avg destruction over {top[3]} attack(s))."
            )
        if not weaknesses:
            weaknesses.append("No major recurring failure pattern detected in current attack sample.")
        if not recommended:
            recommended = [ranked_strats[0][0]]

        if len(attacks) < 5:
            data_quality_note = f"Low sample size ({len(attacks)} attacks). Insights are preliminary."
        elif len(attacks) < 10:
            data_quality_note = f"Moderate sample size ({len(attacks)} attacks). Record 10+ attacks for high confidence."
        else:
            data_quality_note = f"High sample confidence ({len(attacks)} recorded attacks)."

    # Persist computed strengths & weaknesses in player_metrics
    metric.strengths_json = strengths
    metric.weaknesses_json = weaknesses
    db.commit()
    db.refresh(metric)

    profile = repo.to_player_profile(db, player)
    memories = repo.list_memory_records(db, player_id=player_id, limit=15)
    memory_items = [
        MemoryLessonItem(
            memory_id=m.id,
            strategy_name=m.strategy_name,
            base_tags=m.base_tags_json or [],
            outcome_type=m.outcome_type,
            lesson_summary=m.lesson_summary,
            warning_flag=m.warning_flag,
        )
        for m in memories
    ]

    return PlayerInsightsResponse(
        profile=profile,
        recent_trend=recent_trend,
        category_performance=category_perf,
        recent_lessons=[m.lesson_summary for m in memories[:5]],
        memory_records=memory_items,
        recommended_strategies=recommended,
        data_quality_note=data_quality_note,
    )
