# Security policy

GuardianOS `0.2.0-rc3` is a local, synthetic demonstration. This release candidate has received source audit, automated regression testing (SQLite, PostgreSQL, Python 3.12 and 3.14), and dependency advisory checks. It has no independent security certification or production support commitment.

## Report a suspected issue

Use the repository's [private vulnerability reporting form](https://github.com/pds-37/Guardian-Os/security/advisories/new) if enabled. If it is unavailable, ask for a private contact channel through a public issue with no vulnerability details. Keep technical details private until a fix or coordinated disclosure is agreed.

Include the revision, operating system, affected component, expected authorization decision and observed behavior. Supply a minimal reproduction with a disposable database, synthetic inputs and redacted logs. Never send an actual key, JWT, password, database, unredacted environment file or private prompt.

Only test a local copy you control. Avoid shared infrastructure, disruptive traffic, real credentials and third-party targets. Reports about bypassing review, cross-agent access, retained sensitive data, execution replay, unsafe error handling and dependency issues are especially useful.

## Running the demonstration safely

- Bind Uvicorn to loopback with `--no-proxy-headers`. Leave registration disabled. Keep the signing key, database and developer credentials outside version control. Use a dedicated demo account and a fresh database.
- Treat the operator console and every administrator as trusted. Avoid using sensitive inputs even when testing the sensitive-data detector. Keep screenshots and exports synthetic.
- Revoke a compromised agent key through **Developer Keys** and suspend the affected agent. A signing key change followed by a restart invalidates existing session tokens. Agent keys require separate revocation. Browser sign-out clears local state only.
- If any credential from an earlier local build was real or reused elsewhere, rotate it at its issuer before sharing or relying on that environment. Removing a file from an archive cannot revoke credentials.
- Install from the reviewed lockfiles. Re-run the [verification commands](docs/VERIFICATION.md) after dependency or policy changes.

Read the [threat model](docs/THREAT_MODEL.md) for the exact enforcement boundary and residual risks.
