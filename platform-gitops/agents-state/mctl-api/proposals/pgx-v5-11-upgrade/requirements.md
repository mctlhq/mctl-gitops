# Upgrade pgx to v5.11

## Context
We use pgx 5.8 for identities and audit logs. v5.11 redacts passwords in connection-string errors, rejects NUL bytes in startup parameters, and adds bounds checks against malformed binary data. It requires Go >= 1.25 and changes connection-string parsing to match libpq.

## User stories
- AS a security owner I WANT credentials never to appear in error logs SO THAT leaks via logs are prevented.

## Acceptance criteria (EARS)
- WHEN the service builds THE SYSTEM SHALL depend on pgx v5.11.0 or newer.
- WHEN a connection error includes the connection string THE SYSTEM SHALL NOT expose the password in logs.
- WHEN the service starts with the production DATABASE_URL THE SYSTEM SHALL connect successfully.
- IF the connection string parses differently under libpq rules THEN THE SYSTEM SHALL fail the pre-deploy check rather than start.

## Out of scope
- Pool tuning, ORM adoption.
