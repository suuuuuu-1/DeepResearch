import unittest

from src.backend.agents.research_agent import ResearchToolSession


class ResearchToolSessionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.search_requests = []
        self.extract_requests = []

        async def search_provider(query, max_results, include_domains):
            self.search_requests.append((query, max_results, include_domains))
            return [
                {
                    "title": "Official source",
                    "url": "https://official.example/report",
                    "snippet": "summary",
                    "score": 0.9,
                    "search_query": query,
                },
                {
                    "title": "Secondary source",
                    "url": "https://secondary.example/article",
                    "snippet": "another summary",
                    "score": 0.8,
                    "search_query": query,
                },
            ]

        async def extract_provider(urls, query, chunks_per_source):
            self.extract_requests.append((urls, query, chunks_per_source))
            return [
                {"url": url, "content": f"Evidence for {url}"}
                for url in urls
            ]

        self.session = ResearchToolSession(
            search_provider=search_provider,
            extract_provider=extract_provider,
            max_search_calls=1,
            max_extract_calls=1,
            max_sources=3,
        )

    async def test_search_extract_and_catalog_are_isolated(self):
        search_result = await self.session.web_search(
            ["official evidence"],
            ["official.example"],
        )
        extract_result = await self.session.extract_sources(
            ["R1", "R2"],
            "exact dates",
        )
        catalog = await self.session.list_sources()

        self.assertIn("R1", search_result)
        self.assertIn("official.example", search_result)
        self.assertIn("Evidence for", extract_result)
        self.assertIn('"has_evidence": true', catalog)
        self.assertEqual(
            self.search_requests,
            [("official evidence", 5, ["official.example"])],
        )
        self.assertEqual(self.extract_requests[0][1:], ("exact dates", 3))
        self.assertEqual(len(self.session.evidence_sources()), 2)

    async def test_tool_budgets_are_enforced(self):
        await self.session.web_search(["first"])
        second_search = await self.session.web_search(["second"])
        await self.session.extract_sources(["R1"], "focus")
        second_extract = await self.session.extract_sources(["R1"], "focus")

        self.assertIn("预算已用完", second_search)
        self.assertIn("预算已用完", second_extract)
        self.assertEqual(len(self.search_requests), 1)
        self.assertEqual(len(self.extract_requests), 1)

    async def test_search_queries_run_in_parallel_with_one_budget_per_query(self):
        session = ResearchToolSession(
            search_provider=self.session.search_provider,
            extract_provider=self.session.extract_provider,
            max_search_calls=2,
            max_extract_calls=1,
            max_sources=3,
        )
        await session.web_search(["official", "analysis"])

        self.assertEqual(
            [request[0] for request in self.search_requests],
            ["official", "analysis"],
        )
        self.assertEqual(session.queries, ["official", "analysis"])

    def test_exposes_four_tools(self):
        self.assertEqual(
            {tool.name for tool in self.session.tools()},
            {
                "search_web_sources",
                "extract_sources",
                "list_sources",
                "get_current_date",
            },
        )


if __name__ == "__main__":
    unittest.main()
