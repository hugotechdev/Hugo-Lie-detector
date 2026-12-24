# HUGO Interview Intelligence 5.4.0

**Developer: Hugo Tech · Evidence-first intelligence workbench · Kiswahili / English**

An integrated web/API application, a mobile-installable PWA, and Flutter Android/iOS shell source with build workflows. It is not a validated lie detector, clinical psychology product, certified forensic system or public production-ready release.

## Railway / GitHub deployment (preserve your existing project)

1. Back up your existing database and repository. Use a staging branch/service first. The additive migration preserves the previous cases, claims, evidence, analysis and audit tables. Old cases with no owner are assigned to the first bootstrap admin. Migration was tested on SQLite only; test PostgreSQL backup/restore before using actual data.
2. Extract this ZIP. Copy all contents into your GitHub repository root, including hidden files, .github/workflows, Dockerfile, app, mobile and requirements. Do not commit secrets, databases or real test data.
3. Set private Railway Variables in your **application** service:
   - DATABASE_URL: reference your PostgreSQL service, e.g. ${{Postgres.DATABASE_URL}} if named Postgres.
   - ADMIN_USERNAME: choose your initial owner account (case-insensitive).
   - ADMIN_PASSWORD: private password, at least 12 characters.
   - SESSION_SECRET: random private secret of at least 32 characters.
   - DATA_ENCRYPTION_KEY: independent random private secret of at least 32 characters. **Keep stable and backed up securely**. If omitted, SESSION_SECRET is the encryption secret. Changing the effective key makes encrypted records unreadable.
   - Optional OPENAI_API_KEY: external model/transcription only, with appropriate informed consent.
   - Optional OPENAI_MODEL (default gpt-6-luna) and OPENAI_TRANSCRIPTION_MODEL (default gpt-transcribe). Values naming models that OpenAI is retiring are replaced by these defaults. No live call was made in this local validation.
4. Railway uses the Dockerfile, which installs FFmpeg, FFprobe and Tesseract English OCR, and downloads the speaker models and the face tracker with checksum verification. Allow about 1 GB of memory. Confirm start command: uvicorn app.main:app --host 0.0.0.0 --port $PORT. Health path: /health. Keep a single instance/worker for staging because rate limiting is in-process. PostgreSQL is recommended; SQLite is not durable on an ephemeral Railway filesystem.
5. Open the HTTPS Railway domain, log in using bootstrap credentials. After initial bootstrap the password is persisted as a salted scrypt hash; changing the Railway password variable alone will not reset an existing user. Change your password in Account. Administrators can reset other accounts and their MFA.
6. Test with fictional cases only until security, privacy and expert review is complete. Run Administration → Regression evaluation and confirm the GitHub tests pass.

## Local installation

Python 3.10+ and preferably FFmpeg/Tesseract. Example:

    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    export ADMIN_USERNAME=hugotech
    export ADMIN_PASSWORD='choose-your-own-private-password'
    export SESSION_SECRET='replace-with-your-own-32-character-minimum-secret'
    uvicorn app.main:app --host 127.0.0.1 --port 8000

Open http://127.0.0.1:8000. Use randomly generated secrets; keep the effective encryption key stable. On Windows set variables via PowerShell ($env:NAME="value"). The application does not automatically load .env.

## Features
- Responsive dashboard, dark/light themes, bilingual navigation and key workflow labels.
- Login/logout, CSRF, basic throttling, password changes, authenticator TOTP MFA, analyst/viewer/admin roles, private case ownership, explicit read-only case sharing with viewers. Administrators do not automatically see other case contents.
- Case CRUD, statement source/speaker/date, human review, narrow explicit time/negation conflict candidates and repeated wording.
- Evidence registry: TXT/MD/CSV/JSON/PDF/DOCX extraction, PNG/JPG OCR when available, audio/video metadata, observable RMS and low-amplitude windows, sampled video frames, original download and SHA-256 verification, review status/reason, draft statement extraction for human review.
- Consent records for media and external AI, withdrawal, browser recording only by user action, optional consented transcription. Consent records are attestations, not independent proof of legal consent.
- Interview recordings stay on the recording device. The server receives the sound in pieces, prepares the text and drops it; it keeps a SHA-256 fingerprint of each recording.
- Interview sessions, question/answer history, creation of unverified answer records.
- Central orchestration across ten specialist modules; local findings, alternative prompts, cited reference registry, optional LLM structured suggestions with exact-ID schema/pattern checks. No lie, guilt, diagnosis or mental-state scoring.
- Knowledge registry, original bilingual starter notes, pending/approved/retired sources, lexical retrieval, Swahili query expansion, chunking, revisions and restore to pending. Starter notes have not received independent expert review.
- AI chat and case-aware memory; encrypted message history, local knowledge retrieval fallback, optional external LLM (case consent required). Browser-supported dictation of one's own non-sensitive question after explicit confirmation; local TTS voices when available.
- Case reports, analysis history, stale-snapshot indication, TXT export and print/save PDF; audit and engineering regression dashboard.
- PWA: use browser Install/Add to Home Screen. Server connection is required; private data is not cached for offline access.
- GitHub workflows: backend tests, PostgreSQL smoke, browser checks, Android/iOS staging builds.

## Mobile release and updates
See MOBILE-RELEASE.md for recording-first UI, GitHub Actions Android signed and iOS signed builds, release-based update notices, Apple distribution, Railway variables and verification gates. The web application uses the existing responsive UI in a restricted-origin Flutter WebView. Browser fallback remains available for hardware or files unsupported by device WebViews. No compiled APK or IPA is included.

## Test

    python -m unittest discover -s tests -v
    node --check app/static/app.js

Tests use temporary databases and fictional media. See CLEAN-SOURCE.md for what was verified and what must still be tested. CI includes optional graphical browser and PostgreSQL smoke tests.

## Data and security boundaries

New original evidence files, extracted evidence text, conversations and saved analysis snapshots are encrypted at application level. Existing legacy plaintext evidence is readable but not automatically re-encrypted. Statements, interview questions and answers, and review reasons are encrypted from 5.2.0. Case titles, knowledge and audit metadata require database/cloud encryption, backups and retention controls. Extraction from uploaded files is bounded but parsers still need isolated hardened workers before public usage. Conversation processing uses one in-process background queue; there is no distributed queue or distributed rate limiting yet.

The optional external provider receives selected case excerpts and context. Consent withdrawal stops new requests but cannot reverse previously transmitted information. Verify provider retention, privacy and contractual settings before use. Exact-ID and shape validation is not semantic verification of a model answer. Human review is required.

Do not use this product for employment screening, criminal accusations, punishment, coercive interviewing, clinical diagnosis or spiritual accusations. Voice, face, pauses, anxiety and posture do not establish lying. This product organizes evidence and identifies questions rather than deciding truthfulness. Independent scientific validation, penetration tests, expert review and applicable privacy assessment are required before public deployment.

No real passwords, API keys, production database, APK or IPA are included.

Outside Railway, set HLD_TRUST_PROXY=1 only when your proxy overwrites X-Real-IP.

## Third-party components downloaded at build time
- pyannote segmentation 3.0, MIT, (c) CNRS. Finds where each person speaks.
- WeSpeaker ResNet34-LM trained on VoxCeleb, CC BY 4.0. Compares voices with the spoken introductions.
- sherpa-onnx, Apache-2.0. Runs both models on the server.
- Google MediaPipe Face Mesh 0.4.1633559619, Apache-2.0. Runs in the user's browser. scripts/setup_face.py replaces three helpers that build code from text with ordinary functions.
