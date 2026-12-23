-- Page 1 table: where each raw file came from, when, and its fingerprint.
SELECT file, regexp_extract(source_url, '^https?://([^/]+)', 1) AS source_host, source_url,
       downloaded_utc, bytes::BIGINT AS bytes, sha256
FROM read_csv('{manifest}', header = true, all_varchar = true) ORDER BY file;
