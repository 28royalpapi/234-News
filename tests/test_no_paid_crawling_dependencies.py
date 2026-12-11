import tomllib
from pathlib import Path


def test_crawling_stack_has_no_paid_search_or_crawling_api_dependency():
    project = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    dependencies = {
        item.split("[", 1)[0].split("=", 1)[0].split("<", 1)[0].split(">", 1)[0].lower()
        for item in project["project"]["dependencies"]
    }
    browser_dependencies = {
        item.split("[", 1)[0].split("=", 1)[0].split("<", 1)[0].split(">", 1)[0].lower()
        for item in project["project"]["optional-dependencies"]["browser"]
    }
    banned = {"firecrawl", "tavily", "serpapi", "google-search-results", "newsapi", "newsapi-python"}
    assert banned.isdisjoint(dependencies | browser_dependencies)
    assert {"trafilatura", "feedparser"}.issubset(dependencies)
    assert {"crawl4ai", "playwright"}.issubset(browser_dependencies)
