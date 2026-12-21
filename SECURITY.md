# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability in this project, please report it privately:

1. **Do not open a public GitHub issue.**
2. Email reuben@hummbl.io using the [organization policy](https://github.com/hummbl-io/.github/blob/main/SECURITY.md). Include the affected revision and impact.
3. Use synthetic examples. Omit stream keys, account identifiers, signed URLs, credentials and raw publisher logs.

We aim to respond within 48 hours and coordinate a responsible disclosure timeline.

## Scope

This policy covers the code in this repository only. For vulnerabilities in
dependencies, report them to the upstream maintainer. The RTMP stream key is
never passed in a child process argument list; see `src/hummbl_broadcast/publisher.py`
and `tests/test_publisher_security.py` for the property that enforces it.

## Standard

This repository adheres to the HUMMBL Organization Security Standards. The
canonical fleet rules live in the shared governance corpus (`~/.agents/rules/`
on fleet hosts). `hummbl-io/hummbl-governance` (internal repo — fleet members only) is archived and retained for
history only.

Automated dependency updates are configured in `.github/dependabot.yml`, and
GitHub secret scanning is enabled for this repository.
