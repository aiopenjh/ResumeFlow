import unittest
from langgraph.checkpoint.memory import InMemorySaver
from review.demos import DEMO_INPUTS
from review.graph import build_graph

class GraphTests(unittest.TestCase):
    def setUp(self):
        self.graph = build_graph(DEMO_INPUTS)

    def test_three_paths(self):
        for case, expected in {
            "in_band": ("advance", 0, True),
            "negotiable": ("conditional", 1, True),
            "unresolved": ("human_review", 2, False),
        }.items():
            with self.subTest(case=case):
                result = self.graph.invoke({"candidate_id": case})
                self.assertEqual((result["outcome"], result["reconciliation_attempts"],
                                  result["is_consensus"]), expected)
                self.assertEqual(result["history"].count("verify"), 1)
                self.assertEqual(result["history"].count("reconcile"), expected[1])
                self.assertEqual(result["history"].count("tech_reply"), expected[1] + 1)
                self.assertEqual(result["history"].count("hr_reply"), expected[1] + 1)
                self.assertEqual(result["history"].count("finish"), 1)
                self.assertIn("상대 근거 검토", result["tech_reply"]["reason"])

    def test_checkpoints_are_isolated_in_memory(self):
        graph = build_graph(DEMO_INPUTS, checkpointer=InMemorySaver())
        for key, case, expected in (("a", "unresolved", "human_review"), ("b", "in_band", "advance")):
            config = {"configurable": {"thread_id": key}}
            graph.invoke({"candidate_id": case}, config)
            self.assertEqual(graph.get_state(config).values["outcome"], expected)
        self.assertEqual(graph.get_state({"configurable": {"thread_id": "a"}}).values["outcome"],
                         "human_review")
