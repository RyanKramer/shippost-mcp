"""Lightweight Twitter/X API client for the MCP server.

Handles OAuth 2.0 user tokens with automatic refresh.
No database dependency — tokens come from env vars, refreshed tokens
are written back to a local file so they survive restarts.
"""

import json
import logging
import os
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote, urljoin

import httpx

logger = logging.getLogger(__name__)

TWITTER_API = "https://api.twitter.com/2"
TWITTER_TOKEN_URL = "https://api.twitter.com/2/oauth2/token"
HERMES_TWEET_BASE_URL = "https://xquik.com"

# Where we persist refreshed tokens between MCP server restarts
TOKEN_CACHE_PATH = Path.home() / ".shippost-mcp" / "tokens.json"


def _clamp(value: int, minimum: int, maximum: int) -> int:
    return min(max(value, minimum), maximum)


def _env_first(*names: str, default: str = "") -> str:
    for name in names:
        value = os.environ.get(name, "")
        if value:
            return value
    return default


def _as_dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _find_first_dict(value: Any, keys: tuple[str, ...]) -> dict:
    if isinstance(value, dict):
        for key in keys:
            item = value.get(key)
            if isinstance(item, dict):
                return item
        return value
    return {}


def _find_items(value: Any) -> list[dict]:
    if isinstance(value, list):
        return [_as_dict(item) for item in value if isinstance(item, dict)]
    if not isinstance(value, dict):
        return []
    for key in ("data", "tweets", "results", "items"):
        items = value.get(key)
        if isinstance(items, list):
            return [_as_dict(item) for item in items if isinstance(item, dict)]
        if isinstance(items, dict):
            nested = _find_items(items)
            if nested:
                return nested
    return []


def _text_field(data: dict, *names: str) -> str:
    for name in names:
        value = data.get(name)
        if value is not None:
            return str(value)
    return ""


def _number_field(data: dict, *names: str) -> int:
    for name in names:
        value = data.get(name)
        if isinstance(value, bool):
            continue
        if isinstance(value, int):
            return value
        if isinstance(value, str) and value.isdigit():
            return int(value)
    return 0


def _metric(data: dict, metrics: dict, *names: str) -> int:
    return _number_field(metrics, *names) or _number_field(data, *names)


def _author_username(tweet: dict) -> str:
    author = tweet.get("author") or tweet.get("user") or tweet.get("creator")
    if isinstance(author, str):
        return author.lstrip("@")
    if isinstance(author, dict):
        return _text_field(author, "username", "screen_name", "handle").lstrip("@")
    return _text_field(tweet, "username", "author_username", "screen_name").lstrip("@")


class HermesTweetClient:
    """Optional Hermes Tweet/Xquik backend for public read operations."""

    def __init__(self):
        self.api_key = _env_first("HERMES_TWEET_API_KEY", "XQUIK_API_KEY")
        self.base_url = _env_first(
            "HERMES_TWEET_BASE_URL",
            "XQUIK_BASE_URL",
            default=HERMES_TWEET_BASE_URL,
        ).rstrip("/") + "/"

    @classmethod
    def enabled(cls) -> bool:
        backend = _env_first("SHIPPOST_READ_BACKEND", "HERMES_TWEET_READ_BACKEND").lower()
        return backend in {"hermes", "hermes-tweet", "xquik"}

    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            raise RuntimeError(
                "Hermes Tweet read backend is enabled but no API key is configured. "
                "Set HERMES_TWEET_API_KEY or XQUIK_API_KEY."
            )
        if self.api_key.startswith("xq_"):
            return {"x-api-key": self.api_key}
        return {"Authorization": f"Bearer {self.api_key}"}

    def _request(self, path: str, params: dict[str, str] | None = None) -> Any:
        url = urljoin(self.base_url, path.lstrip("/"))
        with httpx.Client(timeout=30) as client:
            response = client.get(url, params=params, headers=self._headers())
        if response.status_code != 200:
            raise RuntimeError(f"Hermes Tweet API error {response.status_code}: {response.text[:300]}")
        return response.json()

    def get_user(self, username: str) -> dict:
        payload = self._request(f"/api/v1/x/users/{quote(username.lstrip('@'), safe='')}")
        user = _find_first_dict(payload, ("data", "user", "profile", "result"))
        metrics = _as_dict(user.get("public_metrics") or user.get("metrics"))
        handle = _text_field(user, "username", "screen_name", "handle").lstrip("@")
        return {
            "id": _text_field(user, "id", "user_id", "rest_id"),
            "name": _text_field(user, "name", "display_name"),
            "username": handle or username.lstrip("@"),
            "bio": _text_field(user, "bio", "description"),
            "followers": _metric(user, metrics, "followers_count", "followers"),
            "following": _metric(user, metrics, "following_count", "following"),
            "tweet_count": _metric(user, metrics, "tweet_count", "statuses_count", "tweets"),
            "profile_image_url": _text_field(user, "profile_image_url", "avatar_url", "avatar"),
            "created_at": _text_field(user, "created_at", "createdAt"),
        }

    def get_tweet(self, tweet_id: str) -> dict:
        payload = self._request(f"/api/v1/x/tweets/{quote(tweet_id, safe='')}")
        tweet = _find_first_dict(payload, ("data", "tweet", "result"))
        return self._normalize_tweet(tweet)

    def search(self, query: str, max_results: int = 10) -> list[dict]:
        payload = self._request(
            "/api/v1/x/tweets/search",
            {"q": query, "limit": str(_clamp(max_results, 10, 100))},
        )
        return [self._normalize_tweet(tweet) for tweet in _find_items(payload)]

    def _normalize_tweet(self, tweet: dict) -> dict:
        metrics = _as_dict(tweet.get("public_metrics") or tweet.get("metrics"))
        author_data = _as_dict(tweet.get("author") or tweet.get("user") or tweet.get("creator"))
        author_metrics = _as_dict(author_data.get("public_metrics") or author_data.get("metrics"))
        author = _author_username(tweet) or "?"
        tweet_id = _text_field(tweet, "id", "tweet_id", "tweetId", "rest_id")
        return {
            "id": tweet_id,
            "text": _text_field(tweet, "text", "full_text", "fullText", "content"),
            "author": f"@{author}",
            "author_followers": (
                _metric(tweet, metrics, "author_followers", "followers_count", "followers")
                or _metric(author_data, author_metrics, "followers_count", "followers")
            ),
            "likes": _metric(tweet, metrics, "like_count", "likes", "favorite_count"),
            "retweets": _metric(tweet, metrics, "retweet_count", "retweets"),
            "replies": _metric(tweet, metrics, "reply_count", "replies"),
            "impressions": _metric(tweet, metrics, "impression_count", "impressions"),
            "created_at": _text_field(tweet, "created_at", "createdAt"),
            "conversation_id": _text_field(tweet, "conversation_id", "conversationId"),
            "url": _text_field(tweet, "url") or f"https://x.com/{author}/status/{tweet_id}",
        }


class TwitterClient:
    """Twitter API v2 client with automatic token refresh."""

    def __init__(self):
        self.client_id = os.environ.get("TWITTER_CLIENT_ID", "")
        self.access_token = os.environ.get("TWITTER_ACCESS_TOKEN", "")
        self.refresh_token = os.environ.get("TWITTER_REFRESH_TOKEN", "")
        self.user_id = os.environ.get("TWITTER_USER_ID", "")
        self.username = os.environ.get("TWITTER_USERNAME", "")
        self.token_expires_at = 0.0
        self.hermes = HermesTweetClient() if HermesTweetClient.enabled() else None

        # Try loading cached tokens (from a previous refresh)
        self._load_cached_tokens()

    def _load_cached_tokens(self):
        """Load refreshed tokens from disk if they exist."""
        if not TOKEN_CACHE_PATH.exists():
            return
        try:
            data = json.loads(TOKEN_CACHE_PATH.read_text())
            # Only use cached tokens if they're for the same user
            if data.get("client_id") == self.client_id:
                self.access_token = data.get("access_token", self.access_token)
                self.refresh_token = data.get("refresh_token", self.refresh_token)
                self.token_expires_at = data.get("expires_at", 0.0)
                self.user_id = data.get("user_id", self.user_id)
                self.username = data.get("username", self.username)
                logger.info("Loaded cached tokens for @%s", self.username)
        except (json.JSONDecodeError, OSError) as e:
            logger.warning("Could not load cached tokens: %s", e)

    def _save_cached_tokens(self):
        """Persist refreshed tokens to disk."""
        TOKEN_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        TOKEN_CACHE_PATH.write_text(json.dumps({
            "client_id": self.client_id,
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "expires_at": self.token_expires_at,
            "user_id": self.user_id,
            "username": self.username,
        }))

    def _ensure_token(self):
        """Refresh the access token if expired or about to expire."""
        if not self.access_token:
            raise RuntimeError(
                "No Twitter access token configured. "
                "Set TWITTER_ACCESS_TOKEN in your MCP server config."
            )

        # If we have a refresh token and the access token is near expiry, refresh
        if self.refresh_token and self.client_id:
            if time.time() > (self.token_expires_at - 300):  # 5 min buffer
                self._refresh()

    def _refresh(self):
        """Exchange refresh token for a new access token."""
        if not self.refresh_token or not self.client_id:
            return

        try:
            resp = httpx.post(
                TWITTER_TOKEN_URL,
                data={
                    "grant_type": "refresh_token",
                    "refresh_token": self.refresh_token,
                    "client_id": self.client_id,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=15,
            )

            if resp.status_code != 200:
                logger.error("Token refresh failed: %d — %s", resp.status_code, resp.text[:200])
                return

            data = resp.json()
            self.access_token = data["access_token"]
            if data.get("refresh_token"):
                self.refresh_token = data["refresh_token"]
            self.token_expires_at = time.time() + data.get("expires_in", 7200)

            self._save_cached_tokens()
            logger.info("Token refreshed, expires in %ds", data.get("expires_in", 7200))

        except httpx.HTTPError as e:
            logger.error("Token refresh HTTP error: %s", e)

    def _headers(self) -> dict:
        self._ensure_token()
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }

    def _get(self, path: str, params: dict | None = None) -> dict:
        """Make a GET request to the Twitter API."""
        resp = httpx.get(
            f"{TWITTER_API}{path}",
            params=params,
            headers=self._headers(),
            timeout=30,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"Twitter API error {resp.status_code}: {resp.text[:300]}")
        return resp.json()

    def _post(self, path: str, json_body: dict) -> dict:
        """Make a POST request to the Twitter API."""
        resp = httpx.post(
            f"{TWITTER_API}{path}",
            json=json_body,
            headers=self._headers(),
            timeout=30,
        )
        if resp.status_code not in (200, 201):
            raise RuntimeError(f"Twitter API error {resp.status_code}: {resp.text[:300]}")
        return resp.json()

    # ── Read operations ───────────────────────────────────────────────

    def get_me(self) -> dict:
        """Get the authenticated user's profile."""
        data = self._get("/users/me", {
            "user.fields": "description,public_metrics,profile_image_url,created_at",
        })
        user = data.get("data", {})
        metrics = user.get("public_metrics", {})
        return {
            "id": user.get("id", ""),
            "name": user.get("name", ""),
            "username": user.get("username", ""),
            "bio": user.get("description", ""),
            "followers": metrics.get("followers_count", 0),
            "following": metrics.get("following_count", 0),
            "tweet_count": metrics.get("tweet_count", 0),
            "profile_image_url": user.get("profile_image_url", ""),
        }

    def get_timeline(self, max_results: int = 20) -> list[dict]:
        """Get the user's home timeline."""
        if not self.user_id:
            # Fetch user ID if not cached
            me = self.get_me()
            self.user_id = me["id"]
            self.username = me["username"]
            self._save_cached_tokens()

        data = self._get(f"/users/{self.user_id}/timelines/reverse_chronological", {
            "max_results": str(min(max(max_results, 1), 100)),
            "tweet.fields": "author_id,created_at,public_metrics,conversation_id",
            "expansions": "author_id",
            "user.fields": "username,public_metrics",
        })

        authors = {}
        for u in data.get("includes", {}).get("users", []):
            authors[u["id"]] = {
                "username": u.get("username", ""),
                "followers": u.get("public_metrics", {}).get("followers_count", 0),
            }

        tweets = []
        for tweet in data.get("data", []):
            author = authors.get(tweet.get("author_id", ""), {})
            metrics = tweet.get("public_metrics", {})
            tweets.append({
                "id": tweet["id"],
                "text": tweet.get("text", ""),
                "author": f"@{author.get('username', '?')}",
                "author_followers": author.get("followers", 0),
                "likes": metrics.get("like_count", 0),
                "retweets": metrics.get("retweet_count", 0),
                "replies": metrics.get("reply_count", 0),
                "created_at": tweet.get("created_at", ""),
                "url": f"https://x.com/{author.get('username', '_')}/status/{tweet['id']}",
            })

        return tweets

    def get_mentions(self, max_results: int = 20) -> list[dict]:
        """Get recent tweets mentioning the authenticated user."""
        if not self.user_id:
            me = self.get_me()
            self.user_id = me["id"]
            self.username = me["username"]
            self._save_cached_tokens()

        data = self._get(f"/users/{self.user_id}/mentions", {
            "max_results": str(min(max(max_results, 5), 100)),
            "tweet.fields": "author_id,created_at,public_metrics",
            "expansions": "author_id",
            "user.fields": "username,public_metrics",
        })

        authors = {}
        for u in data.get("includes", {}).get("users", []):
            authors[u["id"]] = u.get("username", "")

        tweets = []
        for tweet in data.get("data", []):
            author = authors.get(tweet.get("author_id", ""), "?")
            metrics = tweet.get("public_metrics", {})
            tweets.append({
                "id": tweet["id"],
                "text": tweet.get("text", ""),
                "author": f"@{author}",
                "likes": metrics.get("like_count", 0),
                "replies": metrics.get("reply_count", 0),
                "created_at": tweet.get("created_at", ""),
                "url": f"https://x.com/{author}/status/{tweet['id']}",
            })

        return tweets

    def get_user(self, username: str) -> dict:
        """Get a user's profile by username."""
        if self.hermes:
            return self.hermes.get_user(username)

        data = self._get(f"/users/by/username/{username}", {
            "user.fields": "description,public_metrics,profile_image_url,created_at",
        })
        user = data.get("data", {})
        metrics = user.get("public_metrics", {})
        return {
            "id": user.get("id", ""),
            "name": user.get("name", ""),
            "username": user.get("username", ""),
            "bio": user.get("description", ""),
            "followers": metrics.get("followers_count", 0),
            "following": metrics.get("following_count", 0),
            "tweet_count": metrics.get("tweet_count", 0),
            "profile_image_url": user.get("profile_image_url", ""),
            "created_at": user.get("created_at", ""),
        }

    def get_tweet(self, tweet_id: str) -> dict:
        """Get a specific tweet by ID."""
        if self.hermes:
            return self.hermes.get_tweet(tweet_id)

        data = self._get(f"/tweets/{tweet_id}", {
            "tweet.fields": "author_id,created_at,public_metrics,conversation_id,in_reply_to_user_id",
            "expansions": "author_id",
            "user.fields": "username,public_metrics",
        })
        tweet = data.get("data", {})
        authors = {}
        for u in data.get("includes", {}).get("users", []):
            authors[u["id"]] = u.get("username", "")

        author = authors.get(tweet.get("author_id", ""), "?")
        metrics = tweet.get("public_metrics", {})
        return {
            "id": tweet.get("id", ""),
            "text": tweet.get("text", ""),
            "author": f"@{author}",
            "likes": metrics.get("like_count", 0),
            "retweets": metrics.get("retweet_count", 0),
            "replies": metrics.get("reply_count", 0),
            "impressions": metrics.get("impression_count", 0),
            "created_at": tweet.get("created_at", ""),
            "conversation_id": tweet.get("conversation_id", ""),
            "url": f"https://x.com/{author}/status/{tweet.get('id', '')}",
        }

    def search(self, query: str, max_results: int = 10) -> list[dict]:
        """Search recent tweets."""
        if self.hermes:
            return self.hermes.search(query, max_results)

        data = self._get("/tweets/search/recent", {
            "query": f"{query} -is:retweet lang:en",
            "max_results": str(min(max(max_results, 10), 100)),
            "tweet.fields": "author_id,created_at,public_metrics",
            "expansions": "author_id",
            "user.fields": "username,public_metrics",
        })

        authors = {}
        for u in data.get("includes", {}).get("users", []):
            authors[u["id"]] = {
                "username": u.get("username", ""),
                "followers": u.get("public_metrics", {}).get("followers_count", 0),
            }

        tweets = []
        for tweet in data.get("data", []):
            author = authors.get(tweet.get("author_id", ""), {})
            metrics = tweet.get("public_metrics", {})
            tweets.append({
                "id": tweet["id"],
                "text": tweet.get("text", ""),
                "author": f"@{author.get('username', '?')}",
                "author_followers": author.get("followers", 0),
                "likes": metrics.get("like_count", 0),
                "retweets": metrics.get("retweet_count", 0),
                "replies": metrics.get("reply_count", 0),
                "created_at": tweet.get("created_at", ""),
                "url": f"https://x.com/{author.get('username', '_')}/status/{tweet['id']}",
            })

        return tweets

    # ── Write operations ──────────────────────────────────────────────

    def post_tweet(self, text: str) -> dict:
        """Post a tweet."""
        data = self._post("/tweets", {"text": text})
        tweet = data.get("data", {})
        tweet_id = tweet.get("id", "")
        return {
            "id": tweet_id,
            "text": text,
            "url": f"https://x.com/{self.username}/status/{tweet_id}",
        }

    def reply(self, tweet_id: str, text: str) -> dict:
        """Reply to a tweet."""
        data = self._post("/tweets", {
            "text": text,
            "reply": {"in_reply_to_tweet_id": tweet_id},
        })
        reply_data = data.get("data", {})
        reply_id = reply_data.get("id", "")
        return {
            "id": reply_id,
            "text": text,
            "in_reply_to": tweet_id,
            "url": f"https://x.com/{self.username}/status/{reply_id}",
        }

    def like(self, tweet_id: str) -> dict:
        """Like a tweet."""
        if not self.user_id:
            me = self.get_me()
            self.user_id = me["id"]

        self._post(f"/users/{self.user_id}/likes", {"tweet_id": tweet_id})
        return {"liked": True, "tweet_id": tweet_id}

    def retweet(self, tweet_id: str) -> dict:
        """Retweet a tweet."""
        if not self.user_id:
            me = self.get_me()
            self.user_id = me["id"]

        self._post(f"/users/{self.user_id}/retweets", {"tweet_id": tweet_id})
        return {"retweeted": True, "tweet_id": tweet_id}

    def follow(self, username: str) -> dict:
        """Follow a user by username."""
        if not self.user_id:
            me = self.get_me()
            self.user_id = me["id"]

        target = self.get_user(username)
        self._post(f"/users/{self.user_id}/following", {"target_user_id": target["id"]})
        return {"followed": True, "username": username}
