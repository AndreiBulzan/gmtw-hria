"""REV -- figures for the revised manuscript (matplotlib; venv followup_envs/plot).


  figures/paired_ro.pdf        Fig. 1: parent vs adapted, controlled pipeline, RO standard (T and J, 95% CI)
  figures/language_deltas.pdf  Fig. 2: EN - RO task compliance, controlled pipeline, 12 checkpoints,
                               colour = Holm-adjusted sign-flip p < 0.05 within the family of 12
  figures/repair_summary.pdf   Fig. 3: repair dJ (two-level CI), academic change (raw ladder, seed range),
                               IFEval prompt-level strict change (two-level CI)
PNG copies are written next to each PDF for previewing.
"""
from __future__ import annotations


import csv
import pathlib
import sys


import matplotlib


matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


HERE = pathlib.Path(__file__).resolve().parent
REV = HERE.parent / "REV"
OUT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parents[2] / "revision/figures"
BLUE, ORANGE, GREY = "#1f5a96", "#c8562a", "#7f7f7f"
plt.rcParams.update({"font.size": 10, "font.family": "DejaVu Sans", "axes.spines.top": False,
                     "axes.spines.right": False})




def rows(name):
    return list(csv.DictReader(open(REV / name, encoding="utf-8")))




def ci(s):
    lo, hi = s.strip("[]").split(",")
    return float(lo), float(hi)




def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{name}.pdf", bbox_inches="tight")
    fig.savefig(OUT / f"{name}.png", dpi=150, bbox_inches="tight")
    plt.close(fig)




def fig1():
    lv = {(r["key"], r["split"], r["lang"]): r for r in rows("levels_controlled.csv")}
    lineages = [("Gemma-2 (SFT child)", "p-gemma2-it", "rogemma2-sft"), ("Gemma-2 (DPO child)", "p-gemma2-it", "rogemma2-dpo"),
                ("Llama-3", "p-llama3-it", "rollama3-dpo"), ("Llama-3.1", "p-llama31-it", "rollama31-dpo")]
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 3.4), sharey=True)
    for ax, (m, title) in zip(axes, (("T", "Task compliance"), ("J", "Joint schema and task success"))):
        for y, (lab, p, a) in enumerate(lineages):
            for k, off, col, mk, leg in ((p, 0.14, BLUE, "o", "Parent"), (a, -0.14, ORANGE, "s", "Romanian-adapted")):
                r = lv[(k, "standard", "ro")]
                v = 100 * float(r[m])
                lo, hi = (100 * x for x in ci(r[f"{m}_ci"]))
                ax.errorbar(v, y + off, xerr=[[v - lo], [hi - v]], fmt=mk, color=col, ms=7, capsize=3,
                            label=leg if y == 0 else None)
        ax.set_title(title)
        ax.set_xlim(0, 100)
        ax.set_xlabel("Score (%)")
        ax.grid(axis="x", alpha=0.25)
        ax.set_yticks(range(len(lineages)))
        ax.set_yticklabels([l[0] for l in lineages])
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=2, frameon=False, bbox_to_anchor=(0.5, -0.08))
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    save(fig, "paired_ro")




def fig2():
    t = [r for r in rows("tests_controlled.csv") if r["family"] == "controlled: EN-RO task compliance"]
    order = ["Llama-3.1-8B-Instruct", "Meta-Llama-3-8B-Instruct", "Gemma-2-9B-it", "Gemma-7B-it", "RoGemma-7B-DPO",
             "RoGemma2-9B-DPO", "RoGemma2-9B-SFT", "RoLlama2-7B-Inst", "RoLlama3-8B-DPO", "RoLlama3.1-8B-DPO",
             "RoMistral-7B-DPO", "RoMistral-7B-SFT"]
    by = {r["contrast"].replace(" EN - RO", ""): r for r in t}
    order = [o for o in order if o in by][::-1]
    fig, ax = plt.subplots(figsize=(8, 0.42 * len(order) + 1.0))
    seen = set()
    for y, name in enumerate(order):
        r = by[name]
        d = float(r["delta"])
        lo, hi = float(r["ci_lo"]), float(r["ci_hi"])
        sig = float(r["holm_p"]) < 0.05
        lab = (f"Holm-adjusted sign-flip p < 0.05 (family of {r['family_size']})" if sig
               else "Not significant after Holm adjustment")
        ax.errorbar(d, y, xerr=[[d - lo], [hi - d]], fmt="o", color=ORANGE if sig else BLUE, ms=7, capsize=3,
                    label=None if lab in seen else lab)
        seen.add(lab)
    ax.axvline(0, color="black", lw=1)
    ax.set_yticks(range(len(order)))
    ax.set_yticklabels(order)
    ax.set_xlabel("English minus Romanian task compliance (T)")
    ax.grid(axis="x", alpha=0.25)
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.1), ncol=2, frameon=False, fontsize=9)
    fig.tight_layout()
    save(fig, "language_deltas")




def fig3():
    names = ["RoGemma-7B-DPO", "RoLlama2-7B-Inst", "RoMistral-7B-SFT", "RoMistral-7B-DPO", "RoLlama3-8B-DPO",
             "RoGemma2-9B-SFT", "RoGemma2-9B-DPO", "RoLlama3.1-8B-DPO"]
    rep = {r["checkpoint"]: r for r in rows("tests_repair.csv") if r["metric"] == "J" and r["split"] == "standard"}
    ac = {r["checkpoint"]: r for r in rows("academic_main8.csv")}
    ife = {r["checkpoint"]: r for r in rows("ifeval.csv")}
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.6), sharey=True)
    for y, n in enumerate(names):
        r = rep[n]
        d = 100 * float(r["delta"])
        lo, hi = (100 * x for x in ci(r["two_level_ci"]))
        axes[0].errorbar(d, y, xerr=[[d - lo], [hi - d]], fmt="o", color=BLUE, ms=6, capsize=3)
        seeds = [float(x) for x in ac[n]["delta_per_seed"].split("|")]
        m = float(ac[n]["delta_mean"])
        axes[1].errorbar(m, y, xerr=[[m - min(seeds)], [max(seeds) - m]], fmt="s", color=ORANGE, ms=6, capsize=3)
        e = ife[n]
        d = float(e["d_prompt_strict"])
        lo, hi = ci(e["d_prompt_strict_ci"])
        axes[2].errorbar(d, y, xerr=[[d - lo], [hi - d]], fmt="D", color=GREY, ms=5, capsize=3)
    axes[0].set_title("GMTW-Ro joint success", fontsize=10)
    axes[0].set_xlabel(r"$\Delta J$ (points), 95% CI")
    axes[1].set_title("Romanian academic suite", fontsize=10)
    axes[1].set_xlabel("Change (points), seed range")
    axes[2].set_title("IFEval (English), prompt strict", fontsize=10)
    axes[2].set_xlabel("Change (points), 95% CI")
    for ax in axes:
        ax.axvline(0, color="black", lw=1)
        ax.grid(axis="x", alpha=0.25)
    axes[1].set_xlim(-15, 15)
    axes[0].set_yticks(range(len(names)))
    axes[0].set_yticklabels(names)
    fig.tight_layout()
    save(fig, "repair_summary")




if __name__ == "__main__":
    fig1()
    fig2()
    fig3()
    print("written to", OUT)



