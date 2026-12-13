"""Turn the results JSON into the video's figures and the Gate 2 headline sheet.

    python scripts/04_export_charts.py              # web/data/wasl_results.json -> docs/figures
    python scripts/04_export_charts.py --in web/data/wasl_results_synthetic.json --out tmp/figs

Reads ONLY the results JSON (Contract B, docs/DATA_CONTRACTS.md). It never imports
the engine or routes anything, so it runs in seconds: every number on a figure is
one the JSON already holds.

It also writes HEADLINE.md next to the figures: one table with every number the
team freezes at Gate 2, then the assumptions and known limitations. It is generated
from the same JSON: never edit it by hand, re-run the script.

Each figure is written as a 1920x1080 PNG (for the video) and an SVG (for editing).
They are made to be read at a glance on screen:
  - fonts 18 pt and up, titles 28 pt, white background, no gridlines;
  - titles are sentence-case takeaways ("WASL unlocks 20% more riders ..."), computed
    from the data, so they can't go stale;
  - one color per meaning, the same in every figure (WASL, NAIVE, REJECTED below),
    and never color alone: every series also has a label, a line style or a hatch;
  - a synthetic run (meta.synthetic) gets a big "SYNTHETIC TEST CITY" watermark on
    every figure, so test numbers can't slip into the video;
  - a missing number (null in the JSON) is skipped or shown as "n/a", never a crash.
"""

import argparse
from itertools import combinations
import json
from pathlib import Path
import sys
import time

import matplotlib
matplotlib.use("Agg")                     # files only, no window (works on servers too)
import matplotlib.pyplot as plt           # noqa: E402

REPO = Path(__file__).resolve().parents[1]
DEFAULT_IN = REPO / "web" / "data" / "wasl_results.json"
DEFAULT_OUT = REPO / "docs" / "figures"

# --- one look for every figure -------------------------------------------------------

WASL = "#0072B2"          # Okabe-Ito blue: colorblind-safe, WASL's color everywhere
WASL_LIGHT = "#A6CDE8"    # the same blue, lighter: WASL's secondary series
NAIVE = "#8C8C8C"         # mid grey: naive "rank by riders per EGP" picks
REJECTED = "#767676"      # grey italic text, never a bar: rejected or excluded sites and
                          # tiers where nothing fits (the darkest grey still clearly grey)
TODAY = "#4D4D4D"         # dark grey outline / dashes: the city today, no fixes
INK = "#222222"           # text
WATERMARK = "SYNTHETIC TEST CITY, not Narges results"
WATERMARK_COLOR = "#D55E00"   # Okabe-Ito vermilion: unmissable, still colorblind-safe

WIDTH_PX, HEIGHT_PX, DPI = 1920, 1080, 100
STYLE = {
    "figure.figsize": (WIDTH_PX / DPI, HEIGHT_PX / DPI), "figure.dpi": DPI,
    "savefig.dpi": DPI, "figure.facecolor": "white", "savefig.facecolor": "white",
    "axes.facecolor": "white", "axes.grid": False,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.edgecolor": INK, "axes.labelcolor": INK, "text.color": INK,
    "xtick.color": INK, "ytick.color": INK,
    "font.size": 20, "axes.titlesize": 24, "axes.labelsize": 22,
    "xtick.labelsize": 20, "ytick.labelsize": 20, "legend.fontsize": 20,
    "legend.frameon": False, "hatch.linewidth": 2.0,
}
TITLE_PT, SUBTITLE_PT, NOTE_PT = 28, 20, 18

# Contract B access keys, in plain words.
PERSONAS = {"std_08": "Standard\n8 AM", "std_13": "Standard\n1:30 PM",
            "fem_19": "Women\n7:30 PM", "whl_13": "Wheelchair\n1:30 PM"}


# --- small helpers -------------------------------------------------------------------

def money(egp) -> str:
    """750000 -> "750k EGP", 1500000 -> "1.5M EGP"."""
    if egp is None:
        return "n/a"
    if egp >= 1_000_000:
        return f"{egp / 1_000_000:g}M EGP"
    return f"{egp / 1000:g}k EGP"


def tier_label(egp) -> str:
    """Axis tick for a budget tier: "750k", "1.5M"."""
    return money(egp).replace(" EGP", "")


def num(x, fmt="{:,.0f}", suffix="") -> str:
    """A number for a label, or "n/a" for null."""
    return "n/a" if x is None else fmt.format(x) + suffix


def tiers(data) -> list:
    return sorted(data.get("budgets") or [], key=lambda t: t["budget_egp"])


def headline_tier(data):
    """The tier the headline numbers come from: meta.headline_budget_egp, else 750k,
    else the last tier. None if there are no tiers at all."""
    ts = tiers(data)
    want = (data.get("meta") or {}).get("headline_budget_egp", 750_000)
    return next((t for t in ts if t["budget_egp"] == want), ts[-1] if ts else None)


def is_synthetic(data) -> bool:
    return bool((data.get("meta") or {}).get("synthetic"))


def figure(data, title, subtitle="", ncols=1):
    """A blank 1920x1080 figure with its takeaway title, subtitle and, for synthetic
    data, the watermark. Every figure starts here, so none can miss the watermark."""
    fig, axes = plt.subplots(1, ncols)
    fig.subplots_adjust(left=0.08, right=0.95, top=0.80, bottom=0.14, wspace=0.3)
    fig.text(0.04, 0.95, title, fontsize=TITLE_PT, weight="bold", va="top")
    if subtitle:
        fig.text(0.04, 0.88, subtitle, fontsize=SUBTITLE_PT, color=TODAY, va="top")
    if (data.get("meta") or {}).get("reconstructed"):
        fig.text(.95, .95, "MAP RECONSTRUCTION", ha="right", va="top", color=REJECTED, fontsize=NOTE_PT)
    if is_synthetic(data):
        fig.text(0.5, 0.5, WATERMARK, fontsize=60, weight="bold", color=WATERMARK_COLOR,
                 alpha=0.28, rotation=18, ha="center", va="center", zorder=100)
    return fig, axes


def not_available(ax, why: str) -> None:
    """Fill an axes whose data is missing with a plain "n/a" note."""
    ax.set_axis_off()
    ax.text(0.5, 0.5, f"n/a: {why}", fontsize=SUBTITLE_PT, color=TODAY,
            ha="center", va="center", transform=ax.transAxes)


def label_bars(ax, bars, values, fmt="{:,.0f}", suffix="", pad=0.01) -> None:
    """Write each bar's value above it ("n/a" for null, which has no bar)."""
    top = ax.get_ylim()[1]
    for bar, v in zip(bars, values):
        y = 0 if v is None else v
        ax.text(bar.get_x() + bar.get_width() / 2, y + pad * top, num(v, fmt, suffix),
                ha="center", va="bottom", fontsize=NOTE_PT)


# --- 1. budget curve -----------------------------------------------------------------

def budget_curve(data):
    ts, head = tiers(data), headline_tier(data)
    vs = head and head.get("vs_naive_pct")
    if vs is None or head is None:
        title = "Unlocked riders by budget: WASL vs naive ranking"
    elif vs > 0:
        title = (f"WASL unlocks {vs:.0f}% more riders than naive ranking at "
                 f"{money(head['budget_egp'])}")
    elif vs == 0:
        title = f"WASL matches naive ranking at {money(head['budget_egp'])}"
    else:
        title = (f"WASL trades {-vs:.0f}% of naive ranking's riders for equity and safety "
                 f"at {money(head['budget_egp'])}")
    fig, ax = figure(data, title, "Each point: the bundle each method picks within that "
                                  "budget. Unlocked riders: new daily monorail riders.")
    if not ts:
        not_available(ax, "no budget tiers in this run")
        return fig

    x = [t["budget_egp"] / 1000 for t in ts]
    nan = float("nan")              # a null rider count leaves a gap in the line
    wasl = [nan if t.get("wasl_unlocked_riders") is None else t["wasl_unlocked_riders"]
            for t in ts]
    naive = [nan if t.get("naive_unlocked_riders") is None else t["naive_unlocked_riders"]
             for t in ts]
    ax.plot(x, naive, color=NAIVE, lw=4, ls="--", marker="s", ms=13, zorder=2)
    ax.plot(x, wasl, color=WASL, lw=5, marker="o", ms=14, zorder=3)
    # Direct labels at the right end instead of a legend: nothing to look up.
    # Nudged up and down so they stay apart when the two lines meet.
    ax.annotate("WASL", (x[-1], wasl[-1]), xytext=(14, 8), textcoords="offset points",
                color=WASL, weight="bold", va="bottom")
    ax.annotate("Naive ranking", (x[-1], naive[-1]), xytext=(14, -8),
                textcoords="offset points", color=NAIVE, weight="bold", va="top")
    ax.set_xticks(x, [tier_label(t["budget_egp"]) for t in ts])
    ax.set_xlabel("Budget (EGP)")
    ax.set_ylabel("Unlocked riders")
    ax.set_xlim(0, x[-1] * 1.15)
    ax.set_ylim(0, max([v for v in wasl + naive if v == v] + [1]) * 1.25)

    knee = data.get("pareto_knee")
    if knee:
        kx = knee["budget_egp"] / 1000
        ky = next((w for t, w in zip(ts, wasl) if t["budget_egp"] == knee["budget_egp"]), nan)
        ax.plot([kx], [ky], marker="o", ms=34, mfc="none", mec=INK, mew=3, zorder=4)
        ax.annotate(f"Diminishing returns after {money(knee['budget_egp'])}\n"
                    f"(+{num(knee['marginal_before'])} riders per extra 100k, "
                    f"then +{num(knee['marginal_after'])})",
                    xy=(kx, ky), xytext=(kx + 0.12 * x[-1], ky * 0.45),
                    fontsize=NOTE_PT, arrowprops=dict(arrowstyle="->", color=INK, lw=2))
    return fig


# --- 2. synergy trio -----------------------------------------------------------------

def synergy_trio(data):
    trio = data.get("synergy_trio") or {}
    ids, subsets = trio.get("ids") or [], trio.get("subsets") or {}
    bonus = trio.get("synergy")
    if bonus is None or not ids:
        title = "Synergy of the headline trio"
    elif bonus > 0:
        title = f"Together, the three fixes unlock {bonus:.0f} more riders than they do alone"
    else:
        title = "The three fixes add up, with no synergy bonus"
    fig, ax = figure(data, title, "Unlocked riders for every on/off combination of the "
                                  "headline bundle's three fixes")
    if not ids or not subsets:
        not_available(ax, "no synergy trio in this run")
        return fig

    category = {c["id"]: c.get("category", "") for c in data.get("candidates") or []}
    # none, the singles, the pairs, then all of them: keys are "+"-joined in ids order.
    combos = [c for k in range(len(ids) + 1) for c in combinations(ids, k)]
    names, values = [], []
    for c in combos:
        values.append(subsets.get("+".join(c) if c else "none"))
        if not c:
            names.append("No fixes")
        elif len(c) == 1:
            names.append(f"{c[0]}\n{category.get(c[0], '')}")
        elif len(c) == len(ids):
            names.append("All three")
        else:
            names.append(" +\n".join(c))
    heights = [0 if v is None else v for v in values]
    colors = [WASL if len(c) == len(ids) else WASL_LIGHT for c in combos]
    bars = ax.bar(range(len(combos)), heights, color=colors, edgecolor=WASL, lw=2, width=0.7)
    ax.set_xticks(range(len(combos)), names, fontsize=18)
    ax.set_ylabel("Unlocked riders")
    ax.set_ylim(0, max(heights + [trio.get("sum_of_standalones") or 0, 1]) * 1.3)
    label_bars(ax, bars, values)

    alone = trio.get("sum_of_standalones")
    if alone is not None:
        ax.axhline(alone, color=TODAY, ls="--", lw=3)
        # Between the two neighbouring bars that are lowest, so it covers no bar or label.
        gap = min(range(len(heights) - 1), key=lambda i: max(heights[i:i + 2]))
        ax.text(gap + 0.5, alone, f"Sum of the three alone: {alone:,.0f}",
                ha="center", va="bottom", fontsize=NOTE_PT, color=TODAY,
                bbox=dict(facecolor="white", edgecolor="none", pad=2))
    joint = values[-1]
    if bonus is not None and alone is not None and joint is not None:
        xb = len(combos) - 1 + 0.45
        ax.annotate("", xy=(xb, joint), xytext=(xb, alone),
                    arrowprops=dict(arrowstyle="<->", color=INK, lw=2.5))
        ax.text(xb + 0.08, (joint + alone) / 2, f"{bonus:+,.0f}\nsynergy\nbonus",
                va="center", fontsize=NOTE_PT, weight="bold")
        ax.set_xlim(-0.6, len(combos) + 0.3)
    return fig


# --- 3. corridor ---------------------------------------------------------------------

def short_reason(note: str, width: int = 60) -> str:
    """"SYNTHETIC: rejected, monorail pillar in the median." -> "monorail pillar in
    the median": the audit's reason without its tags, cut to fit one line."""
    text = (note or "").strip()
    for tag in ("SYNTHETIC:", "rejected,", "rejected:", "excluded:"):
        if text.lower().startswith(tag.lower()):
            text = text[len(tag):].strip()
    text = text.rstrip(".")
    return text if len(text) <= width else text[:width - 1].rstrip() + "…"


def corridor(data):
    rows = data.get("corridor_ranking") or []
    ranked = [r for r in rows if r.get("bundle_rank") is not None]
    winner = next((r for r in ranked if r["bundle_rank"] == 1), None)
    # One measure for the whole chart, so every bar is in the same units: the headline
    # bundle's score with the site swapped in, or (if no site has one) riders alone.
    use_swap = any(r.get("swap_J") is not None for r in rows)
    key = "swap_J" if use_swap else "standalone_riders"
    head = headline_tier(data)
    if winner:
        title = f"{winner['id']} is the best of {len(ranked)} audited sites"
    else:
        title = "Crossing sites on the corridor"
    rejected = sum(1 for r in rows if not r.get("audit_pass"))
    sub = (f"Score (J) of the {money(head and head['budget_egp'])} bundle with each "
           f"crossing swapped in" if use_swap else "Riders each crossing unlocks on its own")
    if rejected:
        sub += f"; {rejected} more rejected by the site audit"
    fig, ax = figure(data, title, sub)
    if not rows:
        not_available(ax, "no crossing sites in this run")
        return fig
    fig.subplots_adjust(left=0.10)

    top = max([r[key] for r in rows if r.get(key) is not None] + [1])
    for y, r in enumerate(rows):
        value = r.get(key)
        if not r.get("audit_pass") or r.get("note", "").startswith("excluded"):
            # No score, so no bar: anything along the score axis would read as a value.
            # Just the reason, in grey, from x = 0.
            word = "Rejected in audit" if not r.get("audit_pass") else "Excluded"
            ax.text(0, y, f"  {word}: {short_reason(r.get('note'))}", va="center",
                    fontsize=NOTE_PT, color=REJECTED, style="italic")
        elif value is None:
            ax.text(top * 0.02, y, f"n/a: {r.get('note') or 'no score'}", va="center",
                    fontsize=NOTE_PT, color=TODAY)
        else:
            best = r is winner
            ax.barh(y, value, color=WASL if best else WASL_LIGHT, edgecolor=WASL, lw=2,
                    height=0.7)
            ax.text(value + top * 0.01, y, f"{value:,.0f}" + ("   WASL's pick" if best else ""),
                    va="center", fontsize=NOTE_PT, weight="bold" if best else "normal")
    ax.set_yticks(range(len(rows)), [r["id"] for r in rows])
    # Best at the top. Set by hand: rows without a bar get no automatic padding.
    ax.set_ylim(len(rows) - 0.5, -0.5)
    ax.set_xlim(0, top * 1.3)
    ax.set_xlabel("Bundle score J (riders + equity + safety)" if use_swap
                  else "Unlocked riders")
    return fig


# --- 4. access by persona ------------------------------------------------------------

def access_by_persona(data):
    head = headline_tier(data)
    base = (data.get("baseline") or {}).get("access_15m_pct") or {}
    wasl = (head or {}).get("access_15m_pct") or {}
    gains = {k: wasl[k] - base[k] for k in PERSONAS
             if wasl.get(k) is not None and base.get(k) is not None}
    if head and gains and all(g > 0 for g in gains.values()) and len(gains) == len(PERSONAS):
        title = (f"At {money(head['budget_egp'])}, WASL raises 15-minute station access "
                 f"for every group")
    elif head and gains and max(gains.values()) > 0:
        k = max(gains, key=gains.get)
        title = (f"At {money(head['budget_egp'])}, WASL lifts 15-minute access most for "
                 f"{PERSONAS[k].replace(chr(10), ' ')} (+{gains[k]:.0f} points)")
    else:
        title = "15-minute station access by group"
    fig, ax = figure(data, title, "Share of commuters whose perceived walk to the station "
                                  "is 15 minutes or less")
    if not head or not (base or wasl):
        not_available(ax, "no access numbers in this run")
        return fig

    keys = list(PERSONAS)
    xs = range(len(keys))
    w = 0.38
    before = [base.get(k) for k in keys]
    after = [wasl.get(k) for k in keys]
    ax.set_ylim(0, 110)
    b1 = ax.bar([x - w / 2 for x in xs], [v or 0 for v in before], w, color="white",
                edgecolor=TODAY, hatch="//", lw=2, label="Today (no fixes)")
    b2 = ax.bar([x + w / 2 for x in xs], [v or 0 for v in after], w, color=WASL,
                edgecolor=WASL, lw=2, label=f"With WASL ({money(head['budget_egp'])})")
    label_bars(ax, b1, before, "{:.0f}", "%")
    label_bars(ax, b2, after, "{:.0f}", "%")
    ax.set_xticks(list(xs), [PERSONAS[k] for k in keys])
    ax.set_ylabel("Within 15 minutes (%)")
    ax.legend(loc="upper left", ncols=2)
    return fig


# --- 5. robustness -------------------------------------------------------------------

def robustness(data):
    rob = data.get("robustness") or {}
    demand = (rob.get("demand_retention") or {}).get("tiers") or {}
    cost = (rob.get("cost_retention") or {}).get("tiers") or {}
    ts, head = tiers(data), headline_tier(data)

    def pct(block, t):
        return (block.get(str(t["budget_egp"])) or {}).get("exact_retention_pct")

    report = rob.get("demand_retention") or {}
    loss = demand.get(str(head["budget_egp"]), {}) if head else {}
    mean, tail = loss.get("mean_riders_lost"), loss.get("p95_riders_lost")
    if mean is not None and tail is not None:
        title = f"{money(head['budget_egp'])} plan loses {mean:.1f} riders per day on average"
        subtitle = f"95th percentile loss is {tail:.1f} riders versus the best evaluated alternative at this budget."
    else:
        title = "How often the same bundle still wins when the inputs move"
        subtitle = "Each bar shows the share of scenarios with the same winning plan."
    n_d = report.get("n_draws")
    n_c = (rob.get("cost_retention") or {}).get("n_draws")
    fig, ax = figure(data, title, subtitle)
    fig.subplots_adjust(bottom=0.2)
    fig.text(0.04, 0.03, f"Bars show exact matches across {num(n_d)} demand scenarios and "
                          f"{num(n_c)} separate cost draws. Inputs vary by up to 25%.",
             fontsize=NOTE_PT, color=TODAY)
    if not ts or not (demand or cost):
        not_available(ax, "no robustness results in this run")
        return fig

    w = 0.38
    ax.set_ylim(0, 118)
    # A tier where WASL picks nothing "keeps picking nothing" in every draw: 100%
    # retention that means nothing. No bars there, just a note.
    picked = [x for x, t in enumerate(ts) if t.get("wasl_selected")]
    for x, t in enumerate(ts):
        if x not in picked:
            ax.text(x, 3, "nothing\naffordable", ha="center", va="bottom", fontsize=NOTE_PT,
                    color=REJECTED, style="italic")
    d = [pct(demand, ts[x]) for x in picked]
    c = [pct(cost, ts[x]) for x in picked]
    b1 = ax.bar([x - w / 2 for x in picked], [v or 0 for v in d], w, color=WASL,
                edgecolor=WASL, lw=2, label="Demand ±25%")
    b2 = ax.bar([x + w / 2 for x in picked], [v or 0 for v in c], w, color=WASL_LIGHT,
                edgecolor=WASL, hatch="//", lw=2, label="Cost ±25%")
    label_bars(ax, b1, d, "{:.0f}", "%")
    label_bars(ax, b2, c, "{:.0f}", "%")
    ax.set_xticks(range(len(ts)), [tier_label(t["budget_egp"]) for t in ts])
    ax.set_xlim(-0.6, len(ts) - 0.4)
    ax.set_xlabel("Budget (EGP)")
    ax.set_ylabel("Same bundle wins (%)")
    ax.legend(loc="upper left", ncols=2)
    return fig


# --- 6. cost effectiveness -----------------------------------------------------------

def _range_err(value, band):
    """Error bar lengths [[below], [above]] from a {"p5", "p95"} band; None (no
    whisker at all) when the band is missing."""
    if value is None or not band or None in band.values():
        return None
    return [[max(value - band["p5"], 0)], [max(band["p95"] - value, 0)]]


def cost_effectiveness(data):
    head = headline_tier(data) or {}
    metrics = {s: head.get(f"{s}_metrics") or {} for s in ("wasl", "naive")}
    ranges = head.get("metric_ranges") or {}
    w_rider = metrics["wasl"].get("egp_per_rider")
    n_rider = metrics["naive"].get("egp_per_rider")
    if head and w_rider is not None and n_rider is not None:
        title = (f"At {money(head['budget_egp'])}, WASL costs {w_rider:,.0f} EGP per rider "
                 f"vs {n_rider:,.0f} for naive ranking")
    else:
        title = "Cost per rider and payback: WASL vs naive ranking"
    n_draws = ((data.get("robustness") or {}).get("metric_ranges") or {}).get("n_draws")
    fig, axes = figure(data, title, f"Bars: point estimate. Whiskers: 5-95% range over "
                                    f"{num(n_draws)} draws of fare, car and cost inputs",
                       ncols=2)
    fig.subplots_adjust(top=0.72)                      # room for the panel titles
    if not head:
        for ax in axes:
            not_available(ax, "no budget tiers in this run")
        return fig

    panels = (("egp_per_rider", "EGP per unlocked rider", "{:,.0f}", " EGP"),
              ("payback_months", "Discounted payback (months)", "{:.1f}", " mo"))
    for ax, (key, label, fmt, unit) in zip(axes, panels):
        ax.set_title(f"{label}, lower is better", loc="left", pad=20)
        values = [metrics[s].get(key) for s in ("wasl", "naive")]
        bands = [((ranges.get(s) or {}).get(key)) for s in ("wasl", "naive")]
        tallest = max([b["p95"] for b in bands if b and b["p95"] is not None] + [v for v in values if v] + [1])
        ax.set_ylim(0, tallest * 1.25)
        for x, (side, v, band) in enumerate(zip(("wasl", "naive"), values, bands)):
            if v is None:
                ax.text(x, tallest * 0.05, "n/a", ha="center", fontsize=NOTE_PT)
                continue
            ax.bar(x, v, 0.6, color=WASL if side == "wasl" else NAIVE,
                   hatch=None if side == "wasl" else "\\\\", edgecolor="white", lw=2,
                   yerr=_range_err(v, band), capsize=14, error_kw=dict(lw=2.5, ecolor=INK))
            ax.text(x + 0.33, v, fmt.format(v) + unit, va="center", fontsize=NOTE_PT,
                    weight="bold")
        ax.set_xticks([0, 1], ["WASL", "Naive ranking"])
        ax.set_xlim(-0.5, 1.9)
    return fig


# --- 7. jaywalks ---------------------------------------------------------------------

def jaywalk(data):
    ts, head = tiers(data), headline_tier(data)
    today = (data.get("baseline") or {}).get("jaywalks_per_trip")
    at_head = head and head.get("jaywalks_per_trip")
    if today is not None and at_head is not None and at_head < today:
        title = (f"WASL cuts jaywalks per trip from {today:.2f} to {at_head:.2f} at "
                 f"{money(head['budget_egp'])}")
    elif today is not None and at_head is not None:
        title = f"Jaywalks per trip stay at {at_head:.2f} at {money(head['budget_egp'])}"
    else:
        title = "Jaywalks per trip: today vs WASL"
    fig, ax = figure(data, title, "Arterial crossings without a signal on a car-free "
                                  "rider's trip to the station")
    if not ts:
        not_available(ax, "no budget tiers in this run")
        return fig

    values = [t.get("jaywalks_per_trip") for t in ts]
    top = max([v for v in values if v is not None] + [today or 0, 0.1])
    ax.set_ylim(0, top * 1.3)
    bars = ax.bar(range(len(ts)), [v or 0 for v in values], 0.6, color=WASL, edgecolor=WASL,
                  lw=2)
    label_bars(ax, bars, values, "{:.2f}")
    if today is not None:
        ax.axhline(today, color=TODAY, ls="--", lw=3)
        ax.text(len(ts) - 0.5, today, f"Today, no fixes: {today:.2f}", ha="right",
                va="bottom", fontsize=NOTE_PT, color=TODAY)
    ax.set_xticks(range(len(ts)), [tier_label(t["budget_egp"]) for t in ts])
    ax.set_xlabel("WASL's pick at each budget (EGP)")
    ax.set_ylabel("Jaywalks per trip")
    return fig


# Name -> builder, in the video's order. Each builder takes the JSON, returns a Figure.
FIGURES = {
    "budget_curve": budget_curve,
    "synergy_trio": synergy_trio,
    "corridor": corridor,
    "access_by_persona": access_by_persona,
    "robustness": robustness,
    "cost_effectiveness": cost_effectiveness,
    "jaywalk": jaywalk,
}


# --- HEADLINE.md: the numbers the team freezes at Gate 2 --------------------------------

def _value(x, nested=False) -> str:
    """A JSON value in plain words: {"a": 1} -> "a: 1", [[8, 0.0], [5, 0.33]] ->
    "(8, 0), (5, 0.3333)". Nested lists and dicts go in parentheses so they stay
    readable; floats get 4 significant digits."""
    if x is None:
        return "n/a"
    if isinstance(x, float):
        return f"{x:.4g}"
    if isinstance(x, dict):
        text = ", ".join(f"{k}: {_value(v, True)}" for k, v in x.items())
    elif isinstance(x, (list, tuple)):
        text = ", ".join(_value(v, True) for v in x)
    else:
        return str(x)
    return f"({text})" if nested else text


def _cell(x) -> str:
    """A value as one Markdown table cell (pipes escaped, one line)."""
    return _value(x).replace("|", "\\|").replace("\n", " ")


def _band(ranges: dict, side: str, key: str, fmt: str) -> str:
    b = (ranges.get(side) or {}).get(key)
    if not b:
        return ""
    return " to ".join(fmt.format(b[k]) if b[k] is not None else "unrecovered" for k in ("p5", "p95"))


def headline_rows(data: dict) -> list:
    """(what, value, 5-95% range) for every Gate 2 number, from the headline tier."""
    head = headline_tier(data) or {}
    base = data.get("baseline") or {}
    wm, nm = head.get("wasl_metrics") or {}, head.get("naive_metrics") or {}
    ranges = head.get("metric_ranges") or {}
    rob = data.get("robustness") or {}
    trio = data.get("synergy_trio") or {}
    knee = data.get("pareto_knee")
    demand = (rob.get("demand_retention") or {}).get("tiers", {}).get(str(head.get("budget_egp")), {})

    def pct_of(block):
        b = rob.get(block) or {}
        v = ((b.get("tiers") or {}).get(str(head.get("budget_egp"))) or {})
        return f"{num(v.get('exact_retention_pct'), '{:.1f}', '%')} of {num(b.get('n_draws'))} draws"

    def picks(side):
        ids = head.get(f"{side}_selected")
        if ids is None:
            return "n/a"
        return (", ".join(ids) or "nothing fits") + f" ({num(head.get(f'{side}_cost_egp'))} EGP)"

    vs = head.get("vs_naive_pct")
    rows = [
        ("Headline budget", num(head.get("budget_egp"), suffix=" EGP"), ""),
        ("WASL picks", picks("wasl"), ""),
        ("Naive picks (riders per EGP)", picks("naive"), ""),
        ("Unlocked riders, WASL", num(head.get("wasl_unlocked_riders"), "{:,.1f}"), ""),
        ("Unlocked riders, naive", num(head.get("naive_unlocked_riders"), "{:,.1f}"), ""),
        ("WASL vs naive", num(vs, "{:+.1f}", "%"), ""),
        ("Synergy bonus, headline bundle", num(head.get("synergy_bonus_riders"), "{:,.1f}",
                                               " riders"), ""),
        (f"Synergy bonus, trio {' + '.join(trio.get('ids') or []) or 'n/a'}",
         num(trio.get("synergy"), "{:,.1f}", " riders"), ""),
        ("Jaywalk risk cut", num(head.get("jaywalk_risk_cut_pct"), "{:.1f}", "%"), ""),
        ("Jaywalks per trip, today → WASL",
         f"{num(base.get('jaywalks_per_trip'), '{:.3f}')} → "
         f"{num(head.get('jaywalks_per_trip'), '{:.3f}')}", ""),
    ]
    before = base.get("access_15m_pct") or {}
    after = head.get("access_15m_pct") or {}
    for key, label in PERSONAS.items():
        rows.append((f"15-min access, {label.replace(chr(10), ' ')}, today → WASL",
                     f"{num(before.get(key), '{:.1f}', '%')} → "
                     f"{num(after.get(key), '{:.1f}', '%')}", ""))
    rows += [
        ("EGP per rider, WASL", num(wm.get("egp_per_rider")),
         _band(ranges, "wasl", "egp_per_rider", "{:,.0f}")),
        ("EGP per rider, naive", num(nm.get("egp_per_rider")),
         _band(ranges, "naive", "egp_per_rider", "{:,.0f}")),
        ("Discounted payback months, WASL", num(wm.get("payback_months"), "{:.1f}"),
         _band(ranges, "wasl", "payback_months", "{:.1f}")),
        ("Discounted payback months, naive", num(nm.get("payback_months"), "{:.1f}"),
         _band(ranges, "naive", "payback_months", "{:.1f}")),
        ("Cars off the road per day, WASL", num(wm.get("cars_removed_day"), "{:,.1f}"),
         _band(ranges, "wasl", "cars_removed_day", "{:,.1f}")),
        ("CO2 avoided, tonnes per year, WASL", num(wm.get("co2_tons_year"), "{:,.1f}"),
         _band(ranges, "wasl", "co2_tons_year", "{:,.1f}")),
        ("Mean daily riders lost to best evaluated plan", num(demand.get("mean_riders_lost"), "{:.2f}"), ""),
        ("95th percentile daily riders lost", num(demand.get("p95_riders_lost"), "{:.2f}"), ""),
        ("Demand retention (same bundle wins)", pct_of("demand_retention"), ""),
        ("Cost retention (same bundle wins)", pct_of("cost_retention"), ""),
        ("Pareto knee", "n/a" if not knee else
         f"{money(knee['budget_egp'])} (+{num(knee['marginal_before'], '{:,.1f}')} riders "
         f"per extra 100k EGP before it, +{num(knee['marginal_after'], '{:,.1f}')} after)", ""),
    ]
    return rows


def headline_markdown(data: dict, source: str) -> str:
    meta = data.get("meta") or {}
    assumptions = dict(data.get("assumptions") or {})
    limits = (assumptions.pop("known_limitations", None) or {}).get("value") or []
    lines = [f"<!-- Generated by scripts/04_export_charts.py from {source}. "
             f"Do not edit by hand: re-run the script. -->", ""]
    if is_synthetic(data):
        lines += [f"> **{WATERMARK}.** These numbers come from the synthetic test city. "
                  f"Do not freeze them or put them in the video.", ""]
    lines += ["# WASL headline numbers (Gate 2)", "",
              f"From `{source}`, generated {meta.get('generated_at', 'n/a')}, "
              f"{meta.get('n_buildings', 'n/a')} buildings, "
              f"{num(meta.get('total_commuters'))} commuters, search "
              f"{meta.get('search_path', 'n/a')} ({num(meta.get('n_evaluated'))} bundles scored).",
              ""]
    gaps = data.get("data_gaps") or []
    if gaps:
        lines += ["**Data gaps in this run** (it was run with `--allow-data-gaps`):", ""]
        lines += [f"- {g}" for g in gaps] + [""]
    lines += ["| Number | Value | 5-95% range |", "|---|---|---|"]
    lines += [f"| {_cell(a)} | {_cell(b)} | {_cell(c)} |" for a, b, c in headline_rows(data)]
    lines += ["", "## Known limitations", ""]
    lines += [f"- {x}" for x in limits] or ["- n/a"]
    lines += ["", "## Assumptions", "", "| Name | Value | Source |", "|---|---|---|"]
    lines += [f"| `{name}` | {_cell(a.get('value'))} | {_cell(a.get('source'))} |"
              for name, a in assumptions.items()]
    return "\n".join(lines) + "\n"


def build_figure(name: str, data: dict):
    """One figure, styled (tests use this to look inside before it's saved)."""
    with plt.rc_context(STYLE):
        return FIGURES[name](data)


def render_all(data: dict, out: Path) -> list:
    """Write every figure as PNG and SVG into out; return the paths."""
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for name in FIGURES:
        fig = build_figure(name, data)
        with plt.rc_context(STYLE):
            for ext in ("png", "svg"):
                path = out / f"{name}.{ext}"
                fig.savefig(path)        # no bbox_inches="tight": keep exactly 1920x1080
                if ext == "svg":
                    lines = path.read_text(encoding="utf-8").splitlines()
                    path.write_text("\n".join(line.rstrip() for line in lines) + "\n", encoding="utf-8")
                paths.append(path)
        plt.close(fig)
    return paths


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--in", dest="in_path", type=Path, default=DEFAULT_IN,
                    help="results JSON (default: web/data/wasl_results.json)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT,
                    help="output folder (default: docs/figures)")
    args = ap.parse_args(argv)

    start = time.perf_counter()
    data = json.loads(args.in_path.read_text(encoding="utf-8"))
    if is_synthetic(data):
        print("warning: synthetic results: every figure is stamped "
              f"\"{WATERMARK}\"")
    paths = render_all(data, args.out)
    try:
        source = args.in_path.resolve().relative_to(REPO).as_posix()
    except ValueError:                       # a file outside the repo: just its name
        source = args.in_path.name
    headline = args.out / "HEADLINE.md"
    headline.write_text(headline_markdown(data, source), encoding="utf-8")
    paths.append(headline)
    print(f"wrote {len(paths)} files to {args.out} in {time.perf_counter() - start:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
