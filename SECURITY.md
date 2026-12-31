# Security & Privacy Policy

## Credential Hygiene
- **Never commit secrets**: `.env`, API tokens, OAuth refresh tokens, SSH keys (`*.pem`, `*.key`), webhook URLs, and bucket credentials are excluded via `.gitignore` and must only be supplied via environment variables or a secret manager.
- **No hardcoded infrastructure identifiers**: Cloud project IDs, storage bucket names, private server IPs, and personal handles are never embedded in source files.

## Content Integrity & Licensing Safeguards
- **Verbatim grounding**: Claims must reference verified records stored in the SQLite evidence ledger before rendering.
- **License allowlist**: Third-party assets and citations are checked against an explicit allowlist of open licenses (`CC0`, `CC-BY-4.0`, `PUBLIC-DOMAIN`, `SELF-GENERATED`, `OPEN-ACCESS-ABSTRACT`). Any unverified or restrictive license fails QA automatically.
- **Human-in-the-loop staging**: Outputs stage into `data/queue/pending/` together with `sources.json` and `qa_report.json` for review prior to publication.
- **Synthetic media transparency**: Generated narration or visual illustrations should always be disclosed according to platform policies.

## Reporting a Vulnerability
If you discover a security issue in CiteForge, please open a private security advisory on GitHub rather than posting exploit details in a public issue.
