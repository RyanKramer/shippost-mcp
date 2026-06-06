import os
import unittest
from unittest.mock import patch

from shippost_mcp.twitter import HermesTweetClient, TwitterClient


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code
        self.text = "response text"

    def json(self):
        return self.payload


class FakeHttpClient:
    requests = []
    payload = {}

    def __init__(self, timeout):
        self.timeout = timeout

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def get(self, url, params=None, headers=None):
        self.requests.append({
            "url": url,
            "params": params,
            "headers": headers,
            "timeout": self.timeout,
        })
        return FakeResponse(self.payload)


class HermesTweetClientTest(unittest.TestCase):
    def setUp(self):
        FakeHttpClient.requests = []
        FakeHttpClient.payload = {}

    def tearDown(self):
        for name in (
            "SHIPPOST_READ_BACKEND",
            "HERMES_TWEET_READ_BACKEND",
            "HERMES_TWEET_API_KEY",
            "XQUIK_API_KEY",
            "HERMES_TWEET_BASE_URL",
            "XQUIK_BASE_URL",
        ):
            os.environ.pop(name, None)

    def test_backend_enabled_by_ship_post_env(self):
        os.environ["SHIPPOST_READ_BACKEND"] = "hermes"

        self.assertTrue(HermesTweetClient.enabled())

    @patch("shippost_mcp.twitter.httpx.Client", FakeHttpClient)
    def test_search_uses_xquik_headers_and_normalizes_tweets(self):
        os.environ["SHIPPOST_READ_BACKEND"] = "hermes"
        os.environ["XQUIK_API_KEY"] = "xq_test"
        os.environ["XQUIK_BASE_URL"] = "https://example.com/api"
        FakeHttpClient.payload = {
            "data": [
                {
                    "tweetId": "123",
                    "fullText": "hello",
                    "author": {"username": "alice", "followers": 42},
                    "metrics": {"likes": 5, "retweets": 2, "replies": 1},
                    "createdAt": "2026-01-01T00:00:00Z",
                }
            ]
        }

        result = TwitterClient().search("AI agents", 25)

        self.assertEqual(result[0]["id"], "123")
        self.assertEqual(result[0]["text"], "hello")
        self.assertEqual(result[0]["author"], "@alice")
        self.assertEqual(result[0]["author_followers"], 42)
        self.assertEqual(result[0]["likes"], 5)
        self.assertEqual(FakeHttpClient.requests[0]["url"], "https://example.com/api/api/v1/x/tweets/search")
        self.assertEqual(FakeHttpClient.requests[0]["params"], {"q": "AI agents", "limit": "25"})
        self.assertEqual(FakeHttpClient.requests[0]["headers"], {"x-api-key": "xq_test"})

    @patch("shippost_mcp.twitter.httpx.Client", FakeHttpClient)
    def test_get_user_accepts_bearer_compatible_key(self):
        os.environ["HERMES_TWEET_READ_BACKEND"] = "xquik"
        os.environ["HERMES_TWEET_API_KEY"] = "token"
        FakeHttpClient.payload = {
            "user": {
                "id": "u1",
                "name": "Alice",
                "username": "alice",
                "description": "builder",
                "public_metrics": {
                    "followers_count": 10,
                    "following_count": 3,
                    "tweet_count": 7,
                },
            }
        }

        result = TwitterClient().get_user("@alice")

        self.assertEqual(result["id"], "u1")
        self.assertEqual(result["username"], "alice")
        self.assertEqual(result["bio"], "builder")
        self.assertEqual(result["followers"], 10)
        self.assertEqual(FakeHttpClient.requests[0]["headers"], {"Authorization": "Bearer token"})
        self.assertEqual(FakeHttpClient.requests[0]["url"], "https://xquik.com/api/v1/x/users/alice")


if __name__ == "__main__":
    unittest.main()
