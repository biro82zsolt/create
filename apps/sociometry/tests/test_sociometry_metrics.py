import ast
import json
import math
import unittest
from pathlib import Path

# Load only the pure calculation functions; the Flask application and its
# optional runtime dependencies are not needed for unit testing these metrics.
source = (Path(__file__).resolve().parents[1] / "app.py").read_text()
tree = ast.parse(source)
wanted = {"_safe_div", "_stddev", "compute_metrics_for_questions", "build_name_summary_rows", "compute_network_role_rows", "build_individual_profiles", "detect_communities", "_metric_level", "build_metric_interpretations"}
constants = {"TEXTS", "TABLE_LABELS"}
nodes = [node for node in tree.body if (isinstance(node, ast.FunctionDef) and node.name in wanted) or (isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id in constants for target in node.targets))]
namespace = {"json": json, "math": math}
exec(compile(ast.Module(body=nodes, type_ignores=[]), "app.py", "exec"), namespace)
compute_metrics_for_questions = namespace["compute_metrics_for_questions"]
build_name_summary_rows = namespace["build_name_summary_rows"]
compute_network_role_rows = namespace["compute_network_role_rows"]
build_individual_profiles = namespace["build_individual_profiles"]
detect_communities = namespace["detect_communities"]
build_metric_interpretations = namespace["build_metric_interpretations"]


def response(name, answers):
    return {"respondent_name": name, "answers_json": json.dumps(answers)}


class SociometryMetricsTests(unittest.TestCase):
    def test_incoming_and_weighted_degrees(self):
        names = ["A", "B", "C"]
        rows = [
            response("A", {"0": ["B"], "1": ["B"]}),
            response("B", {"0": ["A"]}),
            response("C", {"0": ["B"]}),
        ]
        result = compute_metrics_for_questions(names, rows, [0, 1])
        self.assertEqual(result["in_degree"], {"A": 1, "B": 2, "C": 0})
        self.assertEqual(result["weighted_in_degree"], {"A": 1, "B": 3, "C": 0})
        self.assertEqual(result["weighted_out_degree"]["A"], 2)

    def test_reciprocity_is_question_level_and_weighted(self):
        names = ["A", "B", "C"]
        rows = [
            response("A", {"0": ["B"], "1": ["B"]}),
            response("B", {"0": ["A"]}),
        ]
        result = compute_metrics_for_questions(names, rows, [0, 1])
        self.assertEqual(result["reciprocal_pairs"], 1)
        self.assertEqual(result["reciprocal_levels"][("A", "B")], 1)
        self.assertAlmostEqual(result["classical"]["Vi_binary"], 1.0)
        self.assertAlmostEqual(result["classical"]["Vi_weighted"], 2 / 3)

    def test_empty_network_is_safe(self):
        result = compute_metrics_for_questions(["A", "B"], [], [0])
        self.assertEqual(result["in_degree"], {"A": 0, "B": 0})
        self.assertEqual(result["classical"]["Koi_dyad_ratio"], 0)
        self.assertIsNone(result["classical"]["group_climate"])

    def test_summary_uses_weighted_incoming_choices_without_role_classification(self):
        names = ["A", "B"]
        rows = [response("A", {"0": ["B"], "1": ["B"]})]
        sympathy = compute_metrics_for_questions(names, rows, [0, 1])
        functional = compute_metrics_for_questions(names, [], [])
        summary = build_name_summary_rows(names, [], sympathy, functional)
        b = next(row for row in summary if row["Név"] == "B")
        self.assertEqual(b["Rokonszenvi beérkező választók (egyedi)"], 1)
        self.assertEqual(b["Rokonszenvi beérkező választások (súlyozott)"], 2)
        self.assertEqual(b["Kísérleti összetett pontszám (2×rokonszenv + funkció)"], 4)
        self.assertNotIn("Jelentőség", b)


    def test_network_roles_detect_isolate_mutual_member_and_broker(self):
        names = ["A", "B", "C", "D", "E"]
        rows = [
            response("A", {"0": ["B"]}),
            response("B", {"0": ["A", "C"]}),
            response("C", {"0": ["D"]}),
        ]
        metrics = compute_metrics_for_questions(names, rows, [0])
        roles = compute_network_role_rows(names, metrics)
        by_name = {row["Név"]: row for row in roles}
        self.assertIn("Izolált", by_name["E"]["Strukturális jelzések"])
        self.assertIn("Kölcsönös kapcsolatok résztvevője", by_name["A"]["Strukturális jelzések"])
        self.assertGreater(by_name["B"]["Közvetítői központiság (betweenness)"], 0)

    def test_individual_profile_lists_incoming_outgoing_and_mutual_ties(self):
        names = ["A", "B", "C", "D"]
        rows = [
            response("A", {"0": ["B", "C"], "1": ["B"]}),
            response("B", {"0": ["A"]}),
            response("C", {"0": ["B"]}),
        ]
        metrics = compute_metrics_for_questions(names, rows, [0, 1])
        profiles = build_individual_profiles(names, metrics)
        self.assertEqual(profiles["B"]["incoming_names"], ["A", "C"])
        self.assertEqual(profiles["B"]["outgoing_names"], ["A"])
        self.assertEqual(profiles["B"]["mutual_names"], ["A"])
        self.assertEqual(profiles["B"]["incoming_weight"], 3)
        self.assertTrue(any("kölcsönös" in note.lower() for note in profiles["B"]["notes"]))

    def test_individual_profile_marks_isolated_participant_without_diagnosis(self):
        names = ["A", "B"]
        metrics = compute_metrics_for_questions(names, [], [0])
        profiles = build_individual_profiles(names, metrics)
        self.assertEqual(profiles["B"]["network_status"], "Izolált a vizsgált hálózatban")
        self.assertTrue(any("nem látható" in note for note in profiles["B"]["notes"]))

    def test_english_language_translates_individual_profile_and_summary(self):
        names = ["A", "B"]
        rows = [response("A", {"0": ["B"]})]
        metrics = compute_metrics_for_questions(names, rows, [0])
        profiles = build_individual_profiles(names, metrics, "en")
        self.assertEqual(profiles["B"]["network_status"], "Has ties, but no mutual tie is visible")
        self.assertTrue(any("incoming" in note.lower() for note in profiles["B"]["notes"]))
        summary = build_name_summary_rows(names, [], metrics, metrics, "en")
        self.assertIn("Name", summary[0])
        self.assertIn("Incoming sympathy choices (weighted)", summary[0])

    def test_english_language_translates_network_role_labels(self):
        names = ["A", "B", "C"]
        rows = [response("A", {"0": ["B"]}), response("B", {"0": ["A"]})]
        metrics = compute_metrics_for_questions(names, rows, [0])
        roles = compute_network_role_rows(names, metrics, "en")
        by_name = {row["Name"]: row for row in roles}
        self.assertIn("Participant in mutual ties", by_name["A"]["Structural signals"])
        self.assertEqual(by_name["C"]["Structural signals"], "Isolated")

    def test_english_metric_interpretations_are_translated(self):
        metrics = compute_metrics_for_questions(["A", "B", "C"], [response("A", {"0": ["B"]})], [0])
        interpretations = build_metric_interpretations(metrics, "en")
        self.assertEqual(interpretations[0]["name"], "Reciprocity index (KI)")
        self.assertIn("Reciprocity is", interpretations[0]["text"])


    def test_detects_two_clear_weighted_subgroups_and_bridge(self):
        names = ["A", "B", "C", "D", "E", "F"]
        rows = [
            response("A", {"0": ["B", "C"]}),
            response("B", {"0": ["A", "C"]}),
            response("C", {"0": ["A", "B", "D"]}),
            response("D", {"0": ["E", "F", "C"]}),
            response("E", {"0": ["D", "F"]}),
            response("F", {"0": ["D", "E"]}),
        ]
        metrics = compute_metrics_for_questions(names, rows, [0])
        result = detect_communities(names, metrics)
        self.assertEqual(len(result["groups"]), 2)
        self.assertEqual(set(result["groups"][0]["members"] + result["groups"][1]["members"]), set(names))
        self.assertEqual(result["bridges"][0]["weight"], 2.0)
        self.assertGreater(result["modularity"], 0.05)
        self.assertEqual(set(result["membership"]), set(names))
        self.assertEqual(set(result["membership"].values()), {"A1", "A2"})

    def test_detect_communities_reports_isolates_and_no_false_subgroups(self):
        names = ["A", "B", "C", "D"]
        rows = [response("A", {"0": ["B"]}), response("B", {"0": ["A"]})]
        metrics = compute_metrics_for_questions(names, rows, [0])
        result = detect_communities(names, metrics)
        self.assertEqual(result["groups"], [])
        self.assertEqual(result["isolates"], ["C", "D"])
        self.assertEqual(result["status_key"], "no_distinct_groups")
        self.assertNotIn("membership", result)

    def test_detect_communities_handles_empty_graph(self):
        result = detect_communities(["A", "B", "C"], compute_metrics_for_questions(["A", "B", "C"], [], [0]))
        self.assertIsNone(result["modularity"])
        self.assertEqual(result["groups"], [])
        self.assertEqual(result["isolates"], ["A", "B", "C"])
        self.assertEqual(result["status_key"], "no_network_for_groups")



if __name__ == "__main__":
    unittest.main()
