"""API tests with Ollama and the grammar index faked: no model or index needed."""
from contextlib import closing
import dataclasses
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib import error

from fastapi.testclient import TestClient

from backend.app import main, prompts
from backend.app.services import level, precheck, store

FAKE_INFO = {
    "config": {"model": "embeddinggemma:300m", "format": "embeddinggemma-retrieval-v1"},
    "complete": True,
    "dimensions": 3,
}


def fake_entry(name, level, vector):
    return {
        "id": f"openjlpt:grammar:{name}",
        "text": f"Grammar: {name}",
        "metadata": {"jlpt_level": level, "pattern": name, "source_url": "https://example.com"},
        "vector": vector,
    }


# Tiny 3-number vectors instead of 768. The fake question vector is [1, 0, 0],
# so "wa" (same direction) must always rank first.
FAKE_ENTRIES = [
    fake_entry("wa", "N5", [1.0, 0.0, 0.0]),
    fake_entry("o", "N5", [0.6, 0.8, 0.0]),
    fake_entry("kara", "N4", [0.0, 0.0, 1.0]),
]
# Ollama reports durations in nanoseconds: 5 ms, 1500 ms, 3000 ms.
FAKE_TIMINGS = {
    "prompt_eval_count": 300,
    "load_duration": 5_000_000,
    "prompt_eval_duration": 1_500_000_000,
    "eval_duration": 3_000_000_000,
}

# Fake model replies for the practice endpoints (JSON, like the real structured output).
REWRITE_REPLY = json.dumps({"grammar_points": [
    {"category": "word_order", "pattern": "語順", "name_en": "verb at the end"}]}, ensure_ascii=False)
HINT = {"attempt_is_correct": False, "error_focus": "word_order",
        "message": "Semak kedudukan kata kerja. Di mana ia patut berada?"}
TIER3_FIELDS = {"corrected_ja": "私はご飯を食べます。", "translation_ms": "Saya makan nasi."}


class ApiTest(unittest.TestCase):
    def setUp(self):
        # Write logs to a temporary folder, never to the real data/app/tutor.sqlite3.
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.db_path = Path(self.tmp.name) / "tutor.sqlite3"
        self.settings = dataclasses.replace(
            main.settings,
            app_db_path=self.db_path,
            extra_index_path=Path(self.tmp.name) / "no_extra_index.sqlite3",
            # No model here, so the BERT level check is "unavailable" unless a test fakes it.
            classifier_dir=Path(self.tmp.name) / "no_model",
        )

        # Every request the app sends to Ollama is recorded here instead of being sent.
        self.ollama_calls = []
        self.chat_timings = dict(FAKE_TIMINGS)  # a test can set {} to fake "no timings"
        self.practice_reply = dict(HINT)        # what the fake model says to a tier prompt
        self.practice_down = False              # True: the tier call fails like Ollama closed
        patches = [
            mock.patch.object(main, "settings", self.settings),
            mock.patch("backend.app.rag_adapter.load_index", return_value=(FAKE_INFO, FAKE_ENTRIES)),
            mock.patch("backend.app.rag_adapter.embed_question", return_value=[1.0, 0.0, 0.0]),
            mock.patch("backend.app.ollama_client.call", side_effect=self.fake_ollama),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

        # Entering the client runs lifespan (index load + init_db), like a real server start.
        self.client = TestClient(main.app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def fake_ollama(self, base_url, endpoint, payload=None, timeout=300):
        self.ollama_calls.append((endpoint, payload))
        if endpoint == "tags":
            return {"models": [
                {"name": self.settings.llm_model, "model": self.settings.llm_model, "digest": "llm-digest"},
                {"name": "embeddinggemma:300m", "model": "embeddinggemma:300m", "digest": "embed-digest"},
            ]}
        if endpoint == "chat":
            content = "Partikel wa menandakan topik [S1]."         # /api/ask (no JSON format)
            properties = payload.get("format", {}).get("properties", {})
            if "grammar_points" in properties:                       # query rewriting
                content = REWRITE_REPLY
            elif "attempt_is_correct" in properties:                 # a practice tier
                if self.practice_down:
                    raise error.URLError("connection refused")
                reply = dict(self.practice_reply)
                if "corrected_ja" in properties:                     # Tier 3 schema
                    reply.update(TIER3_FIELDS)
                content = json.dumps(reply, ensure_ascii=False)
            return {
                "model": self.settings.llm_model,
                "message": {"role": "assistant", "content": content},
                "done_reason": "stop",
                "eval_count": 12,
                **self.chat_timings,
            }
        raise AssertionError(f"Unexpected Ollama endpoint: {endpoint}")

    # ---------- /api/health ----------

    def test_health_is_ok_with_fake_ollama_and_index(self):
        data = self.client.get("/api/health").json()
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["index"]["entries"], 3)
        self.assertTrue(data["ollama"]["models"][self.settings.llm_model]["installed"])

    # ---------- /api/search ----------

    def test_search_ranks_closest_entry_first(self):
        response = self.client.post("/api/search", json={"query": "wa?", "level": "N5", "top_k": 2})
        self.assertEqual(response.status_code, 200)
        hits = response.json()["hits"]
        self.assertEqual([h["chunk_id"] for h in hits], ["openjlpt:grammar:wa", "openjlpt:grammar:o"])
        self.assertEqual(hits[0]["ref"], "S1")
        self.assertNotIn("vector", hits[0])  # vectors must never reach the browser

    def test_search_at_or_below_includes_easier_levels(self):
        response = self.client.post(
            "/api/search", json={"query": "x", "level": "N4", "level_mode": "at_or_below"})
        data = response.json()
        self.assertEqual(data["level_filter"], ["N5", "N4"])
        self.assertEqual(len(data["hits"]), 3)

    def test_search_rejects_bad_input(self):
        for body in ({"query": "x", "level": "N9"},
                     {"query": "x", "top_k": 21},
                     {"query": "   "}):
            with self.subTest(body=body):
                self.assertEqual(self.client.post("/api/search", json=body).status_code, 422)

    def test_search_with_no_matching_level_is_404(self):
        response = self.client.post("/api/search", json={"query": "x", "level": "N1"})
        self.assertEqual(response.status_code, 404)

    def test_ollama_down_gives_503(self):
        with mock.patch("backend.app.rag_adapter.embed_question",
                        side_effect=error.URLError("connection refused")):
            response = self.client.post("/api/search", json={"query": "x"})
        self.assertEqual(response.status_code, 503)

    # ---------- /api/ask ----------

    def test_ask_sends_think_at_top_level_to_api_chat(self):
        response = self.client.post("/api/ask", json={"question": "Apakah wa?", "level": "N5"})
        self.assertEqual(response.status_code, 200)

        chat_payloads = [payload for endpoint, payload in self.ollama_calls if endpoint == "chat"]
        self.assertEqual(len(chat_payloads), 1)  # exactly one LLM call, to /api/chat
        payload = chat_payloads[0]
        self.assertIs(payload["think"], False)         # rule 2: top level
        self.assertNotIn("think", payload["options"])  # ... and NOT inside options
        self.assertEqual(payload["keep_alive"], self.settings.llm_keep_alive)
        self.assertEqual(payload["options"]["num_predict"], 512)

    def test_ask_returns_answer_sources_and_no_warnings(self):
        data = self.client.post("/api/ask", json={"question": "Apakah wa?", "level": "N5"}).json()
        self.assertIn("[S1]", data["answer"])
        self.assertEqual(data["sources"][0]["chunk_id"], "openjlpt:grammar:wa")
        self.assertEqual(data["warnings"], [])
        self.assertEqual(data["model_digest"], "llm-digest")
        self.assertTrue(data["item_id"])

    def test_ask_is_logged_to_sqlite(self):
        item_id = self.client.post("/api/ask", json={"question": "Apakah wa?"}).json()["item_id"]
        with closing(sqlite3.connect(self.db_path)) as db:
            rows = db.execute("SELECT event, learner_text FROM turns WHERE item_id = ?",
                              (item_id,)).fetchall()
        self.assertEqual(rows, [("ask", "Apakah wa?")])

    def test_ask_allows_at_most_3_sources(self):
        response = self.client.post("/api/ask", json={"question": "x", "top_k": 4})
        self.assertEqual(response.status_code, 422)

    def test_ask_reports_ollama_timings_in_ms(self):
        data = self.client.post("/api/ask", json={"question": "Apakah wa?"}).json()
        self.assertEqual(data["timing_ms"]["llm_load"], 5)
        self.assertEqual(data["timing_ms"]["llm_prompt_eval"], 1500)
        self.assertEqual(data["timing_ms"]["llm_eval"], 3000)
        self.assertEqual(data["prompt_eval_count"], 300)

    def test_ask_works_when_ollama_sends_no_timings(self):
        self.chat_timings = {}
        response = self.client.post("/api/ask", json={"question": "Apakah wa?"})
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["timing_ms"]["llm_load"])

    # ---------- /api/eval/cases ----------
    def test_eval_cases_lists_all_ten(self):
        response = self.client.get("/api/eval/cases")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 10)

    def test_eval_case_by_id(self):
        data = self.client.get("/api/eval/cases/case-04").json()
        self.assertEqual(data["learner_input_ja"], "私は図書館に勉強します。")

    def test_unknown_eval_case_is_404(self):
        response = self.client.get("/api/eval/cases/case-99")
        self.assertEqual(response.status_code, 404)

    def test_eval_config_gives_the_fixed_seed_and_n5(self):
        data = self.client.get("/api/eval/config").json()
        self.assertEqual(data, {"seed": main.settings.eval_seed, "learner_level": "N5",
                                "top_k": 3, "level_mode": "at_or_below"})

    # ---------- /api/practice/start ----------

    def start(self, **body):
        return self.client.post("/api/practice/start", json=body)

    def chat_calls(self):
        return [payload for endpoint, payload in self.ollama_calls if endpoint == "chat"]

    def test_wrong_attempt_gets_tier_1_hint_with_sources(self):
        response = self.start(intended_meaning="Saya makan nasi.", attempt_ja="私は食べますご飯を。")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual((data["status"], data["tier"], data["tier_label"]),
                         ("in_progress", 1, "Petunjuk 1"))
        self.assertEqual(data["verdict"]["judged_by"], "llm")
        self.assertEqual(data["message"], HINT["message"])
        self.assertIsNone(data["sentence"])          # no corrected sentence at Tier 1
        self.assertTrue(data["sources"])
        self.assertEqual(data["retrieval"]["grammar_points"], ["語順 (verb at the end)"])
        self.assertEqual(len(self.chat_calls()), 2)  # query rewriting + Tier 1

    def test_accepted_answer_is_solved_without_the_model(self):
        response = self.start(case_id="case-01", attempt_ja="私はご飯を食べます。")
        data = response.json()
        self.assertEqual((data["status"], data["tier"]), ("solved", 0))
        self.assertEqual(data["generated_by"], "deterministic")
        self.assertEqual(data["verdict"]["judged_by"], "reference")
        self.assertEqual(data["sentence"]["ja"], "私はご飯を食べます。")
        self.assertTrue(data["sentence"]["romaji"])
        self.assertEqual(self.chat_calls(), [])      # zero chat calls

    def test_model_saying_correct_solves_free_practice_at_tier_0(self):
        self.practice_reply = dict(HINT, attempt_is_correct=True, error_focus="none",
                                   message="Betul!")
        data = self.start(intended_meaning="Saya makan nasi.", attempt_ja="私はご飯を食べます。").json()
        self.assertEqual((data["status"], data["tier"], data["tier_label"]), ("solved", 0, None))
        self.assertEqual(data["verdict"]["judged_by"], "llm")

    def test_case_sentence_stays_wrong_even_if_model_says_correct(self):
        self.practice_reply = dict(HINT, attempt_is_correct=True)
        data = self.start(case_id="case-01").json()   # meaning + attempt come from the case
        self.assertEqual((data["status"], data["tier"]), ("in_progress", 1))
        self.assertEqual(data["verdict"]["judged_by"], "case")
        self.assertTrue(data["verdict"]["llm_said_correct"])
        self.assertIn(prompts.KNOWN_WRONG_LINE, self.chat_calls()[-1]["messages"][0]["content"])
        self.assertTrue(data["guard"]["leak_checked"])

    def test_turn_and_item_are_saved(self):
        data = self.start(case_id="case-01").json()
        item = store.get_item(self.db_path, data["item_id"])
        self.assertEqual((item["status"], item["tier"]), ("in_progress", 1))
        self.assertEqual(item["session"]["mode"], "evaluation")
        self.assertEqual(len(item["turns"]), 1)
        self.assertEqual(item["turns"][0]["verdict"]["judged_by"], "case")

    def test_unknown_case_or_session_is_404(self):
        self.assertEqual(self.start(case_id="case-99").status_code, 404)
        self.assertEqual(self.start(case_id="case-01", session_id="nope").status_code, 404)

    def test_start_without_texts_or_case_is_422(self):
        self.assertEqual(self.start(intended_meaning="Saya makan nasi.").status_code, 422)
        self.assertEqual(self.start(intended_meaning="Saya makan nasi.", attempt_ja="  ").status_code, 422)

    def test_failed_generation_is_logged_and_tier_does_not_move(self):
        self.practice_down = True
        response = self.start(case_id="case-01")
        self.assertEqual(response.status_code, 503)
        with closing(sqlite3.connect(self.db_path)) as db:
            item_id, status, tier = db.execute("SELECT id, status, tier FROM items").fetchone()
        self.assertEqual((status, tier), ("new", 0))
        turn = store.get_item(self.db_path, item_id)["turns"][0]
        self.assertIn("Ollama", turn["response"]["error"])

    # ---------- /api/practice/{item_id}/turn and GET ----------

    def turn(self, item_id, **body):
        return self.client.post(f"/api/practice/{item_id}/turn", json=body)

    def test_help_twice_goes_to_tier_3_and_reveals_the_sentence(self):
        item_id = self.start(intended_meaning="Saya makan nasi.", attempt_ja="私は食べますご飯を。").json()["item_id"]
        second = self.turn(item_id, event="help").json()
        self.assertEqual((second["status"], second["tier"], second["tier_label"]),
                         ("in_progress", 2, "Petunjuk 2"))
        self.assertEqual(second["verdict"]["judged_by"], "not_judged")
        self.assertIsNone(second["sentence"])
        third = self.turn(item_id, event="help").json()
        self.assertEqual((third["status"], third["tier"]), ("revealed", 3))
        self.assertEqual(third["sentence"]["ja"], "私はご飯を食べます。")
        self.assertEqual(third["sentence"]["ms"], "Saya makan nasi.")
        self.assertTrue(third["sentence"]["romaji"])
        self.assertEqual(third["sources"], second["sources"])   # pinned for the whole item

    def test_turn_sends_previous_attempts_and_last_hint(self):
        item_id = self.start(intended_meaning="Saya makan nasi.", attempt_ja="私は食べますご飯を。").json()["item_id"]
        self.turn(item_id, event="attempt", attempt_ja="私はご飯食べます。")
        snapshot = json.loads(self.chat_calls()[-1]["messages"][1]["content"])
        self.assertEqual(snapshot["tier"], 2)
        self.assertEqual(snapshot["learner_attempt"], "私はご飯食べます。")
        self.assertEqual(snapshot["previous_attempts"], ["私は食べますご飯を。"])
        self.assertEqual(snapshot["previous_hint"], HINT["message"])
        self.assertEqual(snapshot["likely_grammar_points"], ["語順 (verb at the end)"])  # from start

    # ---------- fixed checks before the model: romaji and わ for the topic particle ----------

    def test_romaji_start_is_422_with_no_model_call_and_nothing_saved(self):
        response = self.start(intended_meaning="Saya makan nasi.", attempt_ja="gohan wo tabemasu")
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"], precheck.NEED_JAPANESE)
        self.assertEqual(self.chat_calls(), [])
        with closing(sqlite3.connect(self.db_path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM items").fetchone()[0], 0)

    def test_romaji_turn_is_422_and_the_tier_stays(self):
        item_id = self.start(intended_meaning="Saya makan nasi.", attempt_ja="私は食べますご飯を。").json()["item_id"]
        calls = len(self.chat_calls())
        response = self.turn(item_id, event="attempt", attempt_ja="watashi wa gohan wo tabemasu")
        self.assertEqual(response.status_code, 422)
        self.assertEqual(len(self.chat_calls()), calls)
        item = self.client.get(f"/api/practice/{item_id}").json()
        self.assertEqual((item["tier"], len(item["turns"])), (1, 1))

    def test_wa_for_topic_aims_the_hint_at_the_particle(self):
        self.practice_reply = dict(HINT, attempt_is_correct=True)   # the model would accept it
        data = self.start(intended_meaning="Saya makan nasi.", attempt_ja="私わご飯を食べます。").json()
        self.assertEqual((data["status"], data["tier"]), ("in_progress", 1))   # still wrong
        self.assertEqual(data["verdict"]["judged_by"], "rule")
        self.assertIn(precheck.WA_GRAMMAR_POINT, data["retrieval"]["grammar_points"])
        tier_call = self.chat_calls()[-1]
        self.assertIn(prompts.wa_spot_line("私わ"), tier_call["messages"][0]["content"])
        self.assertEqual(json.loads(tier_call["messages"][1]["content"])["detected_error"]["location"], "私わ")
        self.assertEqual(tier_call["format"]["properties"]["attempt_is_correct"]["enum"], [False])

    def test_correct_wa_words_are_not_flagged(self):
        self.start(intended_meaning="Saya faham bahasa Jepun.", attempt_ja="日本語がわかります。")
        self.assertNotIn("Sistem telah mengesan", self.chat_calls()[-1]["messages"][0]["content"])

    # ---------- explanation language follows the learner's input ----------

    def tier_system_prompt(self):
        return self.chat_calls()[-1]["messages"][0]["content"]

    def test_english_meaning_gets_english_hints(self):
        data = self.start(intended_meaning="I eat rice.", attempt_ja="私は食べますご飯を。").json()
        self.assertEqual(data["retrieval"]["explain_lang"], "en")
        self.assertIn(prompts.ENGLISH_LINE, self.tier_system_prompt())

    def test_malay_meaning_gets_malay_hints(self):
        data = self.start(intended_meaning="Saya makan nasi.", attempt_ja="私は食べますご飯を。").json()
        self.assertEqual(data["retrieval"]["explain_lang"], "ms")
        self.assertNotIn(prompts.ENGLISH_LINE, self.tier_system_prompt())

    def test_chosen_language_overrides_the_meaning(self):
        data = self.start(intended_meaning="I eat rice.", attempt_ja="私は食べますご飯を。",
                          explain_lang="ms").json()
        self.assertEqual(data["retrieval"]["explain_lang"], "ms")
        self.assertNotIn(prompts.ENGLISH_LINE, self.tier_system_prompt())

    def test_each_item_keeps_its_own_language_in_one_session(self):
        first = self.start(intended_meaning="Saya makan nasi.", attempt_ja="私は食べますご飯を。").json()
        second = self.start(session_id=first["session_id"], intended_meaning="I go to school.",
                            attempt_ja="私は学校を行きます。").json()
        self.turn(second["item_id"], event="help")
        self.assertIn(prompts.ENGLISH_LINE, self.tier_system_prompt())   # Tier 2 still English
        self.turn(first["item_id"], event="help")
        self.assertNotIn(prompts.ENGLISH_LINE, self.tier_system_prompt())  # Tier 2 still Malay

    def test_ask_follows_the_question_language(self):
        english = self.client.post("/api/ask", json={"question": "What is the particle wa?"}).json()
        self.assertEqual(english["explain_lang"], "en")
        self.assertIn(prompts.ENGLISH_LINE, self.chat_calls()[-1]["messages"][0]["content"])
        malay = self.client.post("/api/ask", json={"question": "Apakah partikel wa?"}).json()
        self.assertEqual(malay["explain_lang"], "ms")
        self.assertNotIn(prompts.ENGLISH_LINE, self.chat_calls()[-1]["messages"][0]["content"])

    def test_case_attempt_with_accepted_answer_is_solved_at_current_tier(self):
        item_id = self.start(case_id="case-01").json()["item_id"]
        calls_before = len(self.chat_calls())
        data = self.turn(item_id, event="attempt", attempt_ja="私はご飯を食べます").json()
        self.assertEqual((data["status"], data["tier"]), ("solved", 1))
        self.assertEqual(data["generated_by"], "deterministic")
        self.assertEqual(len(self.chat_calls()), calls_before)   # no model call
        self.assertEqual(store.get_item(self.db_path, item_id)["solved_at_tier"], 1)

    def test_case_item_uses_its_reference_answer(self):
        item_id = self.start(case_id="case-09").json()["item_id"]
        snapshot = json.loads(self.chat_calls()[-1]["messages"][1]["content"])
        self.assertEqual(snapshot["reference_answer"], "これは本です。")    # hidden at Tier 1
        self.turn(item_id, event="help")
        third = self.turn(item_id, event="help").json()
        # The fake model "corrects" to case-01's sentence; the case answer is shown instead.
        self.assertEqual(third["sentence"]["ja"], "これは本です。")
        self.assertEqual(third["sentence"]["ms"], "Ini buku.")
        self.assertIn("model_sentence_replaced_by_reference", third["warnings"])

    def test_free_practice_has_no_reference_answer(self):
        self.start(intended_meaning="Saya makan nasi.", attempt_ja="私は食べますご飯を。")
        snapshot = json.loads(self.chat_calls()[-1]["messages"][1]["content"])
        self.assertNotIn("reference_answer", snapshot)

    def test_turn_on_revealed_item_is_409(self):
        item_id = self.start(case_id="case-01").json()["item_id"]
        self.turn(item_id, event="help")
        self.turn(item_id, event="help")
        self.assertEqual(self.turn(item_id, event="help").status_code, 409)
        self.assertEqual(self.turn(item_id, event="attempt", attempt_ja="x").status_code, 409)

    def test_attempt_without_text_is_422_and_unknown_item_is_404(self):
        item_id = self.start(case_id="case-01").json()["item_id"]
        self.assertEqual(self.turn(item_id, event="attempt").status_code, 422)
        self.assertEqual(self.turn(item_id, event="attempt", attempt_ja="  ").status_code, 422)
        self.assertEqual(self.turn("nope", event="help").status_code, 404)
        self.assertEqual(self.client.get("/api/practice/nope").status_code, 404)

    def test_ollama_down_during_turn_keeps_the_tier(self):
        item_id = self.start(case_id="case-01").json()["item_id"]
        self.practice_down = True
        self.assertEqual(self.turn(item_id, event="help").status_code, 503)
        item = store.get_item(self.db_path, item_id)
        self.assertEqual((item["status"], item["tier"]), ("in_progress", 1))
        self.assertIn("error", item["turns"][-1]["response"])
        self.practice_down = False
        self.assertEqual(self.turn(item_id, event="help").json()["tier"], 2)  # same button again

    def test_get_returns_item_and_turns_in_order(self):
        item_id = self.start(case_id="case-01").json()["item_id"]
        self.turn(item_id, event="help")
        self.turn(item_id, event="help")
        data = self.client.get(f"/api/practice/{item_id}").json()
        self.assertEqual(data["status"], "revealed")
        self.assertEqual([t["n"] for t in data["turns"]], [1, 2, 3])
        self.assertEqual([t["event"] for t in data["turns"]], ["attempt", "help", "help"])
        self.assertEqual([t["tier"] for t in data["turns"]], [1, 2, 3])

    # ---------- across sentences: fading and the level suggestion (adapt.py) ----------

    def solve(self, session_id=None):
        """One free-practice sentence the model calls correct at once (a good result)."""
        self.practice_reply = dict(HINT, attempt_is_correct=True, error_focus="none", message="Betul!")
        data = self.start(session_id=session_id, intended_meaning="Saya makan nasi.",
                          attempt_ja="私はご飯を食べます。").json()
        self.practice_reply = dict(HINT)
        return data

    def reveal(self, session_id):
        """One free-practice sentence that ends with the full correction."""
        item_id = self.start(session_id=session_id, intended_meaning="Saya makan nasi.",
                             attempt_ja="私は食べますご飯を。").json()["item_id"]
        self.turn(item_id, event="help")
        return self.turn(item_id, event="help").json()

    def test_two_good_sentences_suggest_n4_and_shorten_the_next_first_hint(self):
        first = self.solve()
        self.assertEqual(first["progress"]["good_streak"], 1)
        self.assertIsNone(first["progress"]["suggestion"])
        session_id = first["session_id"]
        second = self.solve(session_id)
        self.assertEqual(second["progress"]["suggestion"], {"direction": "up", "level": "N4", "streak": 2})
        self.assertTrue(second["progress"]["fade"])

        third = self.start(session_id=session_id, intended_meaning="Saya makan nasi.",
                           attempt_ja="私は食べますご飯を。").json()
        self.assertTrue(third["retrieval"]["brief_hint"])
        system = self.chat_calls()[-1]["messages"][0]["content"]
        self.assertIn(prompts.TIER1_BRIEF_INSTRUCTION, system)
        self.assertEqual(third["retrieval"]["learner_level"], "N5")   # nothing changed on its own
        self.assertEqual(third["retrieval"]["level_filter"], ["N5"])

    def test_first_sentences_get_the_normal_first_hint(self):
        data = self.start(intended_meaning="Saya makan nasi.", attempt_ja="私は食べますご飯を。").json()
        self.assertFalse(data["retrieval"]["brief_hint"])
        self.assertIn(prompts.TIER_INSTRUCTIONS[1], self.chat_calls()[-1]["messages"][0]["content"])

    def test_accepting_n4_changes_the_session_level_and_restarts_the_count(self):
        session_id = self.solve()["session_id"]
        self.solve(session_id)
        response = self.client.post(f"/api/practice/session/{session_id}/level",
                                    json={"learner_level": "N4"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual((response.json()["learner_level"], response.json()["finished"]), ("N4", 0))

        # The page may still send N5: the session's accepted level wins.
        data = self.start(session_id=session_id, learner_level="N5",
                          intended_meaning="Saya makan nasi.", attempt_ja="私は食べますご飯を。").json()
        self.assertEqual(data["retrieval"]["learner_level"], "N4")
        self.assertEqual(data["retrieval"]["level_filter"], ["N5", "N4"])
        self.assertFalse(data["retrieval"]["brief_hint"])             # fresh count at N4

    def test_two_full_corrections_at_n4_suggest_going_back_to_n5(self):
        session_id = self.solve()["session_id"]
        self.client.post(f"/api/practice/session/{session_id}/level", json={"learner_level": "N4"})
        self.assertIsNone(self.reveal(session_id)["progress"]["suggestion"])
        last = self.reveal(session_id)
        self.assertEqual(last["progress"]["suggestion"], {"direction": "down", "level": "N5", "streak": 2})

    def test_evaluation_cases_never_adapt(self):
        data = self.start(case_id="case-01").json()
        self.assertIsNone(data["progress"])
        self.assertFalse(data["retrieval"]["brief_hint"])
        response = self.client.post(f"/api/practice/session/{data['session_id']}/level",
                                    json={"learner_level": "N4"})
        self.assertEqual(response.status_code, 409)

    def test_level_change_needs_a_known_session_and_a_real_level(self):
        self.assertEqual(self.client.post("/api/practice/session/nope/level",
                                          json={"learner_level": "N4"}).status_code, 404)
        session_id = self.solve()["session_id"]
        self.assertEqual(self.client.post(f"/api/practice/session/{session_id}/level",
                                          json={"learner_level": "N6"}).status_code, 422)

    # ---------- /api/level and level_estimate (Phase 3A) ----------

    def fake_level(self, probs=(0.1, 0.6, 0.2, 0.07, 0.03)):
        """Swap in a BERT level check with a fake predictor (no torch, no model)."""
        model_dir = Path(self.tmp.name) / "fake_model"
        model_dir.mkdir()
        (model_dir / "config.json").write_text("{}", encoding="utf-8")
        (model_dir / "metrics.json").write_text(
            json.dumps({"base_model": "fake-bert", "test_accuracy": 0.9}), encoding="utf-8")

        class Fake:
            labels = ["N5", "N4", "N3", "N2", "N1"]

            def __init__(self, folder):
                pass

            def __call__(self, texts):
                return [list(probs) for _ in texts]

        main.app.state.level = level.LevelEstimator(model_dir, predictor_factory=Fake, libraries=())

    def test_level_without_model_is_unavailable_and_the_app_still_runs(self):
        response = self.client.post("/api/level", json={"text": "これは本です。"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["available"], False)
        self.assertIn("reason", response.json())
        self.assertFalse(self.client.get("/api/health").json()["classifier"]["available"])

    def test_level_with_model_returns_five_probabilities(self):
        self.fake_level()
        data = self.client.post("/api/level", json={"text": "これは本です。"}).json()
        self.assertEqual(data["label"], "N4")
        self.assertEqual(list(data["probs"]), ["N5", "N4", "N3", "N2", "N1"])
        self.assertAlmostEqual(sum(data["probs"].values()), 1.0, places=4)
        self.assertEqual(data["model"]["base"], "fake-bert")
        self.assertTrue(self.client.get("/api/health").json()["classifier"]["available"])

    def test_level_needs_japanese_text(self):
        self.assertEqual(self.client.post("/api/level", json={"text": "Saya makan nasi."}).status_code, 422)
        self.assertEqual(self.client.post("/api/level", json={"text": ""}).status_code, 422)

    def test_practice_without_model_says_level_unavailable(self):
        data = self.start(intended_meaning="Saya makan nasi.", attempt_ja="私は食べますご飯を。").json()
        self.assertFalse(data["level_estimate"]["learner_input"]["available"])
        self.assertIsNone(data["level_estimate"]["tutor_output"])

    def test_practice_estimates_learner_and_tier_3_sentence(self):
        self.fake_level(probs=(0.9, 0.05, 0.03, 0.01, 0.01))   # N5: no warning
        item_id = self.start(intended_meaning="Saya makan nasi.", attempt_ja="私は食べますご飯を。").json()["item_id"]
        first = self.client.get(f"/api/practice/{item_id}").json()
        self.assertEqual(first["turns"][0]["level"]["learner_input"]["label"], "N5")  # in the log
        self.turn(item_id, event="help")
        third = self.turn(item_id, event="help").json()
        self.assertEqual(third["level_estimate"]["learner_input"]["label"], "N5")
        self.assertEqual(third["level_estimate"]["tutor_output"]["label"], "N5")
        self.assertNotIn(level.TUTOR_ABOVE_LEVEL, third["warnings"])

    def test_tier_3_sentence_above_learner_level_is_warned(self):
        self.fake_level(probs=(0.1, 0.1, 0.7, 0.05, 0.05))     # N3 for an N5 learner
        item_id = self.start(intended_meaning="Saya makan nasi.", attempt_ja="私は食べますご飯を。").json()["item_id"]
        second = self.turn(item_id, event="help").json()
        self.assertIsNone(second["level_estimate"]["tutor_output"])   # no tutor sentence yet
        self.assertNotIn(level.TUTOR_ABOVE_LEVEL, second["warnings"])
        third = self.turn(item_id, event="help").json()
        self.assertEqual(third["level_estimate"]["tutor_output"]["label"], "N3")
        self.assertIn(level.TUTOR_ABOVE_LEVEL, third["warnings"])

    # ---------- /api/annotate ----------

    def test_annotate_returns_romaji_in_order_without_the_model(self):
        response = self.client.post("/api/annotate", json={"texts": ["ねこ", "これは本です。"]})
        self.assertEqual(response.status_code, 200)
        items = response.json()["items"]
        self.assertEqual([item["text"] for item in items], ["ねこ", "これは本です。"])
        self.assertEqual(items[0]["romaji"].lower(), "neko")
        self.assertTrue(items[1]["romaji_engine"])
        self.assertEqual(self.chat_calls(), [])

    def test_annotate_limits_are_422(self):
        for body in ({"texts": ["ねこ"] * 21},   # more than 20 strings
                     {"texts": ["あ" * 201]},     # a string longer than 200 characters
                     {"texts": []}):              # nothing to annotate
            with self.subTest(size=len(body["texts"])):
                self.assertEqual(self.client.post("/api/annotate", json=body).status_code, 422)
        self.assertEqual(self.client.post("/api/annotate", json={"texts": ["あ" * 200]}).status_code, 200)


if __name__ == "__main__":
    unittest.main()