"""scripts/04_export_charts.py: figures from the results JSON alone."""

import copy
import importlib.util
import json
from pathlib import Path
import struct
import subprocess
import sys

import pytest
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


def test_corridor_shows_rejected_sites_with_their_reason(data):
    fig = charts.build_figure("corridor", data)
    labels = [t.get_text() for t in texts(fig)]
    plt.close(fig)
    assert "Rejected in audit: monorail pillar in the median" in labels
    assert not any("SYNTHETIC:" in t for t in labels)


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
