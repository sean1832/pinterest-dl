# Security Policy

## Supported Versions

Security fixes go into the [latest release](https://github.com/sean1832/pinterest-dl/releases/latest) only. Check that the problem still exists there before you report it.

## Reporting a Vulnerability

Do not open a public issue or pull request for a security problem.

Report it privately through [GitHub](https://github.com/sean1832/pinterest-dl/security/advisories/new). Only you and the maintainers can see the report until it is published.

Include:

- **Impact**: what an attacker can do, and what they need first.
- **Steps to reproduce**: the exact command or code, and any input file needed.
- **Environment**: `pinterest-dl --version`, `python --version` and your operating system.
- **Suggested fix**: optional.

Remove your own passwords and cookies from the report. `cookies.json` and `--dump` files can both contain a working login session.

## What Counts

Examples of security problems in pinterest-dl:

- Cookies or passwords are exposed, or sent anywhere other than Pinterest.
- A crafted URL, API response or input file writes outside the output directory or runs code.
- A dependency has a known vulnerability that can be triggered through pinterest-dl.

For crashes, blocked requests and failed downloads, open a [bug report](https://github.com/sean1832/pinterest-dl/issues/new?template=bug_report.yml). Report problems in Pinterest itself to Pinterest.
