from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pathlib import Path
from pydantic import BaseModel, Field

from .storage import connect, init_db


def now():
    return datetime.now(timezone.utc).isoformat()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Truth Intelligence AI - Phase 1 Prototype", version="0.1.0", lifespan=lifespan)


class CaseIn(BaseModel):
    title: str = Field(min_length=1, max_length=150)


class ClaimIn(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    source: str = Field(min_length=1, max_length=300)


class ReviewIn(BaseModel):
    status: Literal["supported", "contradicted", "unverified"]
    reason: str = Field(min_length=5, max_length=2000)


def require_case(conn, case_id):
    row = conn.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Case not found")
    return dict(row)


@app.get("/health")
def health():
    return {"status": "ok", "stage": "prototype"}


@app.post("/cases", status_code=201)
def create_case(body: CaseIn):
    case = {"id": str(uuid4()), "title": body.title.strip(), "created_at": now()}
    with connect() as conn:
        conn.execute("INSERT INTO cases (id,title,created_at) VALUES (:id,:title,:created_at)", case)
    return case


@app.get("/cases/{case_id}")
def get_case(case_id: str):
    with connect() as conn:
        return require_case(conn, case_id)


@app.post("/cases/{case_id}/claims", status_code=201)
def create_claim(case_id: str, body: ClaimIn):
    with connect() as conn:
        require_case(conn, case_id)
        claim = {"id": str(uuid4()), "case_id": case_id, "text": body.text.strip(),
                 "source": body.source.strip(), "review_status": "unverified", "reviewed_reason": None,
                 "created_at": now()}
        conn.execute("""INSERT INTO claims
            (id,case_id,text,source,review_status,reviewed_reason,created_at)
            VALUES (:id,:case_id,:text,:source,:review_status,:reviewed_reason,:created_at)""", claim)
    return claim


@app.post("/cases/{case_id}/claims/{claim_id}/review")
def review_claim(case_id: str, claim_id: str, body: ReviewIn):
    with connect() as conn:
        require_case(conn, case_id)
        claim = conn.execute("SELECT * FROM claims WHERE case_id=? AND id=?", (case_id,claim_id)).fetchone()
        if not claim:
            raise HTTPException(404, "Claim not found")
        conn.execute("UPDATE claims SET review_status=?, reviewed_reason=? WHERE id=?",
                     (body.status, body.reason.strip(), claim_id))
        return dict(conn.execute("SELECT * FROM claims WHERE id=?", (claim_id,)).fetchone())


@app.get("/cases/{case_id}/report")
def report(case_id: str):
    with connect() as conn:
        case = require_case(conn, case_id)
        claims = [dict(row) for row in conn.execute(
            "SELECT * FROM claims WHERE case_id=? ORDER BY created_at,id", (case_id,))]
    seen = {}
    repeats = []
    for claim in claims:
        key = " ".join(claim["text"].casefold().split())
        if key in seen:
            repeats.append({"claim_ids": [seen[key], claim["id"]], "note": "Same wording repeated; not a contradiction."})
        else:
            seen[key] = claim["id"]
    return {"case": case, "claims": claims, "same_wording_pairs": repeats,
            "summary": {"claim_count": len(claims),
                        "reviewed": sum(c["review_status"] != "unverified" for c in claims),
                        "unverified": sum(c["review_status"] == "unverified" for c in claims)},
            "assessment": "No automatic truth or lie determination is made.",
            "follow_up": "Review source evidence and ask neutral clarification questions."}


@app.get("/", include_in_schema=False)
def homepage():
    return FileResponse(Path(__file__).resolve().parent / "static" / "index.html")


@app.get("/cases")
def list_cases():
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM cases ORDER BY created_at DESC, id DESC LIMIT 100")]
