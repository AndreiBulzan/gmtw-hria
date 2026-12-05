"""Tests for amendment A2 (recipe dish listed for its meal), including the H246 regression.


Run from this folder with the evaluator environment:
    python -X utf8 -m unittest test_rev_meal_amendment
"""
import csv
import json
import pathlib
import unittest


import rev_meal_amendment as a2
from rev_meal_amendment import rescore, rso


FOLLOWUP = a2.HERE.parents[2]
HV = FOLLOWUP / "REV/human_validation"




def dish_ok(record):
    return next(c["satisfied"] for c in record["constraints"] if c["check_fn"] == a2.CHECK_FN)




class MealListAmendment(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cohort = {s: a2.a1.load_cohort_amended(s)[0] for s in ("standard", "adversarial")}
        with open(HV / "annotation_sheet.csv", encoding="utf-8-sig") as fh:
            sheet = {r["item"]: r for r in csv.DictReader(fh)}
        with open(HV / "answer_key.csv", encoding="utf-8-sig") as fh:
            key = {r["item"]: r for r in csv.DictReader(fh)}
        cls.sample = [(cls.cohort[key[i]["split"]][key[i]["instance_id"]], sheet[i]["response"], key[i]) for i in sheet]
        cls.h246 = (cls.cohort[key["H246"]["split"]][key["H246"]["instance_id"]], sheet["H246"]["response"],
                    key["H246"])


    def score(self, inst, out, amended):
        if amended:
            with a2.amended():
                return rso.score(inst, out)
        return rso.score(inst, out)


    def menu(self, inst, swap=None):
        """A plan drawing each meal from its own list; swap=(meal, other) serves `other`'s dish at `meal` on day 1."""
        p = inst.world.payload
        names = {d["id"]: d["name"] for d in p["dishes"]}
        lists = p["available_dishes"]
        plan = {}
        for day in range(1, p["num_days"] + 1):
            for m in p["meals_per_day"]:
                src = swap[1] if swap and m == swap[0] and day == 1 else m
                plan[f"day{day}_{m}"] = names[lists[src][(day - 1) % len(lists[src])]]
        return plan


    def test_h246_regression(self):
        inst, response, key = self.h246
        self.assertEqual((key["run"], key["instance_id"]), ("base_romistral-dpo_standard", "recipe_000402"))
        before, after = self.score(inst, response, False), self.score(inst, response, True)
        self.assertTrue(before["joint"])  # the frozen evaluator gives full credit
        self.assertFalse(after["joint"])
        self.assertFalse(dish_ok(after))
        self.assertEqual(after["schema"], before["schema"])
        viol = a2.plan_violations(inst, response)
        self.assertEqual([(k, inst.world.canonical_entities[e].name, m) for k, e, m in viol],
                         [("day2_cina", "Paste cu sos de roșii", "pranz")])


    def test_dishes_in_their_lists_still_pass_and_a_wrong_meal_fails(self):
        inst = self.h246[0]
        ok = self.menu(inst)
        self.assertEqual(a2.meal_violations(inst.world, rescore.canonical_plan(inst.world, ok)[0]), [])
        self.assertTrue(dish_ok(self.score(inst, json.dumps(ok, ensure_ascii=False), True)))
        bad = self.menu(inst, swap=("cina", "pranz"))
        self.assertTrue(dish_ok(self.score(inst, json.dumps(bad, ensure_ascii=False), False)))
        self.assertFalse(dish_ok(self.score(inst, json.dumps(bad, ensure_ascii=False), True)))


    def test_meal_keys_in_english_and_german_are_checked(self):
        inst = self.h246[0]
        bad = self.menu(inst, swap=("cina", "pranz"))
        for names in (("breakfast", "lunch", "dinner"), ("Frühstück", "Mittagessen", "Abendessen")):
            ren = dict(zip(("mic_dejun", "pranz", "cina"), names))
            plan = {k.split("_", 1)[0] + "_" + ren[k.split("_", 1)[1]]: v for k, v in bad.items()}
            self.assertFalse(dish_ok(self.score(inst, json.dumps(plan, ensure_ascii=False), True)), names)


    def test_validation_sample_changes_only_recipe_dishes_outside_their_meal(self):
        changed = []
        for inst, response, key in self.sample:
            before, after = self.score(inst, response, False), self.score(inst, response, True)
            if before != after:
                self.assertEqual(inst.world.world_type, "recipe", key["item"])
                self.assertTrue(a2.plan_violations(inst, response), key["item"])
                self.assertEqual(after, a2.correct_record(before), key["item"])
                changed.append(key["item"])
        self.assertIn("H246", changed)


    def test_the_frozen_evaluator_is_restored(self):
        with a2.amended():
            self.assertIs(rescore.FUNCTIONS[a2.CHECK_FN], a2.check_valid_dishes_for_meal)
        self.assertIs(rescore.FUNCTIONS[a2.CHECK_FN], a2._INHERITED)


    def test_correction_list_contains_h246(self):
        with open(a2.HERE.parent / "meal_corrections.csv", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        hit = [r for r in rows if r["run"] == "base_romistral-dpo_standard" and r["instance_id"] == "recipe_000402"]
        self.assertEqual(len(hit), 1)
        self.assertEqual((hit[0]["joint_before"], hit[0]["joint_after"]), ("True", "False"))




if __name__ == "__main__":
    unittest.main()



