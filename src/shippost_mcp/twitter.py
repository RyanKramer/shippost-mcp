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

import httpx

logger = logging.getLogger(__name__)

TWITTER_API = "https://api.twitter.com/2"
TWITTER_TOKEN_URL = "https://api.twitter.com/2/oauth2/token"

# Where we persist refreshed tokens between MCP server restarts
TOKEN_CACHE_PATH = Path.home() / ".shippost-mcp" / "tokens.json"


class TwitterClient:
    """Twitter API v2 client with automatic token refresh."""

    def __init__(self):
        self.client_id = os.environ.get("TWITTER_CLIENT_ID", "")
        self.access_token = os.environ.get("TWITTER_ACCESS_TOKEN", "")
        self.refresh_token = os.environ.get("TWITTER_REFRESH_TOKEN", "")
        self.user_id = os.environ.get("TWITTER_USER_ID", "")
        self.username = os.environ.get("TWITTER_USERNAME", "")
        self.token_expires_at = 0.0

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
