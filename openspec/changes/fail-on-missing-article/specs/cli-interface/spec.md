## MODIFIED Requirements
### Requirement: Parameter Priority Handling
The system SHALL handle conflicts between URL-embedded article references and the `--art` flag, giving priority to the explicit flag.

#### Scenario: Override URL Article Reference
- **WHEN** user runs `normattiva2md --art 2 "https://...~art5" output.md`
- **THEN** `--art 2` flag SHALL take precedence
- **AND** output SHALL contain only article 2
- **AND** URL's `~art5` SHALL be ignored for filtering purposes
- **AND** system SHALL download the full document (not filtered by URL)

#### Scenario: Nonexistent Article
- **WHEN** user specifies `--art 999`, or a URL with `~art999`, for a document without article 999
- **THEN** system SHALL print an error to stderr: "Articolo 999 non trovato nell'atto"
- **AND** no output SHALL be written, to file or stdout
- **AND** exit code SHALL be 1
