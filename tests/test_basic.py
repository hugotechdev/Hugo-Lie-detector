import os
import tempfile
import unittest

from fastapi.testclient import TestClient

_temp = tempfile.TemporaryDirectory()
os.environ["TIA_DB_PATH"] = os.path.join(_temp.name, "test.sqlite3")
from app.main import app


class APIFlowTest(unittest.TestCase):
    def test_case_claim_report(self):
        with TestClient(app) as client:
            self.assertEqual(client.get("/").status_code, 200)
            case = client.post("/cases", json={"title": "Demo"})
            self.assertEqual(case.status_code, 201)
            cid = case.json()["id"]
            self.assertTrue(any(c["id"] == cid for c in client.get("/cases").json()))
            claim = client.post(f"/cases/{cid}/claims", json={"text": "A", "source": "note"})
            self.assertEqual(claim.status_code, 201)
            result = client.get(f"/cases/{cid}/report")
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json()["summary"]["unverified"], 1)
            review = client.post(f"/cases/{cid}/claims/{claim.json()['id']}/review",
                                 json={"status": "supported", "reason": "Document reviewed"})
            self.assertEqual(review.status_code, 200)
            self.assertEqual(client.get(f"/cases/{cid}/report").json()["summary"]["reviewed"], 1)
            self.assertEqual(client.get("/cases/unknown/report").status_code, 404)


if __name__ == "__main__":
    unittest.main()
