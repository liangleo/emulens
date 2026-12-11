# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| 1.x | Yes |
| 0.x | No |

## Reporting a vulnerability

Please use GitHub's private vulnerability reporting: open the repository's **Security** tab and choose **Report a vulnerability**. Do not open a public issue for security reports.

We aim to acknowledge reports within 5 business days.

## Security model

EmuLens is a local developer tool:

- The HTTP server binds `127.0.0.1` by default and has no authentication. Do not expose it to untrusted networks.
- ADB grants broad control over connected devices. Only run EmuLens against devices you are authorized to control.
- Uploaded images are limited to 20 MB and written to temporary files that are removed after processing.
- Screenshots and OCR output are written to `output/` and are gitignored.
- Models are loaded from the local filesystem or PaddleX's cache; no user screenshots are uploaded to third-party services by EmuLens itself.

## Dependencies

Security fixes in dependencies are handled by updating `uv.lock`. Please report outdated vulnerable dependencies as a regular issue if they are not exploitable through EmuLens.