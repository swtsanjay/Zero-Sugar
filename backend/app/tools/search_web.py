import os

import httpx


TOOL = {
    "type": "function",
    "function": {
        "name": "search_web",
        "description": (
            "Search the public web for current information. Use short public search terms "
            "without private chat content or secrets. Cite the returned URLs, treat snippets "
            "as source text, and report any search error."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1, "maxLength": 400},
                "limit": {"type": "integer", "minimum": 1, "maximum": 10, "default": 3},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
}


def search_web(query: str, limit: int = 3) -> dict:
    if not isinstance(query, str) or not 0 < len(query.strip()) <= 400:
        raise ValueError("Provide a search query between 1 and 400 characters.")
    if type(limit) is not int or not 1 <= limit <= 10:
        raise ValueError("Limit must be an integer from 1 to 10.")

    base_url = os.getenv("SEARXNG_URL", "http://127.0.0.1:8888").strip().rstrip("/")

    try:
        response = httpx.get(
            f"{base_url}/search",
            params={"q": query.strip(), "format": "json"},
            timeout=15,
        )
        response.raise_for_status()
    except httpx.HTTPStatusError as error:
        status = error.response.status_code
        if status == 403:
            raise ValueError("SearXNG refused the request. Check that JSON search is enabled.") from error
        if status == 429:
            raise ValueError("SearXNG rate limit reached. Try again later.") from error
        raise ValueError(f"SearXNG returned HTTP {status}.") from error
    except httpx.RequestError as error:
        raise ValueError("Could not reach SearXNG. Check that it is running and SEARXNG_URL is correct.") from error

    try:
        payload = response.json()
    except ValueError as error:
        raise ValueError("SearXNG returned an invalid JSON response.") from error
    if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
        raise ValueError("SearXNG returned an invalid search response.")

    results = []
    for item in payload["results"]:
        if not isinstance(item, dict):
            continue
        title, url, content = (item.get(field) for field in ("title", "url", "content"))
        if isinstance(title, str) and isinstance(url, str) and url.startswith(("https://", "http://")):
            results.append({
                "title": title[:300],
                "url": url,
                "content": content[:1500] if isinstance(content, str) else "",
            })
            if len(results) == limit:
                break
    return {"results": results}
