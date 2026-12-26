"""Real server tests, including 50 independent WebSocket clients."""
import asyncio
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import httpx
import websockets

ROOT=Path(__file__).resolve().parents[1]
PORT=18765
BASE=f"http://127.0.0.1:{PORT}"
WS=f"ws://127.0.0.1:{PORT}/ws?matchId=demo&since="
ADMIN_PASSWORD="TestAdmin!1234"

class ContractTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        env=dict(os.environ,DB_PATH=cls.temp.name+"/test.sqlite3",JWT_SECRET="test-only-secret-not-for-production-123456789",
                 ADMIN_EMAIL="admin@example.test",ADMIN_PASSWORD=ADMIN_PASSWORD,DEMO_FAN_PASSWORD="DemoFan123!",LLM_API_KEY="",BALL_INTERVAL="2.5")
        cls.server=subprocess.Popen([sys.executable,"-m","uvicorn","main:app","--host","127.0.0.1","--port",str(PORT)],
                cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                if httpx.get(BASE+"/api/health",timeout=.5,trust_env=False).status_code==200:return
            except httpx.HTTPError:pass
            time.sleep(.1)
        cls.tearDownClass()
        raise RuntimeError("Server unavailable")

    @classmethod
    def tearDownClass(cls):
        cls.server.terminate()
        cls.server.wait(timeout=10)
        cls.temp.cleanup()

    async def asyncSetUp(self):
        self.http=httpx.AsyncClient(base_url=BASE,trust_env=False)
    async def asyncTearDown(self):
        await self.http.aclose()

    async def fan(self):
        r=await self.http.post("/api/auth/signup",json={"email":f"{time.time_ns()}@example.test","name":"Tester","password":"TestFan123!","role":"admin"})
        self.assertEqual(r.status_code,201)
        self.assertEqual(r.json()["user"]["role"],"fan")
        return {"Authorization":"Bearer "+r.json()["token"]}

    async def test_auth_contract(self):
        self.assertEqual((await self.http.get("/api/health")).json(),{"status":"ok"})
        auth=await self.fan()
        self.assertEqual((await self.http.post("/api/matches/demo/simulate",headers=auth)).status_code,403)
        self.assertEqual((await self.http.post("/api/matches/demo/simulate")).status_code,401)
        login=await self.http.post("/api/auth/login",json={"email":"admin@example.test","password":ADMIN_PASSWORD})
        self.assertEqual(login.json()["user"]["role"],"admin")
        result=await self.http.post("/api/matches/demo/simulate",headers={"Authorization":"Bearer "+login.json()["token"]})
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.json()["type"],"ball")
        self.assertEqual((await self.http.post("/api/auth/login",json={"email":"admin@example.test","password":"bad"})).status_code,401)

    async def test_chat_moderation_rate_and_grounding(self):
        auth=await self.fan()
        url="/api/matches/demo/chat"
        r=await self.http.post(url,headers=auth,json={"text":"you idiot"})
        self.assertEqual(r.status_code,422)
        for i in range(4):
            self.assertEqual((await self.http.post(url,headers=auth,json={"text":f"Great match {i}"})).status_code,201)
        self.assertEqual((await self.http.post(url,headers=auth,json={"text":"Another!"})).status_code,429)
        self.assertTrue(any(x["text"]=="Great match 3" for x in (await self.http.get(url)).json()["messages"]))
        r=await self.http.post("/api/matches/demo/ask",json={"question":"Who won the World Cup in 1999?"})
        self.assertIn("cannot answer",r.json()["answer"])
        self.assertIn("Chennai", (await self.http.post("/api/matches/demo/ask",json={"question":"What is the current score?"})).json()["answer"])

    async def test_chat_realtime(self):
        auth=await self.fan()
        seq=(await self.http.get("/api/matches")).json()["matches"][0]["seq"]
        async with websockets.connect(WS+str(seq),proxy=None) as socket:
            while json.loads(await asyncio.wait_for(socket.recv(),timeout=5))["type"]!="replay_complete":
                pass
            result=await self.http.post("/api/matches/demo/chat",headers=auth,json={"text":"Live delivery is exciting!"})
            self.assertEqual(result.status_code,201)
            while True:
                packet=json.loads(await asyncio.wait_for(socket.recv(),timeout=5))
                if packet["type"]=="chat":
                    self.assertEqual(packet["message"]["id"],result.json()["id"])
                    break

    async def test_prediction_duplicate_and_lock(self):
        auth=await self.fan()
        for _ in range(6):
            s=(await self.http.get("/api/matches")).json()["matches"][0]
            payload={"innings":s["predictionInnings"],"over":s["nextOver"],"bucket":"6-10"}
            results=await asyncio.gather(*[self.http.post("/api/matches/demo/predictions",headers=auth,json=payload) for i in range(2)])
            codes=sorted(r.status_code for r in results)
            if codes==[201,409]:break
        self.assertEqual(codes,[201,409])
        self.assertEqual((await self.http.post("/api/matches/demo/predictions",headers=auth,json={**payload,"bucket":"invalid"})).status_code,422)
        self.assertEqual((await self.http.post("/api/matches/demo/predictions",headers=auth,json={**payload,"innings":999999})).status_code,409)

    async def test_replay_and_live_50_clients(self):
        s=(await self.http.get("/api/matches")).json()["matches"][0]
        start=s["seq"]
        sockets=await asyncio.gather(*[websockets.connect(WS+str(start),proxy=None) for _ in range(50)])
        async def collect(ws):
            out={}
            while len(out)<3:
                packet=json.loads(await asyncio.wait_for(ws.recv(),timeout=8))
                if packet["type"]=="ball":out[packet["seq"]]=time.time()-packet["timestamp"]
            return out
        try:
            samples=await asyncio.gather(*[collect(w) for w in sockets])
            common=set.intersection(*(set(r) for r in samples))
            self.assertEqual(len(common),3, f"Common sequences: {common}")
            worst=max(v for sample in samples for v in sample.values())
            print(f"50 clients x 3 deliveries, max latency {worst*1000:.1f} ms")
            self.assertLess(worst,1.0)
            last=max(common)
        finally:
            await asyncio.gather(*[w.close() for w in sockets])
        await asyncio.sleep(5.2)
        history=(await self.http.get(f"/api/matches/demo/balls?since={last}")).json()["balls"]
        self.assertGreaterEqual(len(history),2)
        expected=[x["seq"] for x in history]
        async with websockets.connect(WS+str(last),proxy=None) as ws:
            got=[]
            while len(got)<len(expected):
                event=json.loads(await asyncio.wait_for(ws.recv(),timeout=8))
                if event["type"]=="ball":got.append(event["seq"])
            self.assertEqual(got,expected)

    async def test_score_consistency(self):
        history=(await self.http.get("/api/matches/demo/balls?since=0")).json()["balls"]
        self.assertEqual([x["seq"] for x in history],list(range(1,len(history)+1)))
        totals={}
        for b in history:
            score=totals.setdefault(b["innings"],[0,0,0,0])
            score[0]+=b["runs"];score[1]+=int(b["wicket"]);score[2]+=int(b["legal"]);score[3]+=0 if b["legal"] else b["runs"]
            s=b["score"]
            self.assertEqual(score,[s["runs"],s["wickets"],s["legalBalls"],s["extras"]])
            self.assertEqual(s["overs"],f"{score[2]//6}.{score[2]%6}")
            self.assertEqual(s["runRate"],round(score[0]*6/score[2],2) if score[2] else 0)
            self.assertEqual(sum(p["runs"] for p in s["batters"])+s["extras"],s["runs"])

if __name__=="__main__":unittest.main()
