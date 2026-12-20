# Proposed Brain Layers
1. Input/API: validate claims, cases, and consent before expanding to media.
2. Case Memory: SQLite prototype, later PostgreSQL with tenant isolation.
3. Evidence Registry: source references, provenance, review audit trail.
4. Investigation Module: extract timelines and conflicting statements (future).
5. Psychology Module: grounded communication-analysis only; no mind reading.
6. Spiritual Reflection Module: voluntary ethics/self-awareness prompts; no supernatural truth claims.
7. Reasoning Module: compare hypotheses and cite evidence (future LLM/RAG).
8. Ethics/Policy Gate: no guilt/lie labels, consent, grounded evidence.
9. Review/Reporting Module: unverified items and questions for human follow-up.

## Phase 2 build order
- Authentication + authorisation / user ownership
- PostgreSQL migrations, encrypted files, consent logs, audit trails
- Text extraction with source spans, structured contradiction candidates, reviewer confirmation
- Evaluation dataset built with expert reviewers
- RAG with approved, licensed sources, prompt injection protections
- Flutter Android/iOS clients, then discretionary multimedia
