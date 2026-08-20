import unittest
from unittest.mock import AsyncMock, patch

from src.backend.nodes.researcher import _extract_evidence, _select_candidates
from src.backend.schemas import EvidenceBundle, SourceEvidence


def make_result(url: str, query: str, score: float, raw_content: str = "正文") -> dict:
    return {
        "title": url,
        "url": url,
        "content": "搜索摘要",
        "raw_content": raw_content,
        "score": score,
        "search_query": query,
        "source_id": "S0",
    }


class CandidateSelectionTests(unittest.TestCase):
    def test_prefers_query_coverage_and_requires_raw_content(self):
        results = [
            make_result("https://a.example", "query-a", 0.99),
            make_result("https://b.example", "query-a", 0.98),
            make_result("https://c.example", "query-b", 0.70),
            make_result("https://d.example", "query-c", 1.00, raw_content=""),
        ]

        selected = _select_candidates(results, limit=3)

        self.assertEqual(
            [item["url"] for item in selected],
            ["https://a.example", "https://c.example", "https://b.example"],
        )

    def test_prioritizes_current_round_queries(self):
        results = [
            make_result("https://old.example", "old-query", 0.99),
            make_result("https://new.example", "new-query", 0.40),
        ]

        selected = _select_candidates(
            results,
            limit=1,
            preferred_queries=["new-query"],
        )

        self.assertEqual(selected[0]["url"], "https://new.example")


class EvidenceExtractionTests(unittest.IsolatedAsyncioTestCase):
    async def test_replaces_search_summary_with_body_evidence(self):
        results = [
            make_result(
                "https://a.example",
                "query-a",
                0.99,
                raw_content=(
                    "Published December 2, 2025.\n"
                    "Gemini 3 was announced on November 18, 2025."
                ),
            )
        ]
        results[0]["source_id"] = "S1"
        bundle = EvidenceBundle(
            sources=[
                SourceEvidence(
                    source_id="S1",
                    publication_date="December 2, 2025",
                    excerpts=["Gemini 3 was announced on November 18, 2025."],
                )
            ]
        )

        with patch(
            "src.backend.nodes.researcher.invoke_structured",
            new=AsyncMock(return_value=bundle),
        ):
            extracted = await _extract_evidence("Gemini 3 何时发布？", results)

        content = extracted[0]["content"]
        self.assertNotIn("搜索摘要", content)
        self.assertIn("网页发布日期：December 2, 2025", content)
        self.assertIn("November 18, 2025", content)
        self.assertTrue(extracted[0]["has_evidence"])

    async def test_does_not_fall_back_to_search_summary_without_evidence(self):
        results = [make_result("https://a.example", "query-a", 0.99)]
        results[0]["source_id"] = "S1"
        bundle = EvidenceBundle(
            sources=[
                SourceEvidence(
                    source_id="S1",
                    publication_date=None,
                    excerpts=[],
                )
            ]
        )

        with patch(
            "src.backend.nodes.researcher.invoke_structured",
            new=AsyncMock(return_value=bundle),
        ):
            extracted = await _extract_evidence("问题", results)

        self.assertEqual(
            extracted[0]["content"],
            "未从该网页正文中提取到与问题直接相关的证据。",
        )
        self.assertFalse(extracted[0]["has_evidence"])


if __name__ == "__main__":
    unittest.main()
