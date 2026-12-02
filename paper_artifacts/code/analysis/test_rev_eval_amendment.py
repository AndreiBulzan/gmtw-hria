"""Tests for amendment A1 (German displayed-name aliases). Run: python -X utf8 -m unittest test_rev_eval_amendment"""
import collections
import re
import unittest


import rev_eval_amendment as a1
from rev_eval_amendment import rso
from rescore import resolve_unique, score


LINE = re.compile(r"\s*[•\-]\s+(.+?)\s+\((?:[^()]*\([^()]*\))*[^()]*\)\s*$")
LANGS = ("ro", "en", "de")




def displayed(inst, raw_prompts):
    """Displayed entity names per language for one non-fact world."""
    return {lang: [m.group(1) for m in map(LINE.match, raw_prompts[lang].splitlines()) if m]
            for lang in LANGS if raw_prompts.get(lang)}




class GermanDisplayedAliases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import json
        cls.data = {}
        for split in ("standard", "adversarial"):
            raw = {json.loads(l)["instance_id"]: json.loads(l) for l in
                   (rso.ROOT / "inputs" / rso.WORLD_FILES[split]).read_text(encoding="utf-8").splitlines() if l.strip()}
            before, retained = rso.load_cohort(split)
            after, _ = a1.load_cohort_amended(split)
            cls.data[split] = (raw, before, after, sorted(retained))


    def worlds(self):
        for split, (raw, before, after, retained) in self.data.items():
            for i in retained:
                if before[i].world.world_type == "fact":
                    continue
                prompts = {lang: raw[i].get(f"prompt_{lang}") for lang in LANGS}
                yield split, i, before[i].world, after[i].world, displayed(before[i], prompts)


    def test_every_entity_is_displayed_once_per_language(self):
        for split, i, wb, _, shown in self.worlds():
            for lang, names in shown.items():
                self.assertEqual(len(names), len(wb.canonical_entities), (split, i, lang))


    def test_defect_is_exactly_the_four_german_names(self):
        unresolved = collections.Counter()
        for split, i, wb, _, shown in self.worlds():
            for lang, names in shown.items():
                for n in names:
                    if resolve_unique(wb, n).startswith("__UNRESOLVED__"):
                        unresolved[(lang, n)] += 1
        self.assertEqual({n for _, n in unresolved}, set(a1.DISPLAYED_ALIASES.values()))
        self.assertEqual({lang for lang, _ in unresolved}, {"de"})


    def test_after_amendment_every_displayed_name_resolves_to_the_english_entity_set(self):
        for split, i, _, wa, shown in self.worlds():
            ids = {lang: collections.Counter(resolve_unique(wa, n) for n in names) for lang, names in shown.items()}
            for lang, c in ids.items():
                self.assertFalse(any(k.startswith("__UNRESOLVED__") for k in c), (split, i, lang, c))
                self.assertEqual(c, ids["en"], (split, i, lang))
                self.assertEqual(set(c), set(wa.canonical_entities), (split, i, lang))


    def test_amendment_changes_no_existing_resolution(self):
        for split, i, wb, wa, _ in self.worlds():
            for eid, e in wb.canonical_entities.items():
                for n in [e.name] + [x for x in e.aliases if x not in a1.DISPLAYED_ALIASES.values()]:
                    self.assertEqual(resolve_unique(wb, n), resolve_unique(wa, n), (split, i, n))


    def test_copying_the_german_prompt_names_now_scores(self):
        raw, before, after, _ = self.data["standard"]
        out = ('{"Monday_morning": null, "Monday_afternoon": null, '
               '"Tuesday_morning": "Kundengespräch", "Tuesday_afternoon": "Sporttraining"}')
        sb, sa = score(before["schedule_000150"], out), score(after["schedule_000150"], out)
        ok = lambda s: {c["id"]: c["satisfied"] for c in s["constraints"]}
        self.assertFalse(ok(sb)["G_VALID_IDS"])
        self.assertTrue(ok(sa)["G_VALID_IDS"])




if __name__ == "__main__":
    unittest.main()



