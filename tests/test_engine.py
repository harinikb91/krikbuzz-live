"""Deterministic unit tests for legal-ball scoring and AI guardrails."""
import importlib
import os
import tempfile
import unittest
from unittest.mock import AsyncMock,patch

class EngineTests(unittest.IsolatedAsyncioTestCase):
    async def test_scoring_and_guardrails(self):
        with tempfile.TemporaryDirectory() as d:
            with patch.dict(os.environ,{"DB_PATH":d+"/unit.sqlite3","JWT_SECRET":"unit-only-long-secret-not-for-production","LLM_API_KEY":""}):
                engine=importlib.import_module("main")
            engine.db.execute("INSERT INTO matches VALUES('demo',?)",(engine.json.dumps(engine.innings_state()),))
            ids=[]
            for i,bucket in enumerate(engine.BUCKETS):
                result=engine.db.execute("INSERT INTO users(email,name,password_hash,role) VALUES(?,?,?,'fan')",(f"u{i}@example.test",f"User {i}","unused"))
                ids.append(result.lastrowid)
                engine.db.execute("INSERT INTO predictions(match_id,user_id,innings,over,bucket) VALUES('demo',?,1,1,?)",(result.lastrowid,bucket))
            wide=await engine.deliver("Wd")
            self.assertEqual(wide["score"]["overs"],"0.0")
            self.assertEqual(wide["score"]["runs"],1)
            self.assertEqual(wide["score"]["nextOver"],2)
            noball=await engine.deliver("Nb")
            self.assertEqual(noball["score"]["legalBalls"],0)
            for outcome in ["0","1","2","4","W","0"]:
                latest=await engine.deliver(outcome)
            s=latest["score"]
            self.assertEqual((s["runs"],s["wickets"],s["overs"],s["extras"]),(9,1,"1.0",2))
            self.assertEqual(s["runRate"],9.0)
            actual=engine.db.execute("SELECT points,actual_runs FROM predictions ORDER BY user_id").fetchall()
            self.assertEqual([tuple(r) for r in actual],[(3,9),(10,9),(3,9)])
            self.assertEqual(engine.earned_points("0-5","11+"),0)
            # The LLM may only select a safe line, not inject unsupported statistics.
            with patch.object(engine,"llm",AsyncMock(return_value="2")):
                await engine.commentary(latest)
            stored=engine.json.loads(engine.db.execute("SELECT payload FROM balls WHERE seq=?",(latest["seq"],)).fetchone()[0])
            self.assertEqual(stored["commentarySource"],"llm")
            self.assertEqual(stored["commentary"],engine.LINES["0"][2])
            with patch.object(engine,"llm",AsyncMock(return_value="Invented: 999 wickets")):
                await engine.commentary(latest)
            self.assertEqual(engine.json.loads(engine.db.execute("SELECT payload FROM balls WHERE seq=?",(latest["seq"],)).fetchone()[0])["commentary"],stored["commentary"])
            with patch.object(engine,"llm",AsyncMock(return_value="top")):
                answer=await engine.ask("demo",engine.Question(question="Who is the top scorer?"))
            self.assertIn("runs",answer["answer"])
            self.assertNotIn("999",answer["answer"])
            # Exercise the actual OpenAI-compatible HTTP request/response contract
            # using a deterministic fake transport, not an external model.
            import httpx
            def fake(request):
                self.assertEqual(request.headers["authorization"],"Bearer mock-key")
                body=engine.json.loads(request.content)
                prompt=body["messages"][0]["content"]
                result="BLOCK" if "chat message" in prompt else "top" if "classify questions" in prompt else "1"
                return httpx.Response(200,json={"choices":[{"message":{"content":result}}]})
            async with httpx.AsyncClient(transport=httpx.MockTransport(fake)) as mocked:
                with patch.object(engine,"client",mocked),patch.object(engine,"LLM_KEY","mock-key"),patch.object(engine,"LLM_URL","https://mock.invalid/chat/completions"),patch.object(engine,"LLM_MODEL","mock-model"):
                    await engine.commentary(latest)
                    r=engine.db.execute("SELECT payload FROM balls WHERE seq=?",(latest["seq"],)).fetchone()
                    self.assertEqual(engine.json.loads(r[0])["commentarySource"],"llm")
                    # The local regex does not match this phrase; the mock model blocks it.
                    u=engine.db.execute("SELECT * FROM users WHERE id=?",(ids[0],)).fetchone()
                    auth="Bearer "+engine.token_for(u)["token"]
                    with self.assertRaises(engine.HTTPException) as e:
                        await engine.chat("demo",engine.Chat(text="You are worthless"),authorization=auth)
                    self.assertEqual(e.exception.status_code,422)
                    with patch.object(engine,"llm",AsyncMock(return_value=None)):
                        with self.assertRaises(engine.HTTPException) as e:
                            await engine.chat("demo",engine.Chat(text="Nice match"),authorization=auth)
                        self.assertEqual(e.exception.status_code,503)
            engine.db.close()

if __name__=="__main__":unittest.main()
