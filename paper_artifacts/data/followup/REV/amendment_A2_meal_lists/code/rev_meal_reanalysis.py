#!/usr/bin/env python3
"""Recompute the article's analyses with amendment A2 applied through meal_corrections.csv.


The published score files are read as they are; a task listed in meal_corrections.csv gets its dish check failed
(rev_meal_amendment.correct_record) when it is loaded. The analysis scripts in results/followup/code are imported
unchanged; this script only redirects their inputs and outputs into this folder:


  primary/, sensitivity_budget_kept/  rev_stats.py (policy P1 / budget kept), rev_decomp.decomp, and the
                                      repaired-vs-parent table of rev_extra.py
  B5_vs_free.csv                      constrained decoding vs free decoding (interim_analysis.b5)
  validation_ai/                      evaluator vs AI annotation agreement (rev_validation_ai.py)
  feasibility/                        stored-response counts of rev_feasibility.py; witnesses rescored under A2
  tables/                             LaTeX table bodies and numbers.json (rev_tables.py) that A2 changes, plus
                                      table_changes.diff against their pre-A2 versions in tables/before/;
                                      Supplementary Table S4 uses the original adapters' J under A2
                                      (legacy_original_adapters.json, from rev_meal_legacy.py)
  figures/                            rev_figures.py (plot environment)


    python -X utf8 rev_meal_reanalysis.py --check   # no corrections, into a temporary folder: must reproduce
                                                    # every pre-A2 output exactly (writes reproduction_check.json)
    python -X utf8 rev_meal_reanalysis.py           # with A2
"""
from __future__ import annotations


import argparse
import csv
import difflib
import filecmp
import glob
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile


HERE = pathlib.Path(__file__).resolve().parent
A2DIR = HERE.parent
sys.path.insert(0, str(HERE))
import rev_meal_amendment as a2  # noqa: E402  (puts results/followup/code and the evaluator on sys.path)
import interim_analysis as ia  # noqa: E402
import rev_decomp as rd  # noqa: E402
import rev_stats as rs  # noqa: E402
import rev_tables as rt  # noqa: E402
import rev_validation_ai as va  # noqa: E402
from fstats import holm, mean, signflip_p, task_boot_ci  # noqa: E402


F = rs.F
REV = F / "REV"
FCODE = a2.FCODE
REPO = rt.OUT.parents[1]
PLOT_PY = pathlib.Path("/data/workspace/bmorariu/followup_envs/plot/bin/python")
STATS_FILES = ["levels_archived.csv", "levels_controlled.csv", "tests_archived.csv", "tests_controlled.csv",
               "levels_repair.csv", "tests_repair.csv", "archived_vs_controlled.csv", "repair_decomposition.csv",
               "repaired_vs_parent.csv"]
CORR: set = set()




def load_corrections():
    with open(A2DIR / "meal_corrections.csv", encoding="utf-8") as fh:
        return {(str((F / r["group"] / r["run"]).resolve()), r["instance_id"]) for r in csv.DictReader(fh)}




def fixed(r, run_dir):
    """The stored record with A2 applied if it is listed (run_dir: the run's published directory, resolved)."""
    if (str(run_dir), r["instance_id"]) in CORR:
        r = a2.correct_record(r)
        r["A2_dish_outside_meal"] = True
    return r




# ---- rev_stats / rev_decomp: correct each record before policy P1 computes T and J --------------------------
_LOAD, _POLICY, _CUR = rs.load, rs.policy_T_J, [None]




def load(d):
    _CUR[0] = pathlib.Path(d).resolve() if d else None
    try:
        return _LOAD(d)
    finally:
        _CUR[0] = None




def policy_T_J(r, split, lang):
    return _POLICY(fixed(r, _CUR[0]), split, lang)




rs.load = rd.load = load
rs.policy_T_J = policy_T_J




def repaired_vs_parent(dest):
    """The repaired-adapted vs parent table of rev_extra.py (that script also rewrites REV/harness_env_anchor.json
    at import, so its loop is repeated here verbatim)."""
    out, pv = [], {}
    for a, p in (("rollama31-dpo", "p-llama31-it"), ("rollama3-dpo", "p-llama3-it"), ("rogemma2-dpo", "p-gemma2-it"),
                 ("rogemma2-sft", "p-gemma2-it")):
        for split in ("standard", "adversarial"):
            P = rs.load(F / "B3/rescored" / f"base_{p}_{split}")
            S = [rs.load(F / "B_repair/rescored" / f"{a}_4kv2_s{s}_{split}") for s in range(3)]
            ids = sorted(P)
            for m in ("T", "J", "J0"):
                d = [mean([s[i][m] for s in S]) - P[i][m] for i in ids]
                lo, hi = task_boot_ci(d, seed=42)
                r = {"adapted_repaired": a, "parent": p, "split": split, "metric": m,
                     "parent_val": round(mean([P[i][m] for i in ids]), 4),
                     "repaired_val": round(mean([mean([s[i][m] for s in S]) for i in ids]), 4),
                     "delta": round(mean(d), 4), "ci": f"[{lo:.4f}, {hi:.4f}]", "p": signflip_p(d)}
                out.append(r)
                if m == "J":
                    pv[(a, split)] = r["p"]
    adj = holm({f"{k[0]}|{k[1]}": v for k, v in pv.items()})
    for r in out:
        if r["metric"] == "J":
            r["holm_p_J_family8"] = round(adj[f"{r['adapted_repaired']}|{r['split']}"], 5)
    ia.write(dest / "repaired_vs_parent.csv", out)




def stats(dest, policy):
    rs.BUDGET_POLICY = policy
    rs.RES = rd.RES = dest
    dest.mkdir(parents=True, exist_ok=True)
    cells = [("standard", "ro"), ("standard", "en"), ("standard", "de"), ("adversarial", "ro")]
    arch_keys = [k for k, v in rs.NAMES.items() if v[1]]
    la = rs.levels(rs.arch_dir, arch_keys, cells)
    ia.write(dest / "levels_archived.csv", la)
    lc = rs.levels(rs.ctrl_dir, list(rs.NAMES), cells)
    ia.write(dest / "levels_controlled.csv", lc)
    ia.write(dest / "tests_archived.csv", rs.tests(rs.arch_dir, rs.PAIRS_ARCH, arch_keys, "archived"))
    ia.write(dest / "tests_controlled.csv", rs.tests(rs.ctrl_dir, rs.PAIRS_CTRL, list(rs.NAMES), "controlled"))
    rs.repair()
    rs.arch_vs_ctrl(la, lc)
    rd.decomp()
    repaired_vs_parent(dest)




# ---- interim_analysis.b5: evaluator T/R0/J as scored (no policy P1), constrained vs free decoding -------------
def evaluator_tasks(d):
    d = pathlib.Path(d)
    out = {}
    for line in open(rs.resolve_dir(d) / "per_instance.jsonl", encoding="utf-8"):
        r = json.loads(line)
        if r["eligible"]:
            r = fixed(r, d.resolve())
            out[r["instance_id"]] = {"T": float(r["T"]), "R0": float(r["raw_ok"]), "J": float(r["joint"])}
    return out




def b5(dest):
    R, N = F / "B5/rescored", F / "B_repair/rescored"
    rows = []
    for k in ia.ADAPTED:
        for split in ("standard", "adversarial"):
            c, f = R / f"base_{k}_constrained_{split}", N / f"base_{k}_{split}"
            if not (c / "summary.json").exists():
                continue
            tc, tf = evaluator_tasks(c), evaluator_tasks(f)
            sc, sf = ({m: mean([v[m] for v in t.values()]) for m in ("T", "R0", "J")} for t in (tc, tf))
            ids = sorted(tf)
            lo, hi = task_boot_ci([tc[i]["J"] - tf[i]["J"] for i in ids])
            rep = [mean([v["J"] for v in evaluator_tasks(N / f"{k}_4kv2_s{s}_{split}").values()]) for s in (0, 1, 2)]
            rows.append({"checkpoint": k, "split": split, "free_T": round(sf["T"], 4), "constrained_T": round(sc["T"], 4),
                         "free_R0": round(sf["R0"], 4), "constrained_R0": round(sc["R0"], 4),
                         "free_J": round(sf["J"], 4), "constrained_J": round(sc["J"], 4),
                         "dJ_constrained_minus_free": round(sc["J"] - sf["J"], 4), "dJ_ci_lo": round(lo, 4),
                         "dJ_ci_hi": round(hi, 4), "repaired_J_mean3": round(mean(rep), 4)})
    ia.write(dest / "B5_vs_free.csv", rows)




# ---- rev_validation_ai: evaluator labels with A2 --------------------------------------------------------------
_CATEGORY = va.category




def run_record(run, iid):
    for g in va.GROUPS:
        d = F / g / run
        if (d / "summary.json").exists():
            s = rs.resolve_dir(d)
            for line in open(s / "per_instance.jsonl", encoding="utf-8"):
                r = json.loads(line)
                if r["instance_id"] == iid:
                    return fixed(r, d.resolve()), json.load(open(s / "summary.json"))["split"], rs.lang_of(s)
    raise FileNotFoundError(run)




def category(r):
    return "dish not listed for its meal (amendment A2)" if r.get("A2_dish_outside_meal") else _CATEGORY(r)




va.run_record, va.category = run_record, category




def validation(dest, tmp):
    va.V = dest / "validation_ai"
    va.V.mkdir(parents=True, exist_ok=True)
    va.REPO = tmp / "repo"
    va.main()
    return tmp / "repo/revision/tables/validation.tex"




# ---- rev_feasibility: stored-response counts; witnesses under A2 ----------------------------------------------
FEAS_PATS = ["REV/archived_rescored/*", "B_repair/rescored/base_*", "B_repair/rescored/*_4kv2_s*", "B2/rescored/*_native_*",
             "B3/rescored/base_p-llama31-it_*", "B3/rescored/base_p-llama3-it_*", "B3/rescored/base_p-gemma2-it_*",
             "B3/rescored/base_p-gemma7-it_*", "B5/rescored/*", "R1_xling/rescored/*"]




def feasibility(dest, check_witnesses):
    src, out = REV / "feasibility", dest / "feasibility"
    out.mkdir(parents=True, exist_ok=True)
    hits, n_runs = {"standard": set(), "adversarial": set()}, 0
    for pat in FEAS_PATS:
        for d in glob.glob(str(F / pat)):
            d = pathlib.Path(d)
            if not (d / "summary.json").exists():
                continue
            s = rs.resolve_dir(d)
            split = json.load(open(s / "summary.json"))["split"]
            n_runs += 1
            for line in open(s / "per_instance.jsonl", encoding="utf-8"):
                r = fixed(json.loads(line), d.resolve())
                if r["eligible"] and r["joint"]:
                    hits[split].add(r["instance_id"])
    summ = json.loads((src / "summary.json").read_text())
    summ["empirical_runs_scanned"] = n_runs
    wcheck = {}
    for split in ("standard", "adversarial"):
        ws = [json.loads(l) for l in open(src / f"witnesses_{split}.jsonl", encoding="utf-8")]
        for r in ws:
            r["empirical_J1"] = r["instance_id"] in hits[split]
        summ[split]["empirical_J1"] = sum(r["empirical_J1"] for r in ws)
        for fam, f in summ[split]["by_family"].items():
            f["empirical_J1"] = sum(r["empirical_J1"] for r in ws if r["family"] == fam)
        if check_witnesses:
            cohort = a2.rso.load_cohort(split)[0]
            with a2.amended():
                fail = [r["instance_id"] for r in ws if r["status"] == "witness"
                        and not a2.rso.score(cohort[r["instance_id"]], json.dumps(r["witness"]))["joint"]]
            wcheck[split] = {"witnesses": sum(r["status"] == "witness" for r in ws), "failing_under_A2": fail,
                             "worlds_no_longer_solved_by_a_stored_response": sorted(
                                 r["instance_id"] for r in ws if not r["empirical_J1"] and
                                 r["instance_id"] in OLD_HITS.get(split, set()))}
    (out / "summary.json").write_text(json.dumps(summ, indent=1, ensure_ascii=False))
    if check_witnesses:
        (out / "witnesses_A2_check.json").write_text(json.dumps(wcheck, indent=1) + "\n")




OLD_HITS: dict = {}




def old_hits():
    out = {}
    for split in ("standard", "adversarial"):
        out[split] = {json.loads(l)["instance_id"] for l in open(REV / f"feasibility/witnesses_{split}.jsonl",
                                                                  encoding="utf-8") if json.loads(l)["empirical_J1"]}
    return out




# ---- rev_tables (and rev_figures) on a view of REV in which the recomputed files replace the originals ----------
def overlay(dest, tmp):
    view = tmp / "REV"
    view.mkdir()
    subs = {"sensitivity_budget_kept": dest / "sensitivity_budget_kept", "feasibility": dest / "feasibility",
            "validation_ai": dest / "validation_ai"}
    for e in REV.iterdir():
        if e.name in subs:
            (view / e.name).mkdir()
            for x in e.iterdir():
                new = subs[e.name] / x.name
                (view / e.name / x.name).symlink_to(new if new.exists() else x)
        else:
            new = dest / "primary" / e.name
            (view / e.name).symlink_to(new if new.exists() else e)
    return view




def t_family():
    """rev_tables.t_family with the records corrected."""
    out = []
    for k, n in {"p-llama31-it": "Llama-3.1-8B-Inst", "rollama31-dpo": "RoLlama3.1-8B-DPO",
                 "p-llama3-it": "Llama-3-8B-Inst", "rollama3-dpo": "RoLlama3-8B-DPO", "p-gemma2-it": "Gemma-2-9B-it",
                 "rogemma2-dpo": "RoGemma2-9B-DPO", "rogemma2-sft": "RoGemma2-9B-SFT"}.items():
        d = (F / "B3/rescored" / f"base_{k}_standard") if k.startswith("p-") else (F / "B_repair/rescored" / f"base_{k}_standard")
        fam = {}
        for line in open(d / "per_instance.jsonl", encoding="utf-8"):
            r = fixed(json.loads(line), d.resolve())
            if r["eligible"]:
                fam.setdefault(r["family"], []).append((r["T"], float(r["joint"])))
        for f in ("travel", "schedule", "fact", "recipe"):
            v = fam[f]
            out.append(f"{n} & {f} & {len(v)} & {sum(x for x, _ in v) / len(v):.3f} & {100 * sum(y for _, y in v) / len(v):.1f} \\\\")
    rt.write("family", out)




def t_retrain():
    """rev_tables.t_retrain with the original adapters' J also under A2 (rev_meal_legacy.py)."""
    leg = json.loads((A2DIR / "legacy_original_adapters.json").read_text())["original_adapters"]
    ac = {r["checkpoint"]: r for r in rt.rows("academic_main8.csv")}
    lv = {(r["checkpoint"], r["split"]): r for r in rt.rows("levels_repair.csv")}
    out = []
    for n in rt.REP8:
        d = ac[n].get("retrained_s0_minus_original_s0", "")
        out.append(" & ".join([n, f"{100 * leg[n]['J_after']:.1f}", rt.pct(lv[(n, 'standard')]["rep_J"]),
                               (f"${float(d):+.2f}$" if d not in ("", None) else "n/a$^{\\dagger}$")]) + " \\\\")
    rt.write("retrain", out)




def tables(dest, view, out_dir):
    b5_orig, rows_f = (F / "B5/B5_vs_free.csv").resolve(), rt.rows_f
    rt.REV, rt.OUT = view, out_dir
    rt.NUM.clear()
    rt.rows_f = lambda p: rows_f(dest / "B5_vs_free.csv" if pathlib.Path(p).resolve() == b5_orig else p)
    rt.t_family = t_family
    if CORR:
        rt.t_retrain = t_retrain
    rt.t_levels("levels_archived.csv", rt.DIAG9, "standard", "arch_std")
    rt.t_levels("levels_archived.csv", rt.DIAG9, "adversarial", "arch_adv", with_qa=False)
    rt.t_levels("levels_controlled.csv", rt.CTRL12, "standard", "ctrl_std")
    rt.t_levels("levels_controlled.csv", rt.CTRL12, "adversarial", "ctrl_adv", with_qa=False)
    rt.t_ctrl_contrasts()
    rt.t_xling("levels_controlled.csv", "tests_controlled.csv", "controlled: EN-RO task compliance", rt.CTRL12, "ctrl_xling")
    rt.t_xling("levels_archived.csv", "tests_archived.csv", "archived: EN-RO task compliance", rt.DIAG9, "arch_xling")
    rt.t_did("tests_controlled.csv", "controlled: difference-in-differences", "ctrl_did")
    rt.t_did("tests_archived.csv", "archived: difference-in-differences", "arch_did")
    rt.t_repair_levels("standard", "repair_levels_std")
    rt.t_repair_levels("adversarial", "repair_levels_adv")
    rt.t_repair_effects()
    rt.t_alternatives()
    rt.t_academic()
    rt.t_academic_tasks()
    rt.t_gsm()
    rt.t_chat()
    rt.t_arch_contrasts()
    rt.t_family()
    rt.t_feas()
    rt.t_validation()
    rt.t_sensitivity()
    rt.t_amendment()
    rt.t_inventory()
    rt.t_provenance()
    rt.t_retrain()
    rt.t_rep_vs_parent()
    rt.t_jsb()
    (out_dir / "numbers.json").write_text(json.dumps(rt.NUM, indent=1))




def figures(view, out_dir):
    code = ("import pathlib, sys; sys.argv = ['rev_figures']; sys.path.insert(0, %r); import rev_figures as f; "
            "f.REV = pathlib.Path(%r); f.OUT = pathlib.Path(%r); f.fig1(); f.fig2(); f.fig3()") % (
        str(FCODE), str(view), str(out_dir))
    subprocess.run([str(PLOT_PY), "-c", code], check=True, cwd=str(FCODE))




# ---- driver ---------------------------------------------------------------------------------------------------
def run_all(dest, tmp, with_figures):
    stats(dest / "primary", "drop")
    stats(dest / "sensitivity_budget_kept", "keep")
    b5(dest)
    vtex = validation(dest, tmp)
    feasibility(dest, check_witnesses=bool(CORR))
    view = overlay(dest, tmp)
    all_tables = tmp / "tables"
    tables(dest, view, all_tables)
    shutil.copy(vtex, all_tables / "validation.tex")
    if with_figures:
        figures(view, dest / "figures")
    return all_tables




def reference_table(name):
    """The pre-A2 version of a table body. revision/tables holds the A2 versions since 2026-12-05; the pre-A2
    versions of the files that A2 changes are kept in tables/before/."""
    b = A2DIR / "tables/before" / name
    return b if b.exists() else REPO / "revision/tables" / name




def compare_existing(dest, all_tables):
    pairs = [(dest / "primary" / n, REV / n) for n in STATS_FILES]
    pairs += [(dest / "sensitivity_budget_kept" / n, REV / "sensitivity_budget_kept" / n) for n in STATS_FILES]
    pairs += [(dest / "B5_vs_free.csv", F / "B5/B5_vs_free.csv"),
              (dest / "feasibility/summary.json", REV / "feasibility/summary.json")]
    pairs += [(dest / "validation_ai" / n, REV / "validation_ai" / n) for n in ("validation_ai_only.csv", "validation_ai_only.json")]
    pairs += [(p, reference_table(p.name)) for p in sorted(all_tables.iterdir())]
    # revision/ is not published: in a clone without it, table bodies without a reference are skipped
    return {str(b.relative_to(REPO)): filecmp.cmp(a, b, shallow=False) for a, b in pairs if b.exists()}




def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="no corrections, temporary output, compare with existing files")
    args = ap.parse_args()
    global CORR, OLD_HITS
    with tempfile.TemporaryDirectory() as t:
        tmp = pathlib.Path(t)
        if args.check:
            dest = tmp / "out"
            all_tables = run_all(dest, tmp, with_figures=False)
            res = compare_existing(dest, all_tables)
            bad = [k for k, ok in res.items() if not ok]
            (A2DIR / "reproduction_check.json").write_text(json.dumps(
                {"description": "rev_meal_reanalysis.py --check: the wrapped analyses without any correction, "
                                "compared byte for byte with the existing outputs", "files": len(res),
                 "identical": len(res) - len(bad), "different": bad}, indent=1) + "\n")
            print(f"{len(res) - len(bad)}/{len(res)} existing outputs reproduced exactly; different: {bad}")
            return
        CORR, OLD_HITS = load_corrections(), old_hits()
        dest = A2DIR
        all_tables = run_all(dest, tmp, with_figures=PLOT_PY.exists())
        out = dest / "tables"
        out.mkdir(exist_ok=True)
        for p in out.iterdir():
            if p.is_file():
                p.unlink()
        diff = []
        for p in sorted(all_tables.iterdir()):
            old = reference_table(p.name)
            if old.exists() and filecmp.cmp(p, old, shallow=False):
                continue
            shutil.copy(p, out / p.name)
            a = old.read_text(encoding="utf-8").splitlines(keepends=True) if old.exists() else []
            diff += difflib.unified_diff(a, p.read_text(encoding="utf-8").splitlines(keepends=True),
                                         f"before_A2/{p.name}", f"A2/{p.name}", n=0)
        (out / "table_changes.diff").write_text("".join(diff), encoding="utf-8")
        print("changed tables:", sorted(x.name for x in out.iterdir() if x.is_file()))
        if (REPO / "revision/tables").exists():
            same = all(filecmp.cmp(p, REPO / "revision/tables" / p.name, shallow=False)
                       for p in sorted(all_tables.iterdir()))
            print("revision/tables identical to this output:", same)




if __name__ == "__main__":
    main()



