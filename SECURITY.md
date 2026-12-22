# Security Policy

## Reporting Security Vulnerabilities

If you discover a security vulnerability in Midna, please help us by reporting it responsibly.

**Please do NOT report security vulnerabilities through public GitHub issues.**

Instead, please report security vulnerabilities by emailing:
- **Maintainer Email**: [jasemmanita@viraxi.tech](mailto:jasemmanita@viraxi.tech)
- **Org Contact**: [contact@viraxi.tech](mailto:contact@viraxi.tech)
- **Subject**: `[SECURITY] Midna Vulnerability Report`

### What to Include

When reporting a security vulnerability, please include:

1. **Description**: A clear description of the vulnerability
2. **Impact**: What an attacker could achieve by exploiting this vulnerability
3. **Steps to Reproduce**: Detailed steps to reproduce the issue
4. **Affected Versions**: Which versions of Midna are affected
5. **Mitigation**: Any workarounds or mitigations you've identified

### Our Commitment

- We will acknowledge receipt of your report within 48 hours
- We will provide a more detailed response within 7 days indicating our next steps
- We will keep you informed about our progress throughout the process
- We will credit you (if desired) once the issue is resolved

### Security Measures

Midna implements several security measures:

- **Automated Security Scanning**: Every push and pull request to main is scanned with Bandit and pip-audit, and again weekly
- **No Runtime Dependencies**: Midna uses only the Python standard library
- **Read-Only by Design**: Midna never installs, removes or runs packages

### Known Security Considerations

- Midna sends package names to PyPI over HTTPS to look them up
- Midna reads files but never writes them: Python files under paths the user passes, `pyproject.toml` and requirements files (including those named in a checked install command), and the metadata of installed packages for `midna status`
- A package that Midna allows is not guaranteed safe: checks catch wrong, invented and look-alike names, not malicious code in a real package

### Responsible Disclosure

We kindly ask that you:

- Give us reasonable time to fix the issue before public disclosure
- Avoid accessing or modifying user data
- Do not perform DoS attacks or degrade services
- Respect rate limits and other protective measures

Thank you for helping keep Midna and its users secure!