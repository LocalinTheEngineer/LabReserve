"""Generate architecture, state machine, and retry/resource evidence PNG diagrams."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.patches as patches
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
FIG_DIR = ROOT / "docs" / "figures"
RETRY_FILE = ROOT / "data" / "retry_comparison.json"
RESOURCE_FILE = ROOT / "data" / "resource_comparison.json"


def _draw_box(ax, x, y, w, h, text, facecolor="#EBF8FF", edgecolor="#2B6CB0", fontsize=9.5, bold=False):
    rect = patches.FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.02,rounding_size=0.03",
        linewidth=1.6,
        edgecolor=edgecolor,
        facecolor=facecolor,
    )
    ax.add_patch(rect)
    ax.text(
        x + w / 2,
        y + h / 2,
        text,
        ha="center",
        va="center",
        fontsize=fontsize,
        fontweight="bold" if bold else "normal",
        color="#1A202C",
    )


def _arrow(ax, x1, y1, x2, y2, label: str = ""):
    ax.annotate(
        "",
        xy=(x2, y2),
        xytext=(x1, y1),
        arrowprops=dict(arrowstyle="->", lw=1.5, color="#4A5568"),
    )
    if label:
        ax.text(
            (x1 + x2) / 2,
            (y1 + y2) / 2 + 0.03,
            label,
            ha="center",
            va="bottom",
            fontsize=8,
            color="#2D3748",
        )


def make_architecture_diagram() -> None:
    fig, ax = plt.subplots(figsize=(10.2, 4.8), dpi=160)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(0.5, 0.94, "LabReserve Katmanli Bilesen Mimarisi (Hafta 5 ve Hafta 6)", ha="center", fontsize=12.5, fontweight="bold")

    _draw_box(ax, 0.03, 0.50, 0.16, 0.24, "Istemci\n(Ogrenci / Admin\nHTTPX / Swagger)", facecolor="#EDF2F7", edgecolor="#4A5568", bold=True)
    _draw_box(ax, 0.25, 0.50, 0.18, 0.24, "HTTP & Middleware\n(app/main.py)\nJSON Log + Corr. ID", facecolor="#EBF8FF", edgecolor="#2B6CB0", bold=True)
    _draw_box(ax, 0.49, 0.50, 0.19, 0.24, "Uygulama Servisi\n(app/service.py)\nIdempotency + Tx", facecolor="#E6FFFA", edgecolor="#2C7A7B", bold=True)
    _draw_box(ax, 0.74, 0.50, 0.22, 0.24, "Veri Erisim & DB\n(app/repository.py)\nSQLite WAL\nBEGIN IMMEDIATE", facecolor="#FEFCBF", edgecolor="#B7791F", bold=True)

    _draw_box(ax, 0.25, 0.14, 0.18, 0.20, "Metrik Toplama\n(app/metrics.py)\np50 / p95 / p99", facecolor="#FAF5FF", edgecolor="#6B46C1")
    _draw_box(ax, 0.49, 0.14, 0.19, 0.20, "Saf Domain & Saat\n(app/domain.py)\n(app/clock.py)", facecolor="#F0FFF4", edgecolor="#2F855A")
    _draw_box(ax, 0.74, 0.14, 0.22, 0.20, "Sema Gecisleri\n(app/migrator.py)\nv001 -> v002 SQL", facecolor="#FFF5F5", edgecolor="#C53030")

    _arrow(ax, 0.19, 0.62, 0.25, 0.62, "REST")
    _arrow(ax, 0.43, 0.62, 0.49, 0.62, "DTO")
    _arrow(ax, 0.68, 0.62, 0.74, 0.62, "SQL")
    _arrow(ax, 0.34, 0.50, 0.34, 0.34, "")
    _arrow(ax, 0.585, 0.50, 0.585, 0.34, "")
    _arrow(ax, 0.85, 0.34, 0.85, 0.50, "migrate")

    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig_architecture.png", bbox_inches="tight")
    plt.close(fig)


def make_state_machine_diagram() -> None:
    fig, ax = plt.subplots(figsize=(9.2, 4.4), dpi=160)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(0.5, 0.92, "Rezervasyon Sonlu Durum Makinesi (Hafta 3)", ha="center", fontsize=12.5, fontweight="bold")

    # Start dot
    ax.add_patch(patches.Circle((0.08, 0.50), 0.025, color="#1A202C"))
    _draw_box(ax, 0.20, 0.39, 0.22, 0.22, "confirmed\n(Onaylandi)", facecolor="#EBF8FF", edgecolor="#2B6CB0", fontsize=10.5, bold=True)

    _draw_box(ax, 0.62, 0.64, 0.24, 0.18, "checked_in\n(Giris Yapildi - Son)", facecolor="#F0FFF4", edgecolor="#2F855A", bold=True)
    _draw_box(ax, 0.62, 0.41, 0.24, 0.18, "cancelled\n(Iptal Edildi - Son)", facecolor="#FFF5F5", edgecolor="#C53030", bold=True)
    _draw_box(ax, 0.62, 0.18, 0.24, 0.18, "expired\n(Suresi Doldu - Son)", facecolor="#EDF2F7", edgecolor="#4A5568", bold=True)

    _arrow(ax, 0.105, 0.50, 0.20, 0.50, "POST")
    _arrow(ax, 0.42, 0.55, 0.62, 0.73, "check-in")
    _arrow(ax, 0.42, 0.50, 0.62, 0.50, "cancel")
    _arrow(ax, 0.42, 0.45, 0.62, 0.27, "auto-expire")

    ax.text(
        0.5,
        0.07,
        "Not: Son durumlardan (checked_in, cancelled, expired) herhangi bir gecis 409 INVALID_STATE_TRANSITION ile reddedilir.",
        ha="center",
        fontsize=8.5,
        style="italic",
        color="#4A5568",
    )

    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig_state_machine.png", bbox_inches="tight")
    plt.close(fig)


def make_retry_and_resource_charts() -> None:
    if RETRY_FILE.exists():
        retry = json.loads(RETRY_FILE.read_text(encoding="utf-8"))
        fig, ax = plt.subplots(figsize=(7.4, 4.2), dpi=160)
        labels = ["Idempotency-Key YOK\n(10 Tekrar)", "Idempotency-Key VAR\n(10 Tekrar + Backoff)"]
        ok_201 = [
            retry["without_idempotency_key"]["status_counts"].get("201", 0),
            retry["with_idempotency_key"]["status_counts"].get("201", 0),
        ]
        err_409 = [
            retry["without_idempotency_key"]["status_counts"].get("409", 0),
            retry["with_idempotency_key"]["status_counts"].get("409", 0),
        ]
        x = [0, 1]
        ax.bar(x, ok_201, width=0.45, label="201 Created / Replay", color="#2F855A")
        ax.bar(x, err_409, width=0.45, bottom=ok_201, label="409 Conflict (Istemci Hatasi)", color="#C53030")
        ax.set_xticks(x)
        ax.set_xticklabels(labels)
        ax.set_ylabel("Yanit Sayisi (Toplam 10)")
        ax.set_title("Ag Tekrari Karsilastirmasi: Her Iki Modda DB'de Yalnizca 1 Kayit")
        ax.set_ylim(0, 12.5)
        for i in x:
            ax.text(i, ok_201[i] / 2, f"201: {ok_201[i]}", ha="center", va="center", color="white", fontweight="bold")
            if err_409[i] > 0:
                ax.text(i, ok_201[i] + err_409[i] / 2, f"409: {err_409[i]}", ha="center", va="center", color="white", fontweight="bold")
        ax.legend(loc="upper right")
        ax.grid(axis="y", alpha=0.25)
        fig.tight_layout()
        fig.savefig(FIG_DIR / "fig_retry_comparison.png")
        plt.close(fig)

    if RESOURCE_FILE.exists():
        res = json.loads(RESOURCE_FILE.read_text(encoding="utf-8"))
        tasks = res["tasks"]
        fig, ax = plt.subplots(figsize=(7.6, 4.2), dpi=160)
        names = ["GET /resources", "POST Yeni Kayit", "POST Idempotent\nReplay"]
        avgs = [t["avg_ms_per_task"] for t in tasks]
        bars = ax.bar(names, avgs, width=0.48, color=["#4A5568", "#2B6CB0", "#D69E2E"])
        ax.set_ylabel("Gorev Basina Ortalama Sure (ms)")
        ax.set_title("Gorev Basina Ortalama Islem Suresi (50 Yineleme, Yerel ASGI)")
        ax.set_ylim(0, max(avgs) * 1.35)
        for bar, val in zip(bars, avgs):
            ax.text(bar.get_x() + bar.get_width() / 2, val + 0.25, f"{val:.3f} ms", ha="center", va="bottom", fontweight="bold")
        ax.grid(axis="y", alpha=0.25)
        fig.tight_layout()
        fig.savefig(FIG_DIR / "fig_resource_comparison.png")
        plt.close(fig)


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    make_architecture_diagram()
    make_state_machine_diagram()
    make_retry_and_resource_charts()
    print(f"Generated architecture, state machine, retry, and resource diagrams in {FIG_DIR}")


if __name__ == "__main__":
    main()
