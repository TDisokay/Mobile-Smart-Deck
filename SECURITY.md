# Security

This application can launch programs, send keyboard input, change audio, and power off its Windows host. Run it as your normal user on a trusted private network. Do not port-forward it or expose its HTTP server to the internet. It is a personal local-control tool, not a hardened public web service.

The pairing PIN is available only from a loopback address. Session credentials are stored locally in `.deck-access.json`; never share that file. Reset pairing and restart the server if it is exposed. Local HTTP traffic is not encrypted.

Review logs for personal information before sharing them. For suspected vulnerabilities, do not open a public issue containing credentials or exploit details. Use GitHub's private vulnerability reporting if enabled on the repository; otherwise request a private reporting channel without disclosing the vulnerability publicly.
