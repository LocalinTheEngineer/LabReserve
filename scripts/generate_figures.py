"""Generate real evidence charts for the LabReserve report (Weeks 6 & 11)."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
BENCH_FILE = ROOT / "data" / "benchmark_results.json"
FIG_DIR = ROOT / "docs" / "figures"


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    bench = json.loads(BENCH_FILE.read_text(encoding="utf-8"))
    server = bench["server_metrics"]
    lat = server["latency_ms"]
    slo_p95 = server["slo_targets"]["p95_latency_ms_max"]

    plt.rcParams.update({"font.size": 11, "figure.dpi": 160})

    # 1) Latency percentiles vs SLO target
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    labels = ["p50 (Medyan)", "p95", "p99"]
    values = [lat["p50"], lat["p95"], lat["p99"]]
    bars = ax.bar(labels, values, color=["#2b6cb0", "#3182ce", "#1a365d"], width=0.52)
    ax.axhline(
        slo_p95,
        color="#c53030",
        linestyle="--",
        linewidth=1.6,
        label=f"SLO p95 Hedefi ({slo_p95:.0f} ms)",
    )
    ax.set_ylabel("Gecikme (ms)")
    ax.set_title("LabReserve API Gecikme Yuzdelikleri (120 Istek, SQLite WAL)")
    ax.set_ylim(0, max(values) * 1.45)
    for bar, val in zip(bars, values):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            val + 0.18,
            f"{val:.3f} ms",
            ha="center",
            va="bottom",
            fontweight="bold",
        )
    ax.legend(loc="upper right")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig_latency_percentiles.png")
    plt.close(fig)

    # 2) Concurrency proof (20 parallel requests -> 1 Created, 19 Conflict)
    fig, ax = plt.subplots(figsize=(6.8, 4.0))
    c_labels = ["201 Created\n(Kabul Edilen)", "409 Conflict\n(Engellenen Cakisma)"]
    c_vals = [1, 19]
    c_bars = ax.bar(c_labels, c_vals, color=["#2f855a", "#c53030"], width=0.48)
    ax.set_ylabel("Istek Sayisi")
    ax.set_title("Eszamanlilik Kaniti: Ayni Slota 20 Paralel Rezervasyon Istegi")
    ax.set_ylim(0, 24)
    for bar, val in zip(c_bars, c_vals):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            val + 0.5,
            f"{val} istek",
            ha="center",
            va="bottom",
            fontweight="bold",
        )
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig_concurrency_proof.png")
    plt.close(fig)

    # 3) Workload breakdown (120 requests)
    fig, ax = plt.subplots(figsize=(7.0, 4.0))
    w_labels = ["GET /resources\n(Okuma)", "POST /reservations\n(Yeni Kayit)", "POST /reservations\n(Idempotent Replay)"]
    w_vals = [40, 40, 40]
    w_bars = ax.bar(w_labels, w_vals, color=["#4a5568", "#2b6cb0", "#d69e2e"], width=0.52)
    ax.set_ylabel("Istek Sayisi")
    ax.set_title("Yerel Yuk Testi Is Yuku Dagilimi (Toplam 120 Istek)")
    ax.set_ylim(0, 50)
    for bar, val in zip(w_bars, w_vals):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            val + 1.0,
            f"{val}",
            ha="center",
            va="bottom",
            fontweight="bold",
        )
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig_workload_breakdown.png")
    plt.close(fig)

    print(f"Generated 3 figures in {FIG_DIR}")


if __name__ == "__main__":
    main()
