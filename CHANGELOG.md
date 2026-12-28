# Changelog

All notable changes to Flangomiu are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Optional Immich integration: pick pictures from a central Immich instance
  and reference them live (events, knowledge/Markdown, pinboard).
- Immich picker with month/year date filter, search, and automatic infinite
  scrolling.
- Public `GET /api/version` endpoint returning app version and Git commit
  (`APP_VERSION` / `GIT_SHA`, configurable via Docker build args).
- Changelog.
- The app shell shows the current version and commit hash in a small footer
  (desktop sidebar and mobile page bottom).

### Changed

- The app version is now maintained centrally in the repository's root
  `VERSION` file; private package metadata uses the placeholder `0.0.0`.

### Fixed

- Pin form: after picking an Immich image and switching to a local file, no
  stale Immich asset ID is sent anymore.
- Immich picker: stale responses from earlier searches no longer overwrite
  newer results.

## [0.1.0] - 2026-12-28

### Added

- Initial version of Flangomiu: diary, knowledge (Markdown), pinboard, events
  with picture galleries, people with accounts and roles, calendar, tasks, and
  shopping lists.
- PWA support with offline access to previously loaded pictures.
- Login protection with rate limits, persistent sessions, and CSRF protection.
- Deployment as a single Docker container with SQLite and a bind mount for
  `/data/flagomiu`.
