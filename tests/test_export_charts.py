"""scripts/04_export_charts.py: figures from the results JSON alone."""

import copy
import importlib.util
import re
import json
from pathlib import Path
import struct
import subprocess
import sys

import pytest
from matplotlib.patches import Rectangle
from matplotlib.text import Text
import matplotlib.pyplot as plt

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "04_export_charts.py"
SYNTHETIC = REPO / "web" / "data" / "wasl_results_synthetic.json"

# The script's name starts with a digit, so it can't be imported the usual way.
_spec = importlib.util.spec_from_file_location("export_charts", SCRIPT)
charts = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(charts)


@pytest.fixture(scope="module")
def data():
    return json.loads(SYNTHETIC.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def out(tmp_path_factory):
    d = tmp_path_factory.mktemp("figures")
    assert charts.main(["--in", str(SYNTHETIC), "--out", str(d)]) == 0
    return d


def texts(fig) -> list:
    """Every non-empty text on a figure: titles, labels, ticks, annotations."""
    return [t for t in fig.findobj(Text) if t.get_text().strip()]


def png_size(path: Path) -> tuple:
    """(width, height) from a PNG's header (bytes 16-24 of the IHDR chunk)."""
    return struct.unpack(">II", path.read_bytes()[16:24])


def test_writes_every_figure_as_png_and_svg(out):
    assert len(charts.FIGURES) == 7
    for name in charts.FIGURES:
        for ext in ("png", "svg"):
            assert (out / f"{name}.{ext}").stat().st_size > 0, f"{name}.{ext}"
        assert png_size(out / f"{name}.png") == (1920, 1080), name
    assert (out / "HEADLINE.md").stat().st_size > 0


@pytest.mark.parametrize("synthetic", [True, False])
def test_watermark_exactly_when_synthetic(data, synthetic):
    d = copy.deepcopy(data)
    d["meta"]["synthetic"] = synthetic
    for name in charts.FIGURES:
        fig = charts.build_figure(name, d)
        stamps = [t for t in texts(fig) if t.get_text() == charts.WATERMARK]
        plt.close(fig)
        assert len(stamps) == (1 if synthetic else 0), name


def test_text_is_big_enough_for_video(data):
    for name in charts.FIGURES:
        fig = charts.build_figure(name, data)
        sizes = [t.get_fontsize() for t in texts(fig)]
        title = max(sizes)          # the takeaway title (or the watermark) is the biggest
        plt.close(fig)
        assert min(sizes) >= 18, name
        assert title >= 24, name


def test_titles_state_the_takeaway(data):
    def title(name):
        fig = charts.build_figure(name, data)
        found = [t.get_text() for t in texts(fig) if t.get_fontsize() == charts.TITLE_PT]
        plt.close(fig)
        return found[0]

    assert title("budget_curve") == "WASL unlocks 20% more riders than naive ranking at 750k EGP"
    assert title("corridor") == "X-01 is the best of 3 audited sites"
    assert title("synergy_trio") == ("Together, the three fixes unlock 52 more riders than "
                                     "they do alone")


def test_budget_curve_marks_the_knee(data):
    fig = charts.build_figure("budget_curve", data)
    labels = " ".join(t.get_text() for t in texts(fig))
    plt.close(fig)
    assert "Diminishing returns after 300k EGP" in labels


def bars(fig) -> list:
    """Every bar drawn on the figure's axes (legend swatches aren't axes patches)."""
    return [p for ax in fig.axes for p in ax.patches
            if isinstance(p, Rectangle) and p.get_width() > 0 and p.get_height() > 0]


def test_corridor_shows_rejected_sites_with_their_reason(data):
    fig = charts.build_figure("corridor", data)
    found = {t.get_text().strip(): t for t in texts(fig)}
    plt.close(fig)
    reason = found["Rejected in audit: monorail pillar in the median"]
    assert reason.get_position()[0] == 0                 # starts at x = 0
    assert reason.get_color() == charts.REJECTED
    assert not any("SYNTHETIC:" in t for t in found)


def test_rejected_and_excluded_sites_get_no_bar(data):
    d = copy.deepcopy(data)
    d["corridor_ranking"].append(dict(id="X-06", audit_pass=True, standalone_riders=None,
                                      standalone_J=None, swap_J=None, bundle_rank=None,
                                      note="excluded: no street runs along its line"))
    rows = d["corridor_ranking"]
    no_score = {y for y, r in enumerate(rows)
                if not r["audit_pass"] or r["note"].startswith("excluded")}
    assert no_score == {3, 4, 5}                 # X-04, X-05 rejected; X-06 excluded
    fig = charts.build_figure("corridor", d)
    drawn = bars(fig)
    labels = [t.get_text().strip() for t in texts(fig)]
    plt.close(fig)
    rows_with_a_bar = {round(p.get_y() + p.get_height() / 2) for p in drawn}
    assert rows_with_a_bar == {0, 1, 2}          # the three scored sites only
    assert "Excluded: no street runs along its line" in labels


@pytest.mark.parametrize("variant", ["synthetic", "degraded"])
def test_robustness_draws_no_bars_where_nothing_is_affordable(data, variant):
    # Synthetic: nothing fits at 150k. Degraded: WASL picks nothing at 750k either.
    d = data if variant == "synthetic" else degraded(data)
    empty = {x for x, t in enumerate(d["budgets"]) if not t["wasl_selected"]}
    assert empty == ({0} if variant == "synthetic" else {0, 3})
    fig = charts.build_figure("robustness", d)
    drawn = bars(fig)
    notes = [t for t in texts(fig) if t.get_text() == "nothing\naffordable"]
    plt.close(fig)
    tiers_with_bars = {round(p.get_x() + p.get_width() / 2) for p in drawn}
    assert tiers_with_bars == set(range(len(d["budgets"]))) - empty
    assert {round(t.get_position()[0]) for t in notes} == empty
    assert all(t.get_color() == charts.REJECTED for t in notes)


def degraded(data) -> dict:
    """The synthetic JSON with the gaps a real run can have: no naive riders
    (vs_naive_pct null), WASL picking nothing at the headline tier, no synergy trio,
    no knee and no metric ranges."""
    d = copy.deepcopy(data)
    for t in d["budgets"]:
        t["vs_naive_pct"] = None
        t["metric_ranges"] = None
    head = next(t for t in d["budgets"] if t["budget_egp"] == 750_000)
    head.update(wasl_selected=[], wasl_cost_egp=0, wasl_unlocked_riders=0.0,
                egp_per_rider=None, payback_months=None, jaywalks_per_trip=None,
                access_15m_pct={"std_08": None, "std_13": 40.0, "fem_19": None,
                                "whl_13": 0.0})
    head["wasl_metrics"].update(egp_per_rider=None, payback_months=None)
    del d["synergy_trio"]
    d["pareto_knee"] = None
    d["robustness"]["cost_retention"] = {}
    return d


@pytest.mark.parametrize("variant", ["degraded", "no tiers", "almost empty"])
def test_missing_numbers_dont_crash(data, variant, tmp_path):
    if variant == "degraded":
        d = degraded(data)
    elif variant == "no tiers":
        d = dict(copy.deepcopy(data), budgets=[], corridor_ranking=[])
    else:
        d = {"meta": {"synthetic": True}}
    path = tmp_path / "results.json"
    path.write_text(json.dumps(d), encoding="utf-8")
    assert charts.main(["--in", str(path), "--out", str(tmp_path / "figs")]) == 0
    assert len(list((tmp_path / "figs").glob("*.png"))) == 7
    assert (tmp_path / "figs" / "HEADLINE.md").stat().st_size > 0


def test_missing_numbers_say_n_a(data):
    d = degraded(data)
    fig = charts.build_figure("synergy_trio", d)
    assert "n/a: no synergy trio in this run" in [t.get_text() for t in texts(fig)]
    plt.close(fig)
    fig = charts.build_figure("cost_effectiveness", d)
    assert "n/a" in [t.get_text() for t in texts(fig)]
    plt.close(fig)


def test_never_imports_the_engine(tmp_path):
    # In a fresh interpreter: run main, then list which wasl modules got loaded.
    code = (
        "import importlib.util, sys\n"
        f"spec = importlib.util.spec_from_file_location('charts', r'{SCRIPT}')\n"
        "m = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(m)\n"
        f"m.main(['--in', r'{SYNTHETIC}', '--out', r'{tmp_path}'])\n"
        "print(sorted(k for k in sys.modules if k.startswith('wasl')))\n")
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                          cwd=REPO)
    assert proc.returncode == 0, proc.stderr
    loaded = proc.stdout.strip().splitlines()[-1]
    for engine in ("wasl.graph", "wasl.demand", "wasl.optimizer"):
        assert engine not in loaded


# --- HEADLINE.md ------------------------------------------------------------------------

def headline(d) -> str:
    return charts.headline_markdown(d, "web/data/wasl_results_synthetic.json")


def test_headline_says_it_is_generated(out):
    first = (out / "HEADLINE.md").read_text(encoding="utf-8").splitlines()[0]
    assert first.startswith("<!-- Generated by scripts/04_export_charts.py")
    assert "Do not edit by hand" in first


@pytest.mark.parametrize("synthetic", [True, False])
def test_headline_warns_at_the_top_exactly_when_synthetic(data, synthetic):
    d = copy.deepcopy(data)
    d["meta"]["synthetic"] = synthetic
    lines = [ln for ln in headline(d).splitlines() if ln and not ln.startswith("<!--")]
    assert lines[0].startswith(f"> **{charts.WATERMARK}") == synthetic
    assert (charts.WATERMARK in headline(d)) == synthetic


def test_headline_holds_every_gate_2_number(data):
    md = headline(data)
    for expected in (
            "| WASL picks | X-01, SH-01, M-01 (610,000 EGP) |",
            "| Unlocked riders, WASL | 259.0 |", "| Unlocked riders, naive | 216.3 |",
            "| WASL vs naive | +19.7% |",
            "| Synergy bonus, headline bundle | 51.7 riders |",
            "| Jaywalk risk cut | 100.0% |",
            "| Jaywalks per trip, today → WASL | 0.703 → 0.000 |",
            "| 15-min access, Wheelchair 1:30 PM, today → WASL | 0.0% → 18.0% |",
            "| EGP per rider, WASL | 2,355 | 2,000 to 2,682 |",
            "| Payback months, WASL | 5.4 (2.7 at the full EGP 20 ticket) | 4.1 to 7.1 |",
            "| Cars off the road per day, WASL | 108.5 | 83.3 to 133.0 |",
            "| CO2 avoided, tonnes per year, WASL | 191.8 | 119.7 to 275.7 |",
            "| Demand retention (same bundle wins) | 100.0% of 50 draws |",
            "| Cost retention (same bundle wins) | 89.3% of 1,000 draws |",
            "| Pareto knee | 300k EGP (+136.1 riders per extra 100k EGP before it, +21.3 after) |"):
        assert expected in md, expected
    for key in ("std_08", "std_13", "fem_19", "whl_13"):
        label = charts.PERSONAS[key].replace("\n", " ")
        assert f"15-min access, {label}, today → WASL" in md


def test_headline_lists_assumptions_and_known_limitations(data):
    md = headline(data)
    for sentence in data["assumptions"]["known_limitations"]["value"]:
        assert f"- {sentence}" in md
    for name in data["assumptions"]:
        if name != "known_limitations":
            assert f"| `{name}` |" in md, name
    assert "| `bands` | (8, 0), (5, 0.3333), (2, 0.6667), (0, 1) |" in md


def test_headline_table_rows_keep_their_columns(data):
    d = copy.deepcopy(data)
    d["assumptions"]["gamma_eq"]["source"] = "a | b"        # a pipe inside a cell
    for line in headline(d).splitlines():
        if line.startswith("|"):
            # Column borders: pipes not escaped with a backslash.
            assert len(re.findall(r"(?<!\\)\|", line)) == 4, line


def test_headline_with_missing_numbers(data):
    md = headline(degraded(data))
    assert "| WASL picks | nothing fits (0 EGP) |" in md
    assert "| WASL vs naive | n/a |" in md
    assert "| Pareto knee | n/a |" in md
    assert "| Synergy bonus, trio n/a | n/a |" in md
    assert "| Cost retention (same bundle wins) | n/a of n/a draws |" in md


def test_headline_lists_data_gaps(data):
    d = dict(copy.deepcopy(data), data_gaps=["crossing X-09: no street runs along its line"])
    assert "- crossing X-09: no street runs along its line" in headline(d)
    assert "Data gaps" not in headline(data)
