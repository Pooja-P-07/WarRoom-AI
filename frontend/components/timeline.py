"""Plotly Gantt-style builder and laboratory upgrade timeline component."""

from datetime import datetime, timezone

import plotly.graph_objects as go
import streamlit as st


def render_upgrade_timeline(tasks: list[dict], war_windows: list[dict], title: str) -> None:
    """Render deterministic builder/lab upgrade bars alongside shaded war windows."""
    if not tasks:
        st.info("No affordable upgrades scheduled under current resource constraints.")
        return

    fig = go.Figure()

    color_by_cat = {
        "hero": "#f59e0b",
        "offense": "#22d3ee",
        "defense": "#3b82f6",
        "lab": "#10b981",
        "resource": "#94a3b8",
    }

    for t in tasks:
        lane = "Laboratory" if t["category"] == "lab" else f"Builder {t.get('builder_slot') or 1}"
        start_h = float(t["start_hour"])
        duration = float(t["duration_hours"])
        bar_color = "#ef4444" if t.get("war_conflict") else color_by_cat.get(t["category"], "#22d3ee")
        label = f"{t['target_name']} Lv{t['current_level']}→{t['target_level']}"
        hover = (
            f"<b>{label}</b><br>"
            f"Lane: {lane}<br>"
            f"Window: +{start_h:.0f}h to +{t['end_hour']:.0f}h ({duration:.0f}h)<br>"
            f"Cost: {t['cost']:,} {t['resource_type'].replace('_', ' ')}<br>"
            f"War Conflict: {'YES' if t.get('war_conflict') else 'No'}"
        )

        fig.add_trace(
            go.Bar(
                y=[lane],
                x=[duration],
                base=[start_h],
                orientation="h",
                name=label,
                text=t["target_name"],
                textposition="inside",
                hovertemplate=hover + "<extra></extra>",
                marker=dict(color=bar_color, line=dict(color="#0b0f17", width=1)),
                showlegend=False,
            )
        )

    # Overlay shaded upcoming war windows
    now = datetime.now(timezone.utc)
    for w in war_windows:
        ws = datetime.fromisoformat(w["war_start"].replace("Z", "+00:00"))
        we = datetime.fromisoformat(w["war_end"].replace("Z", "+00:00"))
        if ws.tzinfo is None:
            ws = ws.replace(tzinfo=timezone.utc)
        if we.tzinfo is None:
            we = we.replace(tzinfo=timezone.utc)
        x0 = max(0.0, (ws - now).total_seconds() / 3600.0)
        x1 = max(x0 + 1.0, (we - now).total_seconds() / 3600.0)
        fig.add_vrect(
            x0=x0,
            x1=x1,
            fillcolor="rgba(239, 68, 68, 0.16)",
            line_width=1,
            line_dash="dot",
            line_color="#f87171",
            annotation_text=w["war_label"],
            annotation_position="top left",
            annotation_font_color="#fca5a5",
        )

    fig.update_layout(
        title=title,
        barmode="overlay",
        xaxis_title="Hours from Now",
        yaxis_title="Slot",
        template="plotly_dark",
        paper_bgcolor="#131a26",
        plot_bgcolor="#0b0f17",
        height=340,
        margin=dict(l=20, r=20, t=48, b=36),
    )
    st.plotly_chart(fig, width="stretch")
