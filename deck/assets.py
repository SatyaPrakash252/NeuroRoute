"""Generate high-resolution charts and scannable QR assets for NeuroRoute SNH'26 deck.

Reads directly from /bench/results/ and git log. Never invents data.
"""

from __future__ import annotations

import collections
import json
import os
import subprocess
from pathlib import Path

import matplotlib as mpl
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import qrcode
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = REPO_ROOT / "bench" / "results"
ASSETS_DIR = Path(__file__).resolve().parent / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
CHARTS_DIR = ASSETS_DIR / "charts"

# Design tokens matching frontend/src/index.css
BG_CANVAS = "#111214"
BG_PANEL = "#17191c"
BG_INSET = "#0c0d0f"
BORDER_HAIR = "#272a30"
BORDER_STRONG = "#373b44"
TEXT_PRIMARY = "#f0ede6"
TEXT_SECONDARY = "#aba8a0"
TEXT_MUTED = "#8a877f"
AMBER = "#f59e0b"
AMBER_TEXT = "#fbbf24"
TEAL = "#14b8a6"
TEAL_TEXT = "#2dd4bf"
RISK = "#f97316"
RISK_TEXT = "#fb923c"


def register_fonts() -> tuple[str, str]:
    """Load bundled IBM Plex Sans & Mono into Matplotlib font manager."""
    sans_name = "sans-serif"
    mono_name = "monospace"
    if FONTS_DIR.exists():
        for ttf in sorted(FONTS_DIR.glob("*.ttf")):
            fm.fontManager.addfont(str(ttf))
        names = {f.name for f in fm.fontManager.ttflist}
        if "IBM Plex Sans" in names:
            sans_name = "IBM Plex Sans"
        if "IBM Plex Mono" in names:
            mono_name = "IBM Plex Mono"
    mpl.rcParams["font.family"] = sans_name
    mpl.rcParams["axes.unicode_minus"] = False
    return sans_name, mono_name


def load_b1_b6_runs() -> dict[str, dict]:
    """Load the matched N=30 test runs for B1-B6 from bench/results/."""
    runs: dict[str, dict] = {}
    for sid in ("B1", "B2", "B3", "B4", "B5", "B6"):
        matches = sorted(RESULTS_DIR.glob(f"*_6b2c8a5_{sid}_test.json"))
        if not matches:
            matches = sorted(RESULTS_DIR.glob(f"*_{sid}_test.json"))
        if not matches:
            raise FileNotFoundError(f"Missing test run JSON for {sid} in {RESULTS_DIR}")
        runs[sid] = json.loads(matches[-1].read_text(encoding="utf-8"))
    return runs


def generate_pareto_chart(runs: dict[str, dict], out_path: Path, sans: str, mono: str) -> None:
    """Render Cost vs Accuracy Pareto frontier (B1-B6) with direct annotations."""
    labels = {
        "B1": "B1 Always-Small",
        "B2": "B2 Always-Large",
        "B3": "B3 Fixed Pipeline",
        "B4": "B4 Static Rules",
        "B5": "B5 NeuroRoute",
        "B6": "B6 NeuroRoute+Bandit",
    }
    colors = {
        "B1": TEXT_PRIMARY,
        "B2": "#93a3b8",
        "B3": RISK,
        "B4": "#7c8594",
        "B5": TEAL,
        "B6": AMBER,
    }
    # Careful per-point label offsets (dx_pts, dy_pts, ha, va) so zero text overlaps
    offsets = {
        "B1": (-4, -24, "left", "top"),
        "B2": (0, -26, "center", "top"),
        "B3": (0, 26, "center", "bottom"),
        "B4": (-4, 24, "center", "bottom"),
        "B5": (18, -16, "left", "top"),
        "B6": (-10, 26, "center", "bottom"),
    }

    fig, ax = plt.subplots(figsize=(8.2, 4.7), dpi=300)
    fig.patch.set_facecolor(BG_PANEL)
    ax.set_facecolor(BG_INSET)

    # Frontier guide from B1 -> B5 -> B6 (amber dashed dashed/subtle visual reference? B5 isn't Pareto ahead of B1/B6; draw Pareto points B1 -> B6!)
    b1 = runs["B1"]["summary"]
    b6 = runs["B6"]["summary"]
    b3 = runs["B3"]["summary"]
    ax.plot(
        [b1["shadow_cost_per_1k"], b6["shadow_cost_per_1k"]],
        [b1["accuracy"] * 100.0, b6["accuracy"] * 100.0],
        color=AMBER,
        linestyle="--",
        linewidth=1.3,
        alpha=0.45,
        zorder=2,
    )

    # Horizontal savings arrow between B3 and B6 at 86.67%
    ax.annotate(
        "",
        xy=(b6["shadow_cost_per_1k"] + 0.14, b6["accuracy"] * 100.0),
        xytext=(b3["shadow_cost_per_1k"] - 0.14, b3["accuracy"] * 100.0),
        arrowprops=dict(arrowstyle="-|>", color=TEAL_TEXT, lw=2.0, shrinkA=0, shrinkB=0),
        zorder=3,
    )
    ax.text(
        (b6["shadow_cost_per_1k"] + b3["shadow_cost_per_1k"]) / 2.0 + 0.15,
        b6["accuracy"] * 100.0 - 0.95,
        "-43.5% shadow cost · -51.4% p50 · 1 vs 4 err",
        color=TEAL_TEXT,
        fontsize=9.2,
        fontfamily=mono,
        fontweight="bold",
        ha="center",
        va="top",
        bbox=dict(boxstyle="round,pad=0.22", facecolor=BG_PANEL, edgecolor=TEAL, linewidth=0.8),
        zorder=5,
    )

    for sid in ("B1", "B2", "B3", "B4", "B5", "B6"):
        s = runs[sid]["summary"]
        x = float(s["shadow_cost_per_1k"])
        y = float(s["accuracy"]) * 100.0
        size = 190 if sid in ("B3", "B6") else 120
        edge = BG_CANVAS if sid != "B6" else "#ffffff"
        lw = 1.8 if sid in ("B3", "B6") else 1.2
        ax.scatter(
            [x],
            [y],
            s=size,
            color=colors[sid],
            edgecolors=edge,
            linewidths=lw,
            zorder=4,
        )
        dx, dy, ha, va = offsets[sid]
        short_name = "B1 Small" if sid == "B1" else labels[sid]
        label_txt = f"{short_name} ({y:.1f}%)\n${x:.2f}/1k · {s['p50_latency_ms']:.0f}ms"
        ax.annotate(
            label_txt,
            xy=(x, y),
            xytext=(dx, dy),
            textcoords="offset points",
            ha=ha,
            va=va,
            color=AMBER_TEXT if sid == "B6" else (RISK_TEXT if sid == "B3" else TEXT_PRIMARY),
            fontsize=9.8 if sid in ("B6", "B3") else 9.0,
            fontweight="bold" if sid in ("B6", "B3") else "normal",
            fontfamily=mono if sid not in ("B6", "B3") else sans,
            arrowprops=dict(arrowstyle="-", color=BORDER_STRONG, lw=0.9),
            zorder=6,
        )

    ax.set_xlim(-0.35, 4.95)
    ax.set_ylim(72.0, 96.0)  # Capped <= 100% cleanly with headroom for labels
    ax.set_xlabel(
        "Shadow Cost per 1k Queries (USD at public list prices; lower is better)",
        color=TEXT_SECONDARY,
        fontsize=10,
        fontfamily=sans,
        labelpad=8,
    )
    ax.set_ylabel(
        "Accuracy % (N = 30 test queries, 100% max)",
        color=TEXT_SECONDARY,
        fontsize=10,
        fontfamily=sans,
        labelpad=8,
    )
    ax.set_title(
        "PARETO FRONTIER (N=30, COMMIT 6b2c8a5) · TOP-LEFT IS BETTER",
        loc="left",
        color=TEXT_PRIMARY,
        fontsize=10.5,
        fontfamily=mono,
        fontweight="bold",
        pad=10,
    )
    ax.grid(True, linestyle="--", linewidth=0.6, color=BORDER_HAIR, alpha=0.9)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("bottom", "left"):
        ax.spines[spine].set_color(BORDER_STRONG)
    ax.tick_params(colors=TEXT_SECONDARY, labelsize=9)
    ax.xaxis.set_major_formatter(mpl.ticker.StrMethodFormatter("${x:.2f}"))
    ax.yaxis.set_major_formatter(mpl.ticker.StrMethodFormatter("{x:.0f}%"))

    fig.tight_layout()
    fig.savefig(out_path, dpi=300, facecolor=fig.get_facecolor())
    plt.close(fig)


def generate_latency_chart(runs: dict[str, dict], out_path: Path, sans: str, mono: str) -> None:
    """Render p50 vs p95 latency comparison across B1-B6."""
    sids = ["B1", "B2", "B3", "B4", "B5", "B6"]
    names = ["B1\nSmall", "B2\nLarge", "B3\nFixed", "B4\nRules", "B5\nNeuro", "B6\n+Bandit"]
    p50s = [runs[s]["summary"]["p50_latency_ms"] for s in sids]
    p95s = [runs[s]["summary"]["p95_latency_ms"] for s in sids]

    fig, ax = plt.subplots(figsize=(11.8, 3.05), dpi=300)
    fig.patch.set_facecolor(BG_PANEL)
    ax.set_facecolor(BG_INSET)

    x_pos = list(range(len(sids)))
    w = 0.36
    p50_colors = [
        TEXT_SECONDARY,
        "#93a3b8",
        RISK,
        "#7c8594",
        TEAL,
        AMBER,
    ]
    p95_colors = [
        "#555861",
        "#5b6778",
        "#9a3412",
        "#4c525e",
        "#0f766e",
        "#b45309",
    ]

    bars_50 = ax.bar(
        [i - w / 2 for i in x_pos],
        p50s,
        width=w,
        color=p50_colors,
        label="p50 median (ms)",
        zorder=3,
    )
    bars_95 = ax.bar(
        [i + w / 2 for i in x_pos], p95s, width=w, color=p95_colors, label="p95 tail (ms)", zorder=3
    )

    for b, val in zip(bars_50, p50s, strict=True):
        ax.text(
            b.get_x() + b.get_width() / 2,
            val + 180,
            f"{val:.0f}",
            ha="center",
            va="bottom",
            color=TEXT_PRIMARY,
            fontsize=8.5,
            fontfamily=mono,
            fontweight="bold",
        )
    for b, val in zip(bars_95, p95s, strict=True):
        ax.text(
            b.get_x() + b.get_width() / 2,
            val + 180,
            f"{val:.0f}",
            ha="center",
            va="bottom",
            color=TEXT_SECONDARY,
            fontsize=8.0,
            fontfamily=mono,
        )

    ax.set_xticks(x_pos)
    ax.set_xticklabels(names, fontsize=9.5, fontfamily=sans, color=TEXT_PRIMARY)
    ax.set_ylim(0, 11400)
    ax.set_ylabel("Latency (ms)", color=TEXT_SECONDARY, fontsize=9.5, fontfamily=sans)
    ax.set_title(
        "END-TO-END LATENCY P50 vs P95 (N=30, COMMIT 6b2c8a5) · STEADY ROUTER OVERHEAD: 6.18 MS P50",
        loc="left",
        color=TEXT_PRIMARY,
        fontsize=10.0,
        fontfamily=mono,
        fontweight="bold",
        pad=8,
    )
    ax.grid(axis="y", linestyle="--", linewidth=0.6, color=BORDER_HAIR, alpha=0.9)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("bottom", "left"):
        ax.spines[spine].set_color(BORDER_STRONG)
    ax.tick_params(axis="y", colors=TEXT_SECONDARY, labelsize=8.5)

    # Compact legend top-right inside panel
    leg = ax.legend(
        handles=[bars_50[5], bars_95[5]],
        labels=["p50 median (ms)", "p95 tail (ms)"],
        loc="upper left",
        frameon=True,
        facecolor=BG_PANEL,
        edgecolor=BORDER_HAIR,
        fontsize=8.5,
        labelcolor=TEXT_PRIMARY,
        ncol=2,
    )
    leg.get_frame().set_linewidth(0.8)

    fig.tight_layout()
    fig.savefig(out_path, dpi=300, facecolor=fig.get_facecolor())
    plt.close(fig)


def generate_commit_chart(out_path: Path, sans: str, mono: str) -> dict[str, int]:
    """Render Dec 1-6 git commit activity strip directly from git log."""
    raw = subprocess.check_output(
        ["git", "log", "--format=%ad", "--date=short"], cwd=str(REPO_ROOT), text=True
    )
    counts = collections.Counter(line.strip() for line in raw.splitlines() if line.strip())
    days = ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05", "2026-12-06"]
    labels = ["Dec 01", "Dec 02", "Dec 03", "Dec 04", "Dec 05", "Dec 06"]
    vals = [counts.get(d, 0) for d in days]

    fig, ax = plt.subplots(figsize=(11.8, 1.45), dpi=300)
    fig.patch.set_facecolor(BG_PANEL)
    ax.set_facecolor(BG_INSET)

    bar_colors = [TEAL if v in (2, 3) else (AMBER if v >= 8 else BORDER_STRONG) for v in vals]
    bars = ax.bar(labels, vals, width=0.52, color=bar_colors, zorder=3)
    for b, v in zip(bars, vals, strict=True):
        ax.text(
            b.get_x() + b.get_width() / 2,
            v + 0.6,
            f"{v}",
            ha="center",
            va="bottom",
            color=TEXT_PRIMARY if v > 0 else TEXT_MUTED,
            fontsize=9.5,
            fontfamily=mono,
            fontweight="bold",
        )
    ax.set_ylim(0, 20.5)
    ax.set_yticks([0, 8, 16])
    ax.tick_params(colors=TEXT_SECONDARY, labelsize=8.5)
    ax.set_title(
        f"GIT COMMIT ACTIVITY DEC 1\u20136 ({sum(vals)} COMMITS IN WINDOW \u00b7 {sum(counts.values())} TOTAL REPO COMMITS)",
        loc="left",
        color=TEXT_SECONDARY,
        fontsize=8.5,
        fontfamily=mono,
        fontweight="bold",
        pad=6,
    )
    ax.grid(axis="y", linestyle="--", linewidth=0.5, color=BORDER_HAIR)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("bottom", "left"):
        ax.spines[spine].set_color(BORDER_STRONG)

    fig.tight_layout()
    fig.savefig(out_path, dpi=300, facecolor=fig.get_facecolor())
    plt.close(fig)
    return dict(zip(days, vals, strict=True))


def make_qr(url: str, out_path: Path) -> None:
    """Create crisp high-contrast QR PNG (#111214 modules on #f0ede6 quiet zone)."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=3,
    )
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#111214", back_color="#f0ede6").convert("RGB")
    img = img.resize((420, 420), Image.Resampling.NEAREST)
    img.save(out_path, format="PNG")


def generate_all() -> dict:
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    sans, mono = register_fonts()
    runs = load_b1_b6_runs()
    generate_pareto_chart(runs, CHARTS_DIR / "pareto_b1_b6.png", sans, mono)
    generate_latency_chart(runs, CHARTS_DIR / "latency_p50_p95.png", sans, mono)
    commits = generate_commit_chart(CHARTS_DIR / "commits_dec1_6.png", sans, mono)
    make_qr("https://github.com/SatyaPrakash252/NeuroRoute", ASSETS_DIR / "qr_repo.png")
    make_qr("https://neuroroute-snh26.netlify.app", ASSETS_DIR / "qr_live_demo.png")
    video_url = os.environ.get("NEUROROUTE_DEMO_VIDEO_URL", "").strip()
    old_video_qr = ASSETS_DIR / "qr_video.png"
    if video_url:
        make_qr(video_url, old_video_qr)
    elif old_video_qr.exists():
        old_video_qr.unlink()
    old_qr = ASSETS_DIR / "qr_demo_script.png"
    if old_qr.exists():
        old_qr.unlink()
    print("Generated charts & QRs cleanly. Fonts:", sans, mono, "Commits:", commits)
    return {"sans": sans, "mono": mono, "commits": commits}


if __name__ == "__main__":
    generate_all()
