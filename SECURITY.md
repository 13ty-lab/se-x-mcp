# Security Policy

Se-X MCP is designed as a **local/private** research tool.

## Supported posture

- Run services on loopback (`127.0.0.1`) only.
- Do not expose SearXNG/MCP ports to the public internet.
- Keep `SE_X_ALLOW_PRIVATE_FETCH=0` by default. Set it to `1` only for conscious local/dev cases (it weakens SSRF protections).
- Do not commit secrets (`.env`, tokens). Use `.env.example` as a template.

## Reporting a vulnerability

Please report security issues privately by email:

- **spARK Tree** — <sparktreehere@gmail.com>

Include:
- affected file/component and version/commit,
- reproduction steps or proof of concept,
- impact assessment (what an attacker can do),
- any suggested mitigation.

Please do not open public issues for unpatched vulnerabilities.
