import tempfile
import unittest
from pathlib import Path

from meta_reporter import db as db_module
from meta_reporter.ai_chat import build_context, create_chat, list_chats, save_message
from meta_reporter.db import db, init_db, json_dumps, utc_now
from meta_reporter.main import ai_state


class AIChatTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_db_path = db_module.DB_PATH
        db_module.DB_PATH = Path(self.temp_dir.name) / "test.db"
        init_db()
        with db() as conn:
            conn.execute(
                "INSERT INTO clients(name, notes, created_at) VALUES(?,?,?)",
                ("Acme", "", utc_now()),
            )
            for date_from, date_to in (("2026-04-01", "2026-04-30"), ("2026-05-01", "2026-05-31")):
                conn.execute(
                    """
                    INSERT INTO sync_jobs(
                        client_id, date_from, date_to, data_types_json, status,
                        progress, summary_json, created_at
                    ) VALUES(?,?,?,?,?,?,?,?)
                    """,
                    (1, date_from, date_to, "[]", "completed", "", "{}", utc_now()),
                )
            conn.execute(
                """
                INSERT INTO result_rows(
                    job_id, client_id, source, group_type, meta_id, name,
                    row_json, created_at
                ) VALUES(?,?,?,?,?,?,?,?)
                """,
                (1, 1, "facebook", "post", "fb-1", "Facebook post", json_dumps({"message": "winning post"}), utc_now()),
            )
            conn.execute(
                """
                INSERT INTO result_rows(
                    job_id, client_id, source, group_type, meta_id, name,
                    row_json, created_at
                ) VALUES(?,?,?,?,?,?,?,?)
                """,
                (1, 1, "ads", "campaign_insight", "ad-1", "Ads", json_dumps({"campaign_name": "secret ad"}), utc_now()),
            )
            raw_path = Path(self.temp_dir.name) / "facebook_posts.jsonl"
            raw_path.write_text(
                json_dumps(
                    {
                        "access_token": "TOPSECRET",
                        "payload": {"paging": {"next": "https://graph.facebook.com/posts?access_token=TOPSECRET&after=1"}},
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            conn.execute(
                """
                INSERT INTO raw_responses(job_id, client_id, source, endpoint, file_path, created_at)
                VALUES(?,?,?,?,?,?)
                """,
                (1, 1, "facebook_posts", "/posts", str(raw_path), utc_now()),
            )

    def tearDown(self):
        db_module.DB_PATH = self.original_db_path
        self.temp_dir.cleanup()

    def test_chats_are_saved_for_the_client_period(self):
        chat = create_chat(1)
        save_message(chat["id"], "user", "Give me campaign ideas", "openrouter/auto", ["facebook:post"], False)

        self.assertEqual([chat["id"]], [item["id"] for item in list_chats(1)])
        self.assertEqual([], list_chats(2))

    def test_context_contains_only_selected_sources(self):
        context = build_context(1, ["facebook:post"], include_raw=False)

        self.assertIn("winning post", context)
        self.assertNotIn("secret ad", context)

    def test_raw_context_redacts_meta_tokens(self):
        context = build_context(1, ["facebook:post"], include_raw=True)

        self.assertNotIn("TOPSECRET", context)
        self.assertIn("[REDACTED]", context)

    def test_ai_endpoint_returns_curated_models_and_two_level_sources(self):
        response = ai_state(1)

        self.assertEqual("openrouter/auto", response["models"][0]["id"])
        self.assertGreaterEqual(len(response["models"]), 20)
        model_ids = {model["id"] for model in response["models"]}
        self.assertIn("anthropic/claude-sonnet-5", model_ids)
        self.assertIn("deepseek/deepseek-v4-pro", model_ids)
        self.assertTrue(all(model.get("group") for model in response["models"]))
        source_ids = [
            child["id"]
            for source in response["sources"]
            for child in source["children"]
        ]
        self.assertIn("facebook:post", source_ids)

    def test_results_template_exposes_ai_chat_tab(self):
        template = (Path(__file__).parents[1] / "meta_reporter" / "templates" / "results.html").read_text(encoding="utf-8")

        self.assertIn('data-tab="ai"', template)
        self.assertIn('id="ai-chat-form"', template)


if __name__ == "__main__":
    unittest.main()
