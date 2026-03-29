# MCP Registry Submission Guide

## 1. Official MCP Registry (registry.modelcontextprotocol.io) -- PRIMARY

**This is the official registry.** It is NOT a PR to the `modelcontextprotocol/servers` repo (that repo
is only for reference implementations and no longer accepts new server listings). The official registry
lives at https://github.com/modelcontextprotocol/registry and you publish via the `mcp-publisher` CLI.

**Registry URL:** https://registry.modelcontextprotocol.io
**Quickstart guide:** https://github.com/modelcontextprotocol/registry/blob/main/docs/modelcontextprotocol-io/quickstart.mdx

### Step 1: Add verification string to README.md

For PyPI packages, the registry verifies ownership by looking for an `mcp-name:` string in the
package README (which becomes the PyPI description). Add this HTML comment anywhere in README.md:

```markdown
<!-- mcp-name: io.github.shippost-ai/shippost-mcp -->
```

The name format depends on your auth method:
- **GitHub auth:** Must be `io.github.<username-or-org>/<server-name>`
- **DNS auth:** Must be reverse-DNS of your domain, e.g. `ai.shippost/shippost-mcp`

### Step 2: Publish to PyPI

The registry only stores metadata -- the actual package must be on PyPI first.

```bash
cd shippost-mcp && ./publish.sh
```

Verify at: https://pypi.org/project/shippost-mcp/

### Step 3: Install mcp-publisher CLI

```bash
# macOS/Linux
curl -L "https://github.com/modelcontextprotocol/registry/releases/latest/download/mcp-publisher_$(uname -s | tr '[:upper:]' '[:lower:]')_$(uname -m | sed 's/x86_64/amd64/;s/aarch64/arm64/').tar.gz" | tar xz mcp-publisher && sudo mv mcp-publisher /usr/local/bin/

# Or via Homebrew
brew install mcp-publisher
```

### Step 4: Create server.json

Run `mcp-publisher init` in the project directory, or create manually:

```json
{
  "$schema": "https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json",
  "name": "io.github.shippost-ai/shippost-mcp",
  "title": "ShipPost MCP",
  "description": "Twitter/X tools for AI agents -- read timelines, post tweets, search, engage, with optional AI-powered reply drafting and opportunity scoring",
  "repository": {
    "url": "https://github.com/shippost-ai/shippost-mcp",
    "source": "github"
  },
  "version": "0.1.0",
  "packages": [
    {
      "registryType": "pypi",
      "identifier": "shippost-mcp",
      "version": "0.1.0",
      "transport": {
        "type": "stdio"
      },
      "environmentVariables": [
        {
          "name": "TWITTER_ACCESS_TOKEN",
          "description": "Twitter OAuth 2.0 access token",
          "isRequired": true,
          "isSecret": true
        },
        {
          "name": "SHIPPOST_API_KEY",
          "description": "ShipPost API key for AI features (optional, get at https://shippost.ai)",
          "isRequired": false,
          "isSecret": true
        }
      ]
    }
  ]
}
```

**Required fields:** `name`, `description`, `version`
**Optional fields:** `title`, `websiteUrl`, `icons`, `packages`, `remotes`, `repository`, `_meta`
**Package registryType options:** `npm`, `pypi`, `oci`, `nuget`, `mcpb`

### Step 5: Authenticate

```bash
# GitHub OAuth (simplest -- name must start with io.github.<username>/)
mcp-publisher login github

# DNS verification (for custom domain like ai.shippost/)
# Requires adding a TXT record: "v=MCPv1; k=ed25519; p=<PUBLIC_KEY>"
mcp-publisher login dns --domain shippost.ai --private-key <KEY>

# HTTP verification (for custom domain)
# Host file at https://shippost.ai/.well-known/mcp-registry-auth
mcp-publisher login http --domain shippost.ai --private-key <KEY>
```

### Step 6: Publish

```bash
mcp-publisher publish
```

Verify:
```bash
curl "https://registry.modelcontextprotocol.io/v0.1/servers?search=shippost"
```

### Automate with GitHub Actions

Create `.github/workflows/publish-mcp.yml`:

```yaml
name: Publish to MCP Registry
on:
  push:
    tags: ["v*"]
jobs:
  publish:
    runs-on: ubuntu-latest
    permissions:
      id-token: write  # Required for OIDC auth
      contents: read
    steps:
      - uses: actions/checkout@v5
      - name: Install mcp-publisher
        run: |
          curl -L "https://github.com/modelcontextprotocol/registry/releases/latest/download/mcp-publisher_$(uname -s | tr '[:upper:]' '[:lower:]')_$(uname -m | sed 's/x86_64/amd64/;s/aarch64/arm64/').tar.gz" | tar xz mcp-publisher
      - name: Authenticate (OIDC -- no secrets needed)
        run: ./mcp-publisher login github-oidc
      - name: Publish
        run: ./mcp-publisher publish
```

---

## 2. mcp.so (Community Directory)

**Source code:** https://github.com/chatmcp/mcpso
**Website:** https://mcp.so

mcp.so is a community-run directory (not affiliated with the official MCP project). Submission is
done by **opening a GitHub issue** on the `chatmcp/mcpso` repo.

### Submission process

1. Go to https://github.com/chatmcp/mcpso/issues/new
2. Create an issue with this format:

**Title:** `[Submit] shippost-mcp - Twitter/X tools for AI agents`

**Body:**
```markdown
## MCP Server Submission

**Name:** shippost-mcp
**PyPI:** https://pypi.org/project/shippost-mcp/
**GitHub:** https://github.com/shippost-ai/shippost-mcp
**Category:** Social Media
**Transport:** stdio

## Description

Twitter/X MCP server -- give any AI agent Twitter superpowers. Read timelines,
post tweets, search, engage, with optional AI-powered reply drafting.

## Tools

- `get_timeline` -- Read home timeline
- `post_tweet` -- Post a tweet
- `search_tweets` -- Search Twitter
- `get_user_profile` -- Get user profile info
- `reply_to_tweet` -- Reply to a tweet
- (list all tools)

## Installation

```bash
pip install shippost-mcp
```
```

3. The maintainers review and add it to their Supabase database.
4. No PR needed -- issues are the submission mechanism.

---

## 3. Smithery.ai

**Website:** https://smithery.ai
**Docs:** https://smithery.ai/docs/build/publish
**Submit URL:** https://smithery.ai/new

Smithery is a third-party MCP gateway and directory. It supports multiple deployment types.

### Method A: URL-based publishing (for remote/hosted servers)

1. Go to https://smithery.ai/new
2. Enter your server's public HTTPS URL (must support Streamable HTTP transport)
3. Smithery auto-scans your server to extract tools, prompts, and resources
4. No config file needed -- metadata is extracted automatically

Or via CLI:
```bash
smithery mcp publish "https://your-server.com/mcp" -n @your-org/your-server
```

With custom config schema:
```bash
smithery mcp publish "https://your-server.com/mcp" -n @your-org/your-server \
  --config-schema '{"type":"object","properties":{"apiKey":{"type":"string"}}}'
```

### Method B: Static server card (if auto-scan fails)

Host a JSON file at `/.well-known/mcp/server-card.json` on your server's domain with
your server's capabilities and auth details (per MCP specification).

### Notes

- Smithery handles client registration automatically (no OAuth client registration needed)
- Supports icon upload (max 1MB; PNG, JPEG, GIF, SVG, WebP)
- You can update metadata (display name, description) after publishing
- Smithery primarily targets remote/hosted servers, not stdio-only packages

---

## 4. Awesome MCP Servers Lists (GitHub)

Community-curated lists. Submit via PR.

### appcypher/awesome-mcp-servers (5.3K stars)
- **URL:** https://github.com/appcypher/awesome-mcp-servers
- Fork, add entry under appropriate category (e.g., "Social Media"), submit PR

### wong2/awesome-mcp-servers (3.8K stars)
- **URL:** https://github.com/wong2/awesome-mcp-servers
- Same process -- fork, add entry, submit PR

### Entry format (typical)

```markdown
- [shippost-mcp](https://github.com/shippost-ai/shippost-mcp) - Twitter/X tools for AI agents -- read timelines, post tweets, search, engage, with AI-powered reply drafting.
```

---

## Pre-requisites (do these first)

- [ ] Publish to PyPI: `cd shippost-mcp && ./publish.sh`
- [ ] Create public GitHub repo: `shippost-ai/shippost-mcp`
- [ ] Add `<!-- mcp-name: io.github.shippost-ai/shippost-mcp -->` to README.md
- [ ] Add LICENSE file (MIT)
- [ ] Create `server.json` in repo root (see format above)
- [ ] Ensure README has clear install instructions and tool list
- [ ] Test that `pip install shippost-mcp && shippost-mcp` works

## Submission order

1. **Official MCP Registry** -- most important, used by Claude, Cursor, and other MCP clients
2. **mcp.so** -- high-traffic community directory
3. **awesome-mcp-servers lists** -- GitHub discovery
4. **Smithery** -- only if you add a remote/hosted transport option
