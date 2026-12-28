# Development log

## Project brief

Yigit Bozbay defined the portfolio goal, subject matter, required capabilities, technologies, and synthetic-only data boundary. The supplied blueprint proposed a compact reference dataset and acceptance workflow. Its fixture shape and baseline/correction targets informed the demo.

## Implementation decisions made during AI-assisted development

- Implemented the UI with browser-native HTML, CSS, and JavaScript served by FastAPI. This keeps installation in one Python environment and keeps the browser on the API origin.
- Supplied 13 default rules spanning requiredness, uniqueness, ISO date validity, number parsing, inclusive ranges, allowed values, date order, and conditional consent.
- Used stable normalized visit IDs for comparison when unique, with a disclosed positional fallback. The application stores only keyed finding identities, calculated metrics, and rule metadata.
- Chose an English UI and documentation, with local deployment as the trust boundary. No external service is required for validation or the built-in demo.
- Verified exact seeded findings, negative controls, and the remediation workflow with automated tests and browser interaction.

The implementation, tests, documentation, and portfolio copy were produced with AI assistance. The recorded project-brief decisions above came from the user's request. The implementation choices above were made during this session and are available for review in the source.
