"""Tests for the practice prompts (no Ollama needed)."""
import unittest
import json

from backend.app import prompts


class TierSchemaTest(unittest.TestCase):
    def test_hint_tiers_have_no_corrected_sentence(self):
        for tier in (1, 2):
            props = prompts.tier_schema(tier)["properties"]
            self.assertNotIn("corrected_ja", props)
            self.assertNotIn("translation_ms", props)

    def test_tier_3_has_corrected_sentence(self):
        schema = prompts.tier_schema(3)
        self.assertIn("corrected_ja", schema["properties"])
        self.assertIn("translation_ms", schema["required"])

    def test_verdict_comes_first(self):
        self.assertEqual(list(prompts.tier_schema(1)["properties"])[0], "attempt_is_correct")

    def test_tier_3_writes_the_sentence_before_the_message(self):
        keys = list(prompts.tier_schema(3)["properties"])
        self.assertLess(keys.index("corrected_ja"), keys.index("message"))
        self.assertEqual(prompts.tier_schema(3)["required"], keys)

    def test_error_focus_allows_none(self):
        enum = prompts.tier_schema(1)["properties"]["error_focus"]["enum"]
        self.assertIn("none", enum)

    def test_known_wrong_allows_only_a_false_verdict(self):
        self.assertEqual(prompts.tier_schema(1, known_wrong=True)["properties"]["attempt_is_correct"],
                         {"type": "boolean", "enum": [False]})
        self.assertNotIn("enum", prompts.tier_schema(1)["properties"]["attempt_is_correct"])

    def test_unknown_tier_is_rejected(self):
        with self.assertRaises(ValueError):
            prompts.tier_schema(4)

SOURCES = [{"ref": "S1", "chunk_id": "openjlpt:grammar:x", "jlpt_level": "N5", "text": "語順 rule"}]


def build(**overrides):
    args = dict(tier=1, intended_meaning="Saya makan nasi.", attempt="私は食べますご飯を。",
                previous_attempts=[], previous_hint="", sources=SOURCES)
    args.update(overrides)
    return prompts.practice_messages(**args)


class PracticeMessagesTest(unittest.TestCase):
    def test_only_current_tier_instruction_is_sent(self):
        system = build(tier=1)[0]["content"]
        self.assertIn(prompts.TIER_INSTRUCTIONS[1], system)
        self.assertNotIn(prompts.TIER_INSTRUCTIONS[3], system)

    def test_user_message_is_json_with_expected_keys(self):
        data = json.loads(build()[1]["content"])
        self.assertEqual(set(data), {"tier", "intended_meaning", "learner_attempt",
                                     "likely_grammar_points", "previous_attempts",
                                     "previous_hint", "reference_data"})
        self.assertEqual(data["reference_data"][0]["reference"], "S1")

    def test_reference_answer_only_for_case_items(self):
        self.assertNotIn("reference_answer", json.loads(build()[1]["content"]))

    def test_case_focus_only_for_case_items(self):
        system, user = (m["content"] for m in build())
        self.assertNotIn(prompts.CASE_FOCUS_LINE, system)
        self.assertNotIn("error_category", json.loads(user))
        focus = {"error_category": "copula", "note": "Polite Japanese needs です."}
        system, user = (m["content"] for m in build(case_focus=focus))
        self.assertIn(prompts.CASE_FOCUS_LINE, system)
        data = json.loads(user)
        self.assertEqual(data["error_category"], "copula")
        # The note can contain the answer, so Tiers 1-2 never see it.
        self.assertNotIn("case_note", data)
        self.assertNotIn(prompts.CASE_NOTE_LINE, system)
        system, user = (m["content"] for m in build(tier=3, case_focus=focus))
        self.assertIn(prompts.CASE_NOTE_LINE, system)
        self.assertEqual(json.loads(user)["case_note"], "Polite Japanese needs です.")

    def test_every_error_type_is_explained(self):
        system = build()[0]["content"]
        for focus in prompts.ERROR_FOCUS:
            self.assertIn(f"- {focus}:", system)

    def test_tier_2_requires_a_source_marker(self):
        self.assertIn("WAJIB", build(tier=2)[0]["content"])
        hint = build(tier=1, reference_ja="私はご飯を食べます。")
        self.assertEqual(json.loads(hint[1]["content"])["reference_answer"], "私はご飯を食べます。")
        self.assertIn(prompts.REFERENCE_HINT_LINE, hint[0]["content"])      # keep it secret
        full = build(tier=3, reference_ja="私はご飯を食べます。")[0]["content"]
        self.assertIn(prompts.REFERENCE_FULL_LINE, full)                    # copy it at Tier 3
        self.assertNotIn(prompts.REFERENCE_HINT_LINE, full)

    def test_grammar_points_are_sent_in_order(self):
        data = json.loads(build(grammar_points=["です (copula desu)", "は (topic particle)"])[1]["content"])
        self.assertEqual(data["likely_grammar_points"], ["です (copula desu)", "は (topic particle)"])
        self.assertEqual(json.loads(build()[1]["content"])["likely_grammar_points"], [])

    def test_long_previous_hint_is_cut(self):
        data = json.loads(build(previous_hint="a" * 500)[1]["content"])
        self.assertEqual(len(data["previous_hint"]), prompts.MAX_HINT_CHARS)

    def test_english_adds_english_line(self):
        self.assertIn(prompts.ENGLISH_LINE, build(explain_lang="en")[0]["content"])
        self.assertNotIn(prompts.ENGLISH_LINE, build()[0]["content"])

    def test_english_replaces_the_answer_in_malay_line(self):
        english = build(explain_lang="en")[0]["content"]
        self.assertNotIn(prompts.MALAY_ANSWER_LINE, english)
        self.assertIn(prompts.ENGLISH_ANSWER_LINE, english)
        self.assertIn(prompts.MALAY_ANSWER_LINE, build()[0]["content"])

    def test_english_tier_1_gets_english_example_hints(self):
        self.assertIn(prompts.TIER1_EXAMPLES_MS, prompts.TIER_INSTRUCTIONS[1])  # still matches
        english = build(tier=1, explain_lang="en")[0]["content"]
        self.assertNotIn(prompts.TIER1_EXAMPLES_MS, english)
        self.assertIn(prompts.TIER1_EXAMPLES_EN, english)
        self.assertIn(prompts.TIER1_EXAMPLES_MS, build(tier=1)[0]["content"])

    def test_brief_shortens_only_the_tier_1_hint(self):
        brief = build(tier=1, brief=True)[0]["content"]
        self.assertIn(prompts.TIER1_BRIEF_INSTRUCTION, brief)
        self.assertNotIn(prompts.TIER_INSTRUCTIONS[1], brief)
        self.assertIn(prompts.TIER_INSTRUCTIONS[1], build(tier=1)[0]["content"])
        for tier in (2, 3):
            with self.subTest(tier=tier):
                self.assertEqual(build(tier=tier, brief=True), build(tier=tier))

    def test_english_brief_hint_gets_english_examples(self):
        self.assertIn(prompts.TIER1_BRIEF_EXAMPLES_MS, prompts.TIER1_BRIEF_INSTRUCTION)
        english = build(tier=1, brief=True, explain_lang="en")[0]["content"]
        self.assertNotIn(prompts.TIER1_BRIEF_EXAMPLES_MS, english)
        self.assertIn(prompts.TIER1_BRIEF_EXAMPLES_EN, english)

    def test_english_tier_2_compares_with_english(self):
        self.assertIn(prompts.COMPARE_MS, prompts.TIER_INSTRUCTIONS[2])  # still matches
        english = build(tier=2, explain_lang="en")[0]["content"]
        self.assertNotIn(prompts.COMPARE_MS, english)
        self.assertIn(prompts.COMPARE_EN, english)
        self.assertIn(prompts.COMPARE_MS, build(tier=2)[0]["content"])

    def test_english_snapshot_ends_with_reply_language(self):
        data = json.loads(build(explain_lang="en")[1]["content"])
        self.assertEqual(list(data)[-1], "reply_language")
        self.assertEqual(data["reply_language"], "English")
        self.assertNotIn("reply_language", json.loads(build()[1]["content"]))

    def test_wa_spot_points_at_the_particle_and_gives_the_rule_from_tier_2(self):
        tier1 = build(tier=1, wa_spot="私わ")
        self.assertIn(prompts.wa_spot_line("私わ"), tier1[0]["content"])
        self.assertNotIn(prompts.WA_RULE_LINE, tier1[0]["content"])   # Hint 1 must not name は
        self.assertEqual(json.loads(tier1[1]["content"])["detected_error"],
                         {"error_category": "particle", "location": "私わ"})
        self.assertIn(prompts.WA_RULE_LINE, build(tier=2, wa_spot="私わ")[0]["content"])
        self.assertNotIn("Sistem telah mengesan", build()[0]["content"])
        self.assertNotIn("detected_error", json.loads(build()[1]["content"]))

    def test_reply_language_stays_last_with_a_wa_spot(self):
        data = json.loads(build(explain_lang="en", wa_spot="私わ")[1]["content"])
        self.assertEqual(list(data)[-2:], ["detected_error", "reply_language"])

    def test_english_tier_3_keeps_the_malay_translation(self):
        self.assertIn(prompts.TRANSLATION_MS_LINE, build(tier=3, explain_lang="en")[0]["content"])
        self.assertNotIn(prompts.TRANSLATION_MS_LINE, build(tier=1, explain_lang="en")[0]["content"])
        self.assertNotIn(prompts.TRANSLATION_MS_LINE, build(tier=3)[0]["content"])

    def test_english_ask_prompt_swaps_the_answer_line(self):
        english = prompts.system_prompt("en")
        self.assertNotIn(prompts.MALAY_ANSWER_LINE, english)
        self.assertIn(prompts.ENGLISH_ANSWER_LINE, english)
        self.assertTrue(english.endswith(prompts.ENGLISH_LINE))

    def test_strict_adds_strict_line(self):
        self.assertIn(prompts.STRICT_LINE, build(strict=True)[0]["content"])
        self.assertNotIn(prompts.STRICT_LINE, build()[0]["content"])

    def test_known_wrong_adds_its_line(self):
        self.assertIn(prompts.KNOWN_WRONG_LINE, build(known_wrong=True)[0]["content"])
        self.assertNotIn(prompts.KNOWN_WRONG_LINE, build()[0]["content"])


if __name__ == "__main__":
    unittest.main()