"""ShipPost MCP Server — Twitter/X tools for AI agents.

Free tier: Direct Twitter API operations (read/write) using the user's own OAuth tokens.
Paid tier: AI-powered features (scoring, drafting, analytics) via ShipPost API.

Usage:
    shippost-mcp                    # run the server
    python -m shippost_mcp          # alternative

Configuration (env vars in your MCP client config):
    TWITTER_ACCESS_TOKEN   - Your Twitter OAuth 2.0 access token (required)
    TWITTER_REFRESH_TOKEN  - Refresh token for auto-renewal (recommended)
    TWITTER_CLIENT_ID      - Your Twitter app's client ID (needed for refresh)
    TWITTER_USER_ID        - Your Twitter user ID (auto-detected if not set)
    TWITTER_USERNAME       - Your Twitter username (auto-detected if not set)
    SHIPPOST_API_KEY       - ShipPost API key for paid AI features (optional)
"""

import json
import logging
import os

from fastmcp import FastMCP

from shippost_mcp.twitter import TwitterClient

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

mcp = FastMCP(
    "ShipPost",
    instructions=(
        "Twitter/X tools for reading timelines, posting tweets, searching, "
        "and engaging with other users. Use these tools when the user wants "
        "to interact with Twitter/X."
    ),
)

# Lazy-initialized clients
_twitter: TwitterClient | None = None
_shippost_api_key: str = ""


def _get_twitter() -> TwitterClient:
    global _twitter
    if _twitter is None:
        _twitter = TwitterClient()
    return _twitter


def _get_shippost_key() -> str:
    global _shippost_api_key
    if not _shippost_api_key:
        _shippost_api_key = os.environ.get("SHIPPOST_API_KEY", "")
    return _shippost_api_key


# ─────────────────────────────────────────────────────────────────────
# FREE TIER — Basic Twitter operations
# ─────────────────────────────────────────────────────────────────────


@mcp.tool()
def get_my_profile() -> str:
    """Get the authenticated Twitter user's profile — name, bio, follower count, tweet count."""
    tw = _get_twitter()
    profile = tw.get_me()
    return json.dumps(profile, indent=2)


@mcp.tool()
def get_timeline(max_results: int = 20) -> str:
    """Get recent tweets from my home timeline.

    Returns tweets with text, author, engagement metrics, and URLs.
    Use this to see what's happening in the user's feed.

    Args:
        max_results: Number of tweets to return (1-100, default 20)
    """
    tw = _get_twitter()
    tweets = tw.get_timeline(max_results)
    return json.dumps(tweets, indent=2)


@mcp.tool()
def get_mentions(max_results: int = 20) -> str:
    """Get recent tweets that mention me.

    Returns tweets where other users have @mentioned the authenticated user.

    Args:
        max_results: Number of mentions to return (5-100, default 20)
    """
    tw = _get_twitter()
    mentions = tw.get_mentions(max_results)
    return json.dumps(mentions, indent=2)


@mcp.tool()
def get_user_profile(username: str) -> str:
    """Look up a Twitter user's profile by their username.

    Returns their name, bio, follower/following counts, and tweet count.

    Args:
        username: Twitter username without the @ sign (e.g. "elonmusk")
    """
    tw = _get_twitter()
    user = tw.get_user(username)
    return json.dumps(user, indent=2)


@mcp.tool()
def get_tweet(tweet_id: str) -> str:
    """Get a specific tweet by its ID.

    Returns the full tweet text, author, engagement metrics, and conversation context.

    Args:
        tweet_id: The numeric tweet ID (e.g. "1234567890")
    """
    tw = _get_twitter()
    tweet = tw.get_tweet(tweet_id)
    return json.dumps(tweet, indent=2)


@mcp.tool()
def search_tweets(query: str, max_results: int = 10) -> str:
    """Search recent tweets by keyword or phrase.

    Searches the last 7 days of public tweets. Retweets are excluded.
    Returns tweets with text, author, engagement metrics, and URLs.

    Args:
        query: Search query (e.g. "AI startups", "from:username", "#buildinpublic")
        max_results: Number of results to return (10-100, default 10)
    """
    tw = _get_twitter()
    tweets = tw.search(query, max_results)
    return json.dumps(tweets, indent=2)


@mcp.tool()
def post_tweet(text: str) -> str:
    """Post a tweet from the authenticated user's account.

    The tweet will be posted immediately and publicly visible.

    Args:
        text: The tweet content (max 280 characters)
    """
    if len(text) > 280:
        return json.dumps({"error": f"Tweet is {len(text)} characters. Max is 280."})

    tw = _get_twitter()
    result = tw.post_tweet(text)
    return json.dumps(result, indent=2)


@mcp.tool()
def reply_to_tweet(tweet_id: str, text: str) -> str:
    """Reply to a specific tweet.

    Posts a public reply to the given tweet from the authenticated user's account.

    Args:
        tweet_id: The ID of the tweet to reply to
        text: The reply text (max 280 characters)
    """
    if len(text) > 280:
        return json.dumps({"error": f"Reply is {len(text)} characters. Max is 280."})

    tw = _get_twitter()
    result = tw.reply(tweet_id, text)
    return json.dumps(result, indent=2)


@mcp.tool()
def like_tweet(tweet_id: str) -> str:
    """Like a tweet.

    Args:
        tweet_id: The ID of the tweet to like
    """
    tw = _get_twitter()
    result = tw.like(tweet_id)
    return json.dumps(result, indent=2)


@mcp.tool()
def retweet(tweet_id: str) -> str:
    """Retweet a tweet.

    Args:
        tweet_id: The ID of the tweet to retweet
    """
    tw = _get_twitter()
    result = tw.retweet(tweet_id)
    return json.dumps(result, indent=2)


@mcp.tool()
def follow_user(username: str) -> str:
    """Follow a Twitter user.

    Args:
        username: Twitter username without the @ sign (e.g. "elonmusk")
    """
    tw = _get_twitter()
    result = tw.follow(username)
    return json.dumps(result, indent=2)


# ─────────────────────────────────────────────────────────────────────
# PAID TIER — AI-powered features via ShipPost API
# ─────────────────────────────────────────────────────────────────────


@mcp.tool()
def find_opportunities(niche: str = "", max_results: int = 10) -> str:
    """Scan my timeline and find the best tweets to reply to, scored by relevance.

    Uses AI to analyze each tweet and score it on:
    - Relevance to your niche/expertise
    - Engagement potential (will a reply get seen?)
    - Reply opportunity (can you add genuine value?)

    Returns scored tweets with suggested reply angles.

    Requires a ShipPost API key (SHIPPOST_API_KEY). Get one at https://shippost.ai

    Args:
        niche: Your area of expertise (e.g. "AI SaaS", "indie hacking"). Auto-detected from your profile if not set.
        max_results: Number of opportunities to return (default 10)
    """
    api_key = _get_shippost_key()
    if not api_key:
        return json.dumps({
            "error": "This feature requires a ShipPost API key.",
            "signup": "https://shippost.ai",
            "tip": "Set SHIPPOST_API_KEY in your MCP server config to unlock AI features.",
        })

    import httpx
    resp = httpx.post(
        "https://shippost.ai/api/mcp/find-opportunities",
        json={"niche": niche, "max_results": max_results},
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=60,
    )
    if resp.status_code != 200:
        return json.dumps({"error": f"ShipPost API error: {resp.status_code}", "detail": resp.text[:300]})
    return resp.text


@mcp.tool()
def draft_reply(tweet_id: str, tweet_text: str, tweet_author: str) -> str:
    """Draft a reply to a tweet in your voice using AI.

    Analyzes the tweet and generates a reply that matches your writing style.
    Returns a DRAFT — does not post automatically. Use reply_to_tweet() to post.

    Requires a ShipPost API key (SHIPPOST_API_KEY). Get one at https://shippost.ai

    Args:
        tweet_id: The ID of the tweet to reply to
        tweet_text: The text of the tweet you're replying to
        tweet_author: The author's username (without @)
    """
    api_key = _get_shippost_key()
    if not api_key:
        return json.dumps({
            "error": "This feature requires a ShipPost API key.",
            "signup": "https://shippost.ai",
            "tip": "Set SHIPPOST_API_KEY in your MCP server config to unlock AI features.",
        })

    import httpx
    resp = httpx.post(
        "https://shippost.ai/api/mcp/draft-reply",
        json={
            "tweet_id": tweet_id,
            "tweet_text": tweet_text,
            "tweet_author": tweet_author,
        },
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=30,
    )
    if resp.status_code != 200:
        return json.dumps({"error": f"ShipPost API error: {resp.status_code}", "detail": resp.text[:300]})
    return resp.text


@mcp.tool()
def draft_tweet(topic: str, style: str = "engaging") -> str:
    """Draft an original tweet about a topic in your voice using AI.

    Returns a DRAFT — does not post automatically. Use post_tweet() to post.

    Requires a ShipPost API key (SHIPPOST_API_KEY). Get one at https://shippost.ai

    Args:
        topic: What the tweet should be about
        style: Writing style — "informative", "engaging", "controversial", "storytelling", or "promotional"
    """
    api_key = _get_shippost_key()
    if not api_key:
        return json.dumps({
            "error": "This feature requires a ShipPost API key.",
            "signup": "https://shippost.ai",
            "tip": "Set SHIPPOST_API_KEY in your MCP server config to unlock AI features.",
        })

    import httpx
    resp = httpx.post(
        "https://shippost.ai/api/mcp/draft-tweet",
        json={"topic": topic, "style": style},
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=30,
    )
    if resp.status_code != 200:
        return json.dumps({"error": f"ShipPost API error: {resp.status_code}", "detail": resp.text[:300]})
    return resp.text


@mcp.tool()
def draft_thread(topic: str, length: int = 5, style: str = "informative") -> str:
    """Draft a tweet thread about a topic in your voice using AI.

    Returns DRAFTS — does not post. Review and use post_tweet() for each.

    Requires a ShipPost API key (SHIPPOST_API_KEY). Get one at https://shippost.ai

    Args:
        topic: What the thread should be about
        length: Number of tweets in the thread (3-15, default 5)
        style: Writing style — "informative", "engaging", "controversial", "storytelling"
    """
    api_key = _get_shippost_key()
    if not api_key:
        return json.dumps({
            "error": "This feature requires a ShipPost API key.",
            "signup": "https://shippost.ai",
            "tip": "Set SHIPPOST_API_KEY in your MCP server config to unlock AI features.",
        })

    import httpx
    resp = httpx.post(
        "https://shippost.ai/api/mcp/draft-thread",
        json={"topic": topic, "length": length, "style": style},
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=60,
    )
    if resp.status_code != 200:
        return json.dumps({"error": f"ShipPost API error: {resp.status_code}", "detail": resp.text[:300]})
    return resp.text


@mcp.tool()
def analyze_account(username: str) -> str:
    """Analyze a Twitter account — who they are, what they post about, engagement patterns.

    Useful for deciding whether to engage with someone or understanding their audience.

    Requires a ShipPost API key (SHIPPOST_API_KEY). Get one at https://shippost.ai

    Args:
        username: Twitter username without @ (e.g. "elonmusk")
    """
    api_key = _get_shippost_key()
    if not api_key:
        return json.dumps({
            "error": "This feature requires a ShipPost API key.",
            "signup": "https://shippost.ai",
            "tip": "Set SHIPPOST_API_KEY in your MCP server config to unlock AI features.",
        })

    import httpx
    resp = httpx.post(
        "https://shippost.ai/api/mcp/analyze-account",
        json={"username": username},
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=60,
    )
    if resp.status_code != 200:
        return json.dumps({"error": f"ShipPost API error: {resp.status_code}", "detail": resp.text[:300]})
    return resp.text


@mcp.tool()
def get_performance(days: int = 7) -> str:
    """Get engagement analytics on your recent tweets.

    Shows which tweets performed best, what's working, and trends.

    Requires a ShipPost API key (SHIPPOST_API_KEY). Get one at https://shippost.ai

    Args:
        days: Number of days to analyze (default 7)
    """
    api_key = _get_shippost_key()
    if not api_key:
        return json.dumps({
            "error": "This feature requires a ShipPost API key.",
            "signup": "https://shippost.ai",
            "tip": "Set SHIPPOST_API_KEY in your MCP server config to unlock AI features.",
        })

    import httpx
    resp = httpx.post(
        "https://shippost.ai/api/mcp/performance",
        json={"days": days},
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=30,
    )
    if resp.status_code != 200:
        return json.dumps({"error": f"ShipPost API error: {resp.status_code}", "detail": resp.text[:300]})
    return resp.text


# ─────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────


def main():
    mcp.run()


if __name__ == "__main__":
    main()
