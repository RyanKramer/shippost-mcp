# MCP Registry Submission Guide

## 1. Official MCP Registry (registry.modelcontextprotocol.io)

The official registry accepts submissions via PR to the GitHub repo.

**Steps:**
1. Fork https://github.com/modelcontextprotocol/registry
2. Add your server entry to the registry
3. Submit a PR with:
   - Server name: `shippost-mcp`
   - Description: "Twitter/X tools for AI agents — read timelines, post tweets, search, engage, with optional AI-powered reply drafting and opportunity scoring"
   - Category: Social Media
   - Install: `pip install shippost-mcp`
   - Source: https://github.com/shippost-ai/shippost-mcp (publish this first)
   - Keywords: twitter, x, social-media, tweets, engagement, replies

## 2. mcp.so

1. Go to https://mcp.so
2. Click "Submit Server"
3. Fill in the GitHub repo URL
4. It auto-extracts metadata from README

## 3. Smithery.ai

1. Go to https://smithery.ai
2. Create account
3. Click "Publish"
4. Point to your npm/PyPI package or GitHub repo
5. Add a `smithery.yaml` to your repo root:

```yaml
name: shippost-mcp
description: Twitter/X tools for AI agents
category: social-media
install:
  pip: shippost-mcp
configuration:
  required:
    - name: TWITTER_ACCESS_TOKEN
      description: Your Twitter OAuth 2.0 access token
  optional:
    - name: TWITTER_REFRESH_TOKEN
      description: Refresh token for auto-renewal
    - name: TWITTER_CLIENT_ID
      description: Your Twitter app's client ID
    - name: SHIPPOST_API_KEY
      description: ShipPost API key for AI features (https://shippost.ai)
```

## 4. awesome-mcp-servers (GitHub lists)

Submit PRs to these curated lists:
- https://github.com/appcypher/awesome-mcp-servers (5.3K stars)
- https://github.com/wong2/awesome-mcp-servers (3.8K stars)

Add under "Social Media" or "Communication" category.

## Pre-requisites before submitting

- [ ] Publish to PyPI: `cd shippost-mcp && ./publish.sh`
- [ ] Create public GitHub repo: `shippost-ai/shippost-mcp`
- [ ] Add LICENSE file (MIT)
- [ ] Ensure README has clear install instructions
- [ ] Test that `pip install shippost-mcp && shippost-mcp` works
