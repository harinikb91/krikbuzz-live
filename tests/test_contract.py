"""Real server tests, including 50 independent WebSocket clients."""

import asyncio
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import httpx
import websockets


ROOT = Path(__file__).resolve().parents[1]

PORT = 18765
BASE = f"http://127.0.0.1:{PORT}"
WS = f"ws://127.0.0.1:{PORT}/ws?matchId=demo&since="

ADMIN_PASSWORD = "TestAdmin!1234"


class ContractTests(unittest.IsolatedAsyncioTestCase):

    @classmethod
    def setUpClass(cls):

        # Prevent connecting to an old test server.
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.settimeout(0.5)

            if probe.connect_ex(("127.0.0.1", PORT)) == 0:
                raise RuntimeError(
                    f"Test port {PORT} is already in use. "
                    "Stop the previous test server before continuing."
                )

        cls.temp = tempfile.TemporaryDirectory()

        env = dict(
            os.environ,
            DB_PATH=cls.temp.name + "/test.sqlite3",
            JWT_SECRET="test-only-secret-not-for-production-123456789",
            ADMIN_EMAIL="admin@example.test",
            ADMIN_PASSWORD=ADMIN_PASSWORD,
            DEMO_FAN_PASSWORD="DemoFan123!",
            LLM_API_KEY="",
            BALL_INTERVAL="2.5"
        )

        cls.server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(PORT)
            ],
            cwd=ROOT,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )

        for _ in range(100):

            if cls.server.poll() is not None:
                break

            try:
                response = httpx.get(
                    BASE + "/api/health",
                    timeout=0.5,
                    trust_env=False
                )

                if response.status_code == 200:
                    return

            except httpx.HTTPError:
                pass

            time.sleep(0.1)

        cls.tearDownClass()

        raise RuntimeError("Server unavailable")


    @classmethod
    def tearDownClass(cls):

        # Windows requires stopping the entire test process tree.
        if cls.server.poll() is None:

            if os.name == "nt":

                subprocess.run(
                    [
                        "taskkill",
                        "/PID",
                        str(cls.server.pid),
                        "/T",
                        "/F"
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False
                )

            else:
                cls.server.terminate()

        try:
            cls.server.wait(timeout=10)

        except subprocess.TimeoutExpired:
            cls.server.kill()
            cls.server.wait(timeout=10)

        # Retry cleanup if Windows temporarily locks SQLite files.
        for attempt in range(10):

            try:
                cls.temp.cleanup()
                break

            except PermissionError:

                if attempt == 9:
                    raise

                time.sleep(0.5)


    async def asyncSetUp(self):

        self.http = httpx.AsyncClient(
            base_url=BASE,
            trust_env=False
        )


    async def asyncTearDown(self):

        await self.http.aclose()


    async def fan(self):

        response = await self.http.post(
            "/api/auth/signup",
            json={
                "email": f"{time.time_ns()}@example.test",
                "name": "Tester",
                "password": "TestFan123!",
                "role": "admin"
            }
        )

        self.assertEqual(response.status_code, 201)

        self.assertEqual(
            response.json()["user"]["role"],
            "fan"
        )

        return {
            "Authorization": "Bearer " + response.json()["token"]
        }


    async def test_auth_contract(self):

        response = await self.http.get("/api/health")

        self.assertEqual(
            response.json(),
            {"status": "ok"}
        )

        auth = await self.fan()

        response = await self.http.post(
            "/api/matches/demo/simulate",
            headers=auth
        )

        self.assertEqual(response.status_code, 403)

        response = await self.http.post(
            "/api/matches/demo/simulate"
        )

        self.assertEqual(response.status_code, 401)

        login = await self.http.post(
            "/api/auth/login",
            json={
                "email": "admin@example.test",
                "password": ADMIN_PASSWORD
            }
        )

        self.assertEqual(
            login.json()["user"]["role"],
            "admin"
        )

        result = await self.http.post(
            "/api/matches/demo/simulate",
            headers={
                "Authorization": "Bearer " + login.json()["token"]
            }
        )

        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["type"], "ball")

        response = await self.http.post(
            "/api/auth/login",
            json={
                "email": "admin@example.test",
                "password": "bad"
            }
        )

        self.assertEqual(response.status_code, 401)


    async def test_chat_moderation_rate_and_grounding(self):

        auth = await self.fan()

        url = "/api/matches/demo/chat"

        response = await self.http.post(
            url,
            headers=auth,
            json={"text": "you idiot"}
        )

        self.assertEqual(response.status_code, 422)

        for i in range(4):

            response = await self.http.post(
                url,
                headers=auth,
                json={"text": f"Great match {i}"}
            )

            self.assertEqual(response.status_code, 201)

        response = await self.http.post(
            url,
            headers=auth,
            json={"text": "Another!"}
        )

        self.assertEqual(response.status_code, 429)

        messages = (await self.http.get(url)).json()["messages"]

        self.assertTrue(
            any(
                message["text"] == "Great match 3"
                for message in messages
            )
        )

        response = await self.http.post(
            "/api/matches/demo/ask",
            json={
                "question": "Who won the World Cup in 1999?"
            }
        )

        self.assertIn(
            "cannot answer",
            response.json()["answer"]
        )

        response = await self.http.post(
            "/api/matches/demo/ask",
            json={
                "question": "What is the current score?"
            }
        )

        self.assertIn(
            "Chennai",
            response.json()["answer"]
        )


    async def test_chat_realtime(self):

        auth = await self.fan()

        seq = (
            await self.http.get("/api/matches")
        ).json()["matches"][0]["seq"]

        async with websockets.connect(
            WS + str(seq),
            proxy=None
        ) as socket:

            while True:

                packet = json.loads(
                    await asyncio.wait_for(
                        socket.recv(),
                        timeout=5
                    )
                )

                if packet["type"] == "replay_complete":
                    break

            result = await self.http.post(
                "/api/matches/demo/chat",
                headers=auth,
                json={
                    "text": "Live delivery is exciting!"
                }
            )

            self.assertEqual(result.status_code, 201)

            while True:

                packet = json.loads(
                    await asyncio.wait_for(
                        socket.recv(),
                        timeout=5
                    )
                )

                if packet["type"] == "chat":

                    self.assertEqual(
                        packet["message"]["id"],
                        result.json()["id"]
                    )

                    break


    async def test_prediction_duplicate_and_lock(self):

        auth = await self.fan()

        for _ in range(6):

            state = (
                await self.http.get("/api/matches")
            ).json()["matches"][0]

            payload = {
                "innings": state["predictionInnings"],
                "over": state["nextOver"],
                "bucket": "6-10"
            }

            results = await asyncio.gather(
                *[
                    self.http.post(
                        "/api/matches/demo/predictions",
                        headers=auth,
                        json=payload
                    )
                    for _ in range(2)
                ]
            )

            codes = sorted(
                result.status_code
                for result in results
            )

            if codes == [201, 409]:
                break

        self.assertEqual(codes, [201, 409])

        response = await self.http.post(
            "/api/matches/demo/predictions",
            headers=auth,
            json={
                **payload,
                "bucket": "invalid"
            }
        )

        self.assertEqual(response.status_code, 422)

        response = await self.http.post(
            "/api/matches/demo/predictions",
            headers=auth,
            json={
                **payload,
                "innings": 999999
            }
        )

        self.assertEqual(response.status_code, 409)


    async def test_replay_and_live_50_clients(self):

        state = (
            await self.http.get("/api/matches")
        ).json()["matches"][0]

        start = state["seq"]

        sockets = await asyncio.gather(
            *[
                websockets.connect(
                    WS + str(start),
                    proxy=None
                )
                for _ in range(50)
            ]
        )

        async def collect(ws):

            output = {}

            while len(output) < 3:

                packet = json.loads(
                    await asyncio.wait_for(
                        ws.recv(),
                        timeout=8
                    )
                )

                if packet["type"] == "ball":

                    output[packet["seq"]] = (
                        time.time() - packet["timestamp"]
                    )

            return output

        try:

            samples = await asyncio.gather(
                *[
                    collect(ws)
                    for ws in sockets
                ]
            )

            common = set.intersection(
                *[set(result) for result in samples]
            )

            self.assertEqual(
                len(common),
                3,
                f"Common sequences: {common}"
            )

            worst = max(
                value
                for sample in samples
                for value in sample.values()
            )

            print(
                f"50 clients x 3 deliveries, "
                f"max latency {worst * 1000:.1f} ms"
            )

            self.assertLess(worst, 1.0)

            last = max(common)

        finally:

            await asyncio.gather(
                *[
                    ws.close()
                    for ws in sockets
                ]
            )

        await asyncio.sleep(5.2)

        history = (
            await self.http.get(
                f"/api/matches/demo/balls?since={last}"
            )
        ).json()["balls"]

        self.assertGreaterEqual(len(history), 2)

        expected = [
            ball["seq"]
            for ball in history
        ]

        async with websockets.connect(
            WS + str(last),
            proxy=None
        ) as ws:

            received = []

            while len(received) < len(expected):

                event = json.loads(
                    await asyncio.wait_for(
                        ws.recv(),
                        timeout=8
                    )
                )

                if event["type"] == "ball":
                    received.append(event["seq"])

            self.assertEqual(
                received,
                expected
            )


    async def test_head_and_stale_cursor(self):

        response = await self.http.head("/")

        self.assertEqual(response.status_code, 200)

        response = await self.http.head("/api/health")

        self.assertEqual(response.status_code, 200)

        async with websockets.connect(
            WS + "999999999",
            proxy=None
        ) as ws:

            event = json.loads(
                await asyncio.wait_for(
                    ws.recv(),
                    timeout=5
                )
            )

            self.assertEqual(
                event["type"],
                "history_reset"
            )

            self.assertLess(
                event["seq"],
                999999999
            )


    async def test_score_consistency(self):

        history = (
            await self.http.get(
                "/api/matches/demo/balls?since=0"
            )
        ).json()["balls"]

        self.assertEqual(
            [ball["seq"] for ball in history],
            list(range(1, len(history) + 1))
        )

        totals = {}

        for ball in history:

            score = totals.setdefault(
                ball["innings"],
                [0, 0, 0, 0]
            )

            score[0] += ball["runs"]
            score[1] += int(ball["wicket"])
            score[2] += int(ball["legal"])

            score[3] += (
                0 if ball["legal"]
                else ball["runs"]
            )

            state = ball["score"]

            self.assertEqual(
                score,
                [
                    state["runs"],
                    state["wickets"],
                    state["legalBalls"],
                    state["extras"]
                ]
            )

            self.assertEqual(
                state["overs"],
                f"{score[2] // 6}.{score[2] % 6}"
            )

            expected_run_rate = (
                round(score[0] * 6 / score[2], 2)
                if score[2]
                else 0
            )

            self.assertEqual(
                state["runRate"],
                expected_run_rate
            )

            self.assertEqual(
                sum(
                    player["runs"]
                    for player in state["batters"]
                ) + state["extras"],
                state["runs"]
            )


if __name__ == "__main__":
    unittest.main()