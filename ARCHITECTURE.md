# Implemented architecture (5.4) — Hugo Tech

    Responsive Web / PWA + Flutter HTTPS shell
                     |
              FastAPI API
       sessions / CSRF / case ownership
                     |
       Central Intelligence Orchestrator
        /           |              \
    local rules   knowledge      optional LLM
       modules    retrieval      structured suggestions
        \           |              /
             evidence-linked result
                     |
           human review / report / memory

## Specialist modules

The mode router selects relevant modules. Each module implements deterministic findings or context-specific questions; the optional provider is separately identified. These are not ten independently trained neural networks.

| Module | Implementation | Limits |
|---|---|---|
| Investigation | Statement sources, date, narrow timeline conflicts | Not exhaustive semantic verification |
| Psychology | Explicit self-reported feeling wording, neutral questions | No diagnosis or hidden mental-state inference |
| Spiritual | Explicit values and voluntary reflection | No supernatural certainty or inferred intention |
| Cognitive | Broad wording markers, alternative prompts | Not a certified bias detector |
| Behavioural | Media metadata and machine transcript context | No emotion/deception/posture classification |
| Forensic | Registry, hash, reviewer statuses, evidence refs | Not authenticity certification |
| Reasoning | Alternative explanations, uncertainties, conflicting claims | Requires human validation |
| Linguistic | Relative dates, ambiguous time and language | No full semantic parser |
| Memory | Case-specific records and encrypted user conversation history | Bounded context |
| Ethics | Consent, roles, structured output and pattern gating | Not a semantic safety guarantee |

## Knowledge
Original bilingual starter notes marked starter (not authoritative literature), admin ingestion of licensed text, approval/retirement, lexical term-frequency ranking with Swahili term expansion, source IDs, chunking and revision restore. This provides RAG when external model enabled; the current retrieval is **not** embedding/pgvector. Expert-reviewed, rights-cleared literature must be ingested before making claims of domain expertise.

## Storage
SQLite local; PostgreSQL adapter via psycopg. Additive schema migration creates new tables and adds legacy columns. Existing legacy cases are assigned to the first configured admin. Local SQLite migration was tested on the original schema. Backup and stage before upgrading. Tables: users, sessions, cases, case_access, claims, tia_evidence, tia_analyses, tia_audit, consents, interviews, turns, chats, messages, knowledge_sources, knowledge_chunks, knowledge_versions, evaluation_runs, app_settings.

Scrypt passwords; hashed session tokens; per-request ownership; CSRF; explicit viewer sharing; TOTP. Stable-secret encryption of new evidence bytes/extracted text, chat contents and saved analysis. Other DB contents require infrastructure encryption. Audit is activity metadata, not a tamper-proof ledger.

## Media
Text, PDF/DOCX, image OCR (English engine), FFprobe metadata, first 120 seconds of audio RMS/quiet windows, video frame sampling at 10%, 50%, 90% for human inspection, optional external audio transcription after consent. No covert recording, deception scores or mental-state inference.

Conversation (app/transcripts.py): speech is found and matched to the spoken introductions on our server (app/speakers.py), each turn is transcribed by the provider only with external AI consent (app/speech.py), and a person corrects and confirms it. Only confirmed interviewee turns become statements. app/statements.py compares statements with Swahili and English rules; its findings are prompts for a question.

Recordings (app/static/device.js): the full recording, the sound pieces and the spoken introductions are kept in the browser's IndexedDB. A sound piece waits in the server's memory, is processed in a temporary folder and is then gone (tables clips and spoken hold its state and text). After a restart the server marks unfinished pieces as needed and the device sends them again. The Android app writes the full recording to Downloads through mobile/MainActivity.kt.

Camera traces (app/static/camera.js): face points, blinks and body movement are measured in the browser. No picture is sent for this. Averages are stored every 15 seconds. They are not evidence of truth or lying.

## Deployment
FastAPI and static UI, responsive PWA, Docker/Railway. Flutter shell using trusted HTTPS origin, not an independent Dart-native UI. CI includes PostgreSQL, browser checks and Android/iOS build workflows. No live cloud resources or secrets changed.

## Remaining release gates
- Test real Railway PostgreSQL staging migration and backup/restore.
- Graphical browser and handset layout/media tests; verify native build, signing and installation.
- Test external live model/transcription on consented fictional fixtures. Evaluate source grounding, precision/recall and linguistic quality with independent labeled cases.
- Curate licensed expert-reviewed knowledge; independent scientific/psychology/investigation review.
- Threat modeling, external penetration test, parser sandboxing, distributed rates/queue, account/data retention procedures and applicable privacy assessment.
- No public accuracy claims without independent validation.
