"""Tests for practice turns, with Ollama faked (no model needed)."""
import json
import unittest
from types import SimpleNamespace
from unittest import mock

from backend.app import prompts
from backend.app.services import tutor

SETTINGS = SimpleNamespace(llm_base_url="http://fake", llm_model="qwen3.5:4b", llm_keep_alive="5m")
SOURCES = [{"ref": "S1", "chunk_id": "openjlpt:grammar:x", "jlpt_level": "N5", "text": "語順 rule"}]
HINT = {"attempt_is_correct": False, "error_focus": "word_order",
        "message": "Semak kedudukan kata kerja. Di mana ia patut berada? [S1]"}
CASE = {"intended_meaning_ms": "Saya makan nasi."}


class PracticeTurnTest(unittest.TestCase):
    def setUp(self):
        self.calls = []                     # every request the code sends to the fake Ollama
        self.reply = json.dumps(HINT, ensure_ascii=False)
        self.done_reason = "stop"
        patch = mock.patch("backend.app.ollama_client.call", side_effect=self.fake_ollama)
        patch.start()
        self.addCleanup(patch.stop)

    def fake_ollama(self, base_url, endpoint, payload=None, timeout=300):
        self.calls.append((endpoint, payload))
        if endpoint == "tags":
            return {"models": [{"name": SETTINGS.llm_model, "digest": "llm-digest"}]}
        return {"model": SETTINGS.llm_model, "message": {"content": self.reply},
                "done_reason": self.done_reason, "eval_count": 30, "prompt_eval_count": 900}

    def turn(self, **overrides):
        args = dict(tier=1, intended_meaning="Saya makan nasi.", attempt="私は食べますご飯を。",
                    previous_attempts=[], previous_hint="", sources=SOURCES, seed=None)
        args.update(overrides)
        return tutor.practice_turn(SETTINGS, **args)

    def chat_payload(self):
        return [payload for endpoint, payload in self.calls if endpoint == "chat"][0]

    def test_valid_json_gives_the_fields(self):
        result = self.turn()
        self.assertEqual(result["verdict"], {"attempt_is_correct": False, "judged_by": "llm",
                                             "error_focus": "word_order"})
        self.assertEqual(result["message"], HINT["message"])
        self.assertIsNone(result["corrected_ja"])
        self.assertEqual(result["warnings"], [])

    def test_invalid_json_is_reported_not_raised(self):
        self.reply = "Ini bukan JSON"
        result = self.turn()
        self.assertEqual(result["verdict"]["judged_by"], "unparsed")
        self.assertFalse(result["verdict"]["attempt_is_correct"])
        self.assertEqual(result["message"], "Ini bukan JSON")
        self.assertIn("unparsed_output", result["warnings"])

    def test_bare_source_marker_gets_brackets(self):
        self.reply = json.dumps(dict(HINT, message="Bandingkan dengan contoh S1 dan (S1). Lihat S9."),
                                ensure_ascii=False)
        result = self.turn(tier=2)
        self.assertEqual(result["message"], "Bandingkan dengan contoh [S1] dan [S1]. Lihat S9.")
        self.assertNotIn("No [S1]-style source markers. Review the answer's grounding.", result["warnings"])

    def test_brief_tier_1_hint_keeps_only_its_first_sentence(self):
        long = "Semak semula bahagian selepas kata nama '学校'. Kata kerja mesti di hujung ayat."
        self.reply = json.dumps(dict(HINT, message=long), ensure_ascii=False)
        brief = self.turn(tier=1, brief=True)
        self.assertEqual(brief["message"], "Semak semula bahagian selepas kata nama '学校'.")
        self.assertIn("Kata kerja mesti", brief["raw_output"])        # the full reply is kept
        self.assertEqual(self.turn(tier=1)["message"], long)            # normal Tier 1: unchanged
        self.assertEqual(self.turn(tier=2, brief=True)["message"], long)  # only Tier 1 fades

    def test_brief_hint_does_not_cut_a_correct_verdict(self):
        text = "Betul. Ayat anda sudah tepat."
        self.reply = json.dumps(dict(HINT, attempt_is_correct=True, error_focus="none", message=text),
                                ensure_ascii=False)
        self.assertEqual(self.turn(tier=1, brief=True)["message"], text)

    def test_first_sentence(self):
        for text, expected in [("Satu. Dua.", "Satu."), ("Tiada titik", "Tiada titik"),
                               ("Mengapa? Sebab.", "Mengapa?"), ("[S1] ok.", "[S1] ok."),
                               ("Lihat 3.5 kali. Dua.", "Lihat 3.5 kali.")]:
            with self.subTest(text=text):
                self.assertEqual(tutor.first_sentence(text), expected)

    def test_bracket_markers_leaves_other_text(self):
        self.assertEqual(tutor.bracket_markers("[S1] MS2 S1x S2", 3), "[S1] MS2 S1x [S2]")

    def test_case_focus_reaches_the_prompt(self):
        self.turn(case_focus={"error_category": "particle", "note": "n"})
        system = self.chat_payload()["messages"][0]["content"]
        self.assertIn(prompts.CASE_FOCUS_LINE, system)

    def test_truncated_reply_is_warned(self):
        self.done_reason = "length"
        self.assertIn("generation_truncated", self.turn()["warnings"])

    def test_tier_3_returns_corrected_sentence(self):
        self.reply = json.dumps(dict(HINT, corrected_ja="私はご飯を食べます。",
                                     translation_ms="Saya makan nasi."), ensure_ascii=False)
        result = self.turn(tier=3)
        self.assertEqual(result["corrected_ja"], "私はご飯を食べます。")

    def test_request_shape(self):
        self.turn(tier=2)
        payload = self.chat_payload()
        self.assertIs(payload["think"], False)                       # top level
        self.assertEqual(payload["format"], prompts.tier_schema(2))  # top level
        self.assertEqual(payload["options"]["num_predict"], 384)     # Tier 2 limit
        self.assertNotIn("seed", payload["options"])

    def test_seed_goes_inside_options_when_given(self):
        self.turn(seed=42)
        self.assertEqual(self.chat_payload()["options"]["seed"], 42)

    def test_tier_3_shows_the_reference_not_the_model_sentence(self):
        self.reply = json.dumps(dict(HINT, corrected_ja="私は椅子の上にいます。",
                                     translation_ms="Saya di atas kerusi."), ensure_ascii=False)
        reply = self.turn(tier=3, reference_ja="私はいすに座ります。")
        self.assertEqual(reply["corrected_ja"], "私はいすに座ります。")
        self.assertIn("model_sentence_replaced_by_reference", reply["warnings"])

    def test_tier_3_without_reference_keeps_the_model_sentence(self):
        self.reply = json.dumps(dict(HINT, corrected_ja="私はご飯を食べます。",
                                     translation_ms="Saya makan nasi."), ensure_ascii=False)
        self.assertEqual(self.turn(tier=3)["corrected_ja"], "私はご飯を食べます。")

    def test_known_wrong_sends_a_false_only_schema(self):
        self.turn(known_wrong=True)
        verdict = self.chat_payload()["format"]["properties"]["attempt_is_correct"]
        self.assertEqual(verdict["enum"], [False])

    def test_known_wrong_overrides_a_correct_verdict(self):
        self.reply = json.dumps(dict(HINT, attempt_is_correct=True), ensure_ascii=False)
        verdict = self.turn(known_wrong=True)["verdict"]
        self.assertFalse(verdict["attempt_is_correct"])
        self.assertEqual(verdict["judged_by"], "case")
        self.assertTrue(verdict["llm_said_correct"])   # what the model said is kept

    def test_deterministic_solved_in_english(self):
        self.assertEqual(tutor.deterministic_solved(CASE, "en")["message"], prompts.CONFIRM_REFERENCE_EN)
        self.assertEqual(tutor.deterministic_solved(CASE)["message"], prompts.CONFIRM_REFERENCE_MS)

    def test_deterministic_solved_makes_no_model_call(self):
        result = tutor.deterministic_solved(CASE)
        self.assertEqual(self.calls, [])
        self.assertEqual(result["verdict"]["judged_by"], "reference")
        self.assertEqual(set(result), set(self.turn()))  # same keys as a model reply


class ParseTierReplyTest(unittest.TestCase):
    def test_wrong_type_is_rejected(self):
        text = json.dumps(dict(HINT, attempt_is_correct="no"))
        self.assertIsNone(tutor.parse_tier_reply(text, 1))

    def test_unknown_error_focus_is_rejected(self):
        text = json.dumps(dict(HINT, error_focus="spelling"))
        self.assertIsNone(tutor.parse_tier_reply(text, 1))

    def test_tier_3_needs_corrected_sentence(self):
        self.assertIsNone(tutor.parse_tier_reply(json.dumps(HINT), 3))

CASE_01 = {"intended_meaning_ms": "Saya makan nasi.",
           "accepted_answers_ja": ["私はご飯を食べます。"], "leak_patterns_ja": None}
LEAK = dict(HINT, message="Ayat yang betul: 私はご飯を食べます。 [S1]")


class GuardedTurnTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.replies = []                   # one reply per chat call, in order
        patch = mock.patch("backend.app.ollama_client.call", side_effect=self.fake_ollama)
        patch.start()
        self.addCleanup(patch.stop)

    def fake_ollama(self, base_url, endpoint, payload=None, timeout=300):
        self.calls.append((endpoint, payload))
        if endpoint == "tags":
            return {"models": [{"name": SETTINGS.llm_model, "digest": "llm-digest"}]}
        content = json.dumps(self.replies.pop(0), ensure_ascii=False)
        return {"model": SETTINGS.llm_model, "message": {"content": content},
                "done_reason": "stop", "eval_count": 30, "prompt_eval_count": 900}

    def guarded(self, case=CASE_01, tier=1, **extra):
        return tutor.guarded_turn(
            SETTINGS, case, tier=tier, intended_meaning="Saya makan nasi.",
            attempt="私は食べますご飯を。", previous_attempts=[], previous_hint="", sources=SOURCES,
            **extra)

    def chat_count(self):
        return sum(1 for endpoint, _ in self.calls if endpoint == "chat")

    def test_clean_reply_needs_one_call(self):
        self.replies = [HINT]
        guard = self.guarded()["guard"]
        self.assertTrue(guard["leak_checked"])
        self.assertFalse(guard["leak_detected"])
        self.assertEqual(self.chat_count(), 1)

    def test_leak_then_clean_is_regenerated_strictly(self):
        self.replies = [LEAK, HINT]
        reply = self.guarded()
        self.assertTrue(reply["guard"]["regenerated"])
        self.assertFalse(reply["guard"]["replaced"])
        self.assertEqual(reply["message"], HINT["message"])
        second_system = [p for e, p in self.calls if e == "chat"][1]["messages"][0]["content"]
        self.assertIn(prompts.STRICT_LINE, second_system)

    def test_two_leaks_use_the_neutral_hint(self):
        self.replies = [LEAK, LEAK]
        reply = self.guarded()
        self.assertTrue(reply["guard"]["replaced"])
        self.assertEqual(reply["message"], prompts.NEUTRAL_HINT_MS)
        self.assertEqual(self.chat_count(), 2)

    def test_two_leaks_in_english_use_the_english_neutral_hint(self):
        self.replies = [LEAK, LEAK]
        reply = self.guarded(explain_lang="en")
        self.assertEqual(reply["message"], prompts.NEUTRAL_HINT_EN)

    def test_item_without_case_is_not_checked(self):
        self.replies = [LEAK]
        reply = self.guarded(case=None)
        self.assertFalse(reply["guard"]["leak_checked"])
        self.assertEqual(self.chat_count(), 1)
        
if __name__ == "__main__":
    unittest.main()