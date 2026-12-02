# O14 spike (R1 step 3)

Run on 2026-12-02 against the Echo sandbox (EnerGov 2026.1.1.17) with `.tools/bin/uv run python -m scripts.spikes.o14_transport`, through the R1 connection layer on its default transport, `pymssql` (D28). Reads only, each inside a transaction that is rolled back. No server name, login, password, setting value or row value is printed.

```
PASS  connect with TLS settings from the .env                           0.38s
PASS  fingerprint read by fixed code                                    database energov_prod, build 2026.1.1.17, application URL present: True
PASS  one transaction spans several execute calls (Phase 4 needs this)  @@TRANCOUNT 1, 1, then 0 after ROLLBACK
PASS  values with separators and newlines survive                       
PASS  typed values                                                      money Decimal, datetime2 datetime, uniqueidentifier UUID
PASS  several result sets in one call                                   
PASS  parameters are bound, not spliced                                 
PASS  result columns trace to source table and column (masking)         [('NAME', 'CAFEE', 'NAME'), ('who', 'CAFEE', 'LASTCHANGEDBY')]
PASS  object catalog read once                                          18542 distinct object names; reserved keywords that are also object names: none
PASS  every allowlisted table exists                                    42 tables; missing: none
PASS  an allowlisted SELECT through ReadSession                         3 rows, budget left 47
PASS  masked column comes back masked                                   
PASS  refused: SELECT TOP (1) NAME FROM SETTINGS                        ReadRefused
PASS  refused: SELECT TOP (1) NAME FROM energov_prod.dbo.PMPERMITTYPE   ReadRefused
PASS  no transaction left open                                          
```

The first choice, Microsoft's `mssql-python`, reached the server but could not start TLS on this Mac: its bundled ODBC Driver 18 loads OpenSSL 1.0, 1.1 or 3.0 only from Homebrew's unversioned `openssl` path, which here holds OpenSSL 4 (`openssl@3` is installed beside it, and a library search path does not help, because the driver loads a fixed path). `pymssql` bundles FreeTDS and OpenSSL 3 in its wheel and connected with encryption required (`sys.dm_exec_connections.encrypt_option` TRUE). FreeTDS does not verify the server certificate without a CA file, the same as the sandbox's `TrustServerCertificate=yes`; the connection layer refuses an environment whose `.env` asks for verification under `pymssql`.
