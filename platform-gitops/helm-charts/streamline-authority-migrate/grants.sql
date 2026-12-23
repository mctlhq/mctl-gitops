-- Column grants for streamline_authority_reader, run after the released binary
-- has added authority_generation. Safe to repeat. The role itself is a shared-pg
-- managed role; this fails if it does not exist yet.
\set ON_ERROR_STOP on
BEGIN;
GRANT CONNECT ON DATABASE "mctl-api" TO streamline_authority_reader;
GRANT USAGE ON SCHEMA public TO streamline_authority_reader;
GRANT SELECT (id, status, kind, authority_generation)
  ON public.principals TO streamline_authority_reader;
GRANT SELECT (id, principal_id, provider, issuer, subject, verified_at, revoked_at, authority_generation)
  ON public.external_identities TO streamline_authority_reader;
-- A GRANT without the right to grant only warns, so check the result.
DO $$
DECLARE
  r constant name := 'streamline_authority_reader';
  t text;
BEGIN
  IF NOT has_database_privilege(r, current_database(), 'CONNECT')
     OR NOT has_schema_privilege(r, 'public', 'USAGE') THEN
    RAISE EXCEPTION 'reader cannot reach the database';
  END IF;
  IF (SELECT string_agg(c.relname || '.' || a.attname, ',' ORDER BY c.relname || '.' || a.attname COLLATE "C")
      FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid
      WHERE a.attrelid IN ('public.principals'::regclass, 'public.external_identities'::regclass)
        AND a.attnum > 0 AND NOT a.attisdropped
        AND has_column_privilege(r, a.attrelid, a.attnum, 'SELECT')) IS DISTINCT FROM
     'external_identities.authority_generation,external_identities.id,external_identities.issuer,'
     'external_identities.principal_id,external_identities.provider,external_identities.revoked_at,'
     'external_identities.subject,external_identities.verified_at,principals.authority_generation,'
     'principals.id,principals.kind,principals.status' THEN
    RAISE EXCEPTION 'reader does not read exactly the 12 expected columns';
  END IF;
  FOREACH t IN ARRAY ARRAY['public.principals', 'public.external_identities'] LOOP
    IF has_table_privilege(r, t, 'SELECT,INSERT,UPDATE,DELETE,TRUNCATE') THEN
      RAISE EXCEPTION 'reader holds a table-wide privilege on %', t;
    END IF;
    IF has_any_column_privilege(r, t, 'INSERT,UPDATE,REFERENCES') THEN
      RAISE EXCEPTION 'reader can write columns of %', t;
    END IF;
  END LOOP;
END
$$;
COMMIT;
