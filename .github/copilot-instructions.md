# Project Instructions

- Keep Group 169's booking and validation behavior reproducible. Contextual AI may interpret language, but it must not make calendar decisions or bypass local validation.
- Never add live corporate-calendar calls, real booking credentials, or personal data. AI provider credentials must be supplied through private environment variables.
- Limit the office catalog to exactly three rooms in Gurugram and three rooms in Noida.
- Keep dialogue state, mock calendar behavior, UI, and synthetic fixture responsibilities in their existing modules.
- Validate all user-controlled booking values before lookup or write, and never write without explicit confirmation.
- Add or update `unittest` coverage for behavior changes and run `python -m unittest discover -s tests -v`.
- Do not fabricate screenshots, test outcomes, student contributions, commits, or recording links in documentation.