# Database design

Revision 0002 seeds the eight Acme requirements in controls, adds tenant and active flags to documents and adds audit_head to assessments. LangGraph manages its own checkpoint tables. Include them in retention and access controls. For high risk an initial approval leaves the case awaiting_review. A different reviewer must approve the final decision. Earlier reviews remain in review.prior.

Alembic revision 0001 enables pgvector and creates three tables. Apply it before starting API traffic. The migration account requires permission to install the extension or a preinstalled extension.

| Table | Key and indexes | Contents |
| --- | --- | --- |
| assessments | UUID string primary key, (org, created), (state, available) | Author, normalized payload, created time, current state, next delivery or lease expiry, attempt counter, event revision, plan, source snapshot, report, failure code and review |
| events | Integer key and unique (assessment_id, seq) | Foreign key to the assessment, UTC timestamp, actor, stage and structured metadata |
| documents | Stable corpus ID | Domain, kind, source JSON, searchable text, embedding configuration and 1,536-dimensional vector |

The application creates the case and first event in one transaction. Every worker update locks the case and confirms the current attempt before writing. A review locks the same row and serializes decisions from awaiting_review. Events are append-only through application methods. The database administrator can modify these records.

The dispatcher selects due rows with FOR UPDATE SKIP LOCKED and moves the next delivery time forward before publishing. A failed publish becomes eligible again after 60 seconds. A claim leases execution for ten minutes. Recovery allows three attempts after interrupted execution. Handled failures become terminal immediately.

The index command computes embeddings first, then transactionally replaces the shared corpus. Case snapshots survive replacement. The seed corpus uses exact pgvector scans and PostgreSQL text search. Benchmark query plans before adding HNSW and GIN indexes for larger corpora. Reindex whenever the embedding provider, deployment or corpus changes.

Protect backups as sensitive data. Test restores in isolation before release. Downgrading 0001 drops all three tables and is only appropriate for disposable databases.
