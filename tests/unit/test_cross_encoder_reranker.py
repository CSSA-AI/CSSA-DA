import unittest
from unittest.mock import patch, MagicMock

from app.core.config import rag_config
from app.schemas.article import Article
from app.schemas.search_result import SearchResult
from app.services.rag.model_registry import model_registry
from app.services.rag.reranker.cross_encoder_reranker import CrossEncoderReranker


class TestCrossEncoderRerankerUnit(unittest.TestCase):
    @patch("app.services.rag.reranker.cross_encoder_reranker.rag_config", {
        "reranker": {
            "model_name": "fake-cross-encoder",
            "model_revision": "fake-revision",
            "top_k": 2,
            "adapter_path": None,
        }
    })
    def test_init_uses_shared_configured_model(self):
        reranker = CrossEncoderReranker()

        self.assertIs(reranker.model, self.shared_reranker_model)
        self.mock_get_reranker_model.assert_called_once_with()

    def test_default_config_pins_max_length(self):
        # Left unset, truncation follows the tokenizer default, which is 8192+
        # for long-context rerankers; the shipped config must say it explicitly.
        self.assertEqual(rag_config["reranker"]["max_length"], 256)

    @patch("app.services.rag.reranker.cross_encoder_reranker.rag_config", {
        "reranker": {
            "model_name": "fake-cross-encoder",
            "top_k": 2,
            "max_length": 256,
            "adapter_path": None,
        }
    })
    @patch("app.services.rag.reranker.cross_encoder_reranker.CrossEncoder")
    def test_manual_model_is_truncated_like_the_configured_one(self, mock_cross_encoder):
        CrossEncoderReranker(model_name="manual-cross-encoder", model_revision="manual-revision")

        mock_cross_encoder.assert_called_once_with(
            "manual-cross-encoder",
            revision="manual-revision",
            max_length=256,
        )

    def test_default_config_pins_model_revision(self):
        self.assertEqual(
            rag_config["reranker"]["model_revision"],
            "1427fd652930e4ba29e8149678df786c240d8825",
        )

    def setUp(self):
        self.shared_reranker_model = MagicMock()
        patcher = patch.object(
            model_registry,
            "get_reranker_model",
            return_value=self.shared_reranker_model,
        )
        self.mock_get_reranker_model = patcher.start()
        self.addCleanup(patcher.stop)
        self.search_results = [
            SearchResult(
                article=Article(text="Student visa application info", questions=["student visa"]),
                score=0.1,
                rank=1,
            ),
            SearchResult(
                article=Article(text="485 visa requirements info", questions=["485 visa"]),
                score=0.2,
                rank=2,
            ),
            SearchResult(
                article=Article(text="Working holiday visa guide", questions=["working holiday"]),
                score=0.3,
                rank=3,
            ),
        ]

    @patch("app.services.rag.reranker.cross_encoder_reranker.rag_config", {
        "reranker": {
            "model_name": "fake-cross-encoder",
            "model_revision": "fake-revision",
            "top_k": 2,
            "adapter_path": None,
        }
    })
    @patch("app.services.rag.reranker.cross_encoder_reranker.CrossEncoder")
    def test_init_uses_model_from_rag_config(self, mock_cross_encoder):
        reranker = CrossEncoderReranker()

        self.assertIs(reranker.model, self.shared_reranker_model)
        self.mock_get_reranker_model.assert_called_once_with()
        mock_cross_encoder.assert_not_called()

    @patch("app.services.rag.reranker.cross_encoder_reranker.rag_config", {
        "reranker": {
            "model_name": "fake-cross-encoder",
            "top_k": 2,
            "adapter_path": None,
        }
    })
    @patch("app.services.rag.reranker.cross_encoder_reranker.CrossEncoder")
    def test_init_allows_manual_model_override(self, mock_cross_encoder):
        reranker = CrossEncoderReranker(model_name="manual-cross-encoder")

        mock_cross_encoder.assert_called_once_with("manual-cross-encoder")
        self.mock_get_reranker_model.assert_not_called()

    @patch("app.services.rag.reranker.cross_encoder_reranker.rag_config", {
        "reranker": {
            "model_name": "fake-cross-encoder",
            "model_revision": "fake-revision",
            "top_k": 2,
            "adapter_path": None,
        }
    })
    @patch("app.services.rag.reranker.cross_encoder_reranker.CrossEncoder")
    def test_init_allows_manual_revision_override(self, mock_cross_encoder):
        CrossEncoderReranker(model_revision="manual-revision")

        mock_cross_encoder.assert_called_once_with(
            "fake-cross-encoder",
            revision="manual-revision",
        )

    @patch("app.services.rag.reranker.cross_encoder_reranker.rag_config", {
        "reranker": {
            "model_name": "fake-cross-encoder",
            "top_k": 2,
            "adapter_path": "fake-adapter-path",
        }
    })
    def test_init_uses_shared_model_with_configured_adapter(self):
        reranker = CrossEncoderReranker()

        self.assertIs(reranker.model, self.shared_reranker_model)
        self.mock_get_reranker_model.assert_called_once_with()

    @patch("app.services.rag.reranker.cross_encoder_reranker.rag_config", {
        "reranker": {
            "model_name": "fake-cross-encoder",
            "top_k": 2,
            "adapter_path": None,
        }
    })
    @patch("app.services.rag.reranker.cross_encoder_reranker.CrossEncoder")
    def test_rerank_returns_empty_list_when_no_results(self, mock_cross_encoder):
        reranker = CrossEncoderReranker()

        results = reranker.rerank("student visa", [])

        self.assertEqual(results, [])

    @patch("app.services.rag.reranker.cross_encoder_reranker.rag_config", {
        "reranker": {
            "model_name": "fake-cross-encoder",
            "top_k": 2,
            "adapter_path": None,
        }
    })
    @patch("app.services.rag.reranker.cross_encoder_reranker.CrossEncoder")
    def test_rerank_scores_sorts_and_updates_rank(self, mock_cross_encoder):
        mock_model = self.shared_reranker_model
        mock_model.predict.return_value = [0.2, 0.9, 0.5]

        reranker = CrossEncoderReranker()

        results = reranker.rerank(
            query="visa requirement",
            search_results=self.search_results,
            top_k=2,
        )

        # Each title is joined straight onto its text. The second article's
        # text already opens with its title, so that one is not repeated.
        mock_model.predict.assert_called_once_with([
            ("visa requirement", "student visaStudent visa application info"),
            ("visa requirement", "485 visa requirements info"),
            ("visa requirement", "working holidayWorking holiday visa guide"),
        ])

        self.assertEqual(len(results), 2)

        self.assertEqual(results[0].article.text, "485 visa requirements info")
        self.assertEqual(results[0].score, 0.9)
        self.assertEqual(results[0].rank, 1)

        self.assertEqual(results[1].article.text, "Working holiday visa guide")
        self.assertEqual(results[1].score, 0.5)
        self.assertEqual(results[1].rank, 2)

    @patch("app.services.rag.reranker.cross_encoder_reranker.rag_config", {
        "reranker": {
            "model_name": "fake-cross-encoder",
            "top_k": 2,
            "adapter_path": None,
        }
    })
    @patch("app.services.rag.reranker.cross_encoder_reranker.CrossEncoder")
    def test_rerank_uses_default_top_k_from_rag_config(self, mock_cross_encoder):
        mock_model = self.shared_reranker_model
        mock_model.predict.return_value = [0.2, 0.9, 0.5]

        reranker = CrossEncoderReranker()

        results = reranker.rerank(
            query="visa requirement",
            search_results=self.search_results,
        )

        self.assertEqual(len(results), 2)

    @patch("app.services.rag.reranker.cross_encoder_reranker.rag_config", {
        "reranker": {
            "model_name": "fake-cross-encoder",
            "top_k": 3,
            "adapter_path": None,
        }
    })
    @patch("app.services.rag.reranker.cross_encoder_reranker.CrossEncoder")
    def test_rerank_does_not_mutate_original_results(self, mock_cross_encoder):
        mock_model = self.shared_reranker_model
        mock_model.predict.return_value = [0.2, 0.9, 0.5]

        original_scores = [result.score for result in self.search_results]
        original_ranks = [result.rank for result in self.search_results]

        reranker = CrossEncoderReranker()
        reranker.rerank(
            query="visa requirement",
            search_results=self.search_results,
        )

        self.assertEqual(
            [result.score for result in self.search_results],
            original_scores,
        )
        self.assertEqual(
            [result.rank for result in self.search_results],
            original_ranks,
        )

    def scored_texts(self, *articles):
        """The document text the cross-encoder was handed for each article."""
        mock_model = self.shared_reranker_model
        mock_model.predict.return_value = [0.0] * len(articles)

        CrossEncoderReranker().rerank(
            query="沙滩排球什么时候",
            search_results=[
                SearchResult(article=article, score=0.0, rank=rank)
                for rank, article in enumerate(articles, start=1)
            ],
        )

        return [text for _, text in mock_model.predict.call_args.args[0]]

    def test_rerank_reads_the_title_ahead_of_the_body(self):
        # The transform stage stores the body without its title, and the
        # cross-encoder sees nothing but this string. Nothing separates the
        # two: that is the text every row had before the transform changed.
        texts = self.scored_texts(
            Article(
                text="就在 3月28日，CSSA 将带来一场沙滩排球友谊赛",
                questions=["【CSSA活动】沙滩排球活动预告"],
            ),
        )

        self.assertEqual(
            texts,
            ["【CSSA活动】沙滩排球活动预告就在 3月28日，CSSA 将带来一场沙滩排球友谊赛"],
        )

    def test_rerank_does_not_repeat_a_title_the_body_opens_with(self):
        # Rows imported before the transform change still carry their title,
        # either bare or as the "# title" heading the old transform added.
        title = "【CSSA活动】沙滩排球活动预告"
        bare = f"{title}就在 3月28日"
        heading = f"# {title}\n\n就在 3月28日"

        texts = self.scored_texts(
            Article(text=bare, questions=[title]),
            Article(text=heading, questions=[title]),
        )

        self.assertEqual(texts, [bare, heading])

    def test_rerank_reads_the_body_alone_when_there_is_no_title(self):
        texts = self.scored_texts(Article(text="就在 3月28日", questions=[]))

        self.assertEqual(texts, ["就在 3月28日"])


if __name__ == "__main__":
    unittest.main()
