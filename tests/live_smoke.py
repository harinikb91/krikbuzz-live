"""Run only against a live service that you own/are authorized to load test."""
import asyncio,json,sys,time
from urllib.parse import urlsplit
import httpx,websockets

async def main(base):
    base=base.rstrip("/")
    parsed=urlsplit(base)
    if parsed.scheme not in ("http","https") or not parsed.netloc:
        raise ValueError("Pass an actual HTTP(S) base URL.")
    wsbase=("wss" if parsed.scheme=="https" else "ws")+"://"+parsed.netloc+"/ws?matchId=demo&since="
    async with httpx.AsyncClient(base_url=base,timeout=20) as http:
        assert (await http.get("/api/health")).json()=={"status":"ok"}
        state=(await http.get("/api/matches")).json()["matches"][0]
        start=state["seq"]; began=time.time()
        async def connect():
            return await websockets.connect(wsbase+str(start),open_timeout=20)
        sockets=await asyncio.gather(*[connect() for _ in range(50)])
        async def sample(ws):
            out={}
            while len(out)<4:
                b=json.loads(await asyncio.wait_for(ws.recv(),15))
                if b["type"]=="ball" and b["timestamp"]>=began:
                    out[b["seq"]]=time.time()-b["timestamp"]
            return out
        try:
            results=await asyncio.gather(*[sample(ws) for ws in sockets])
            common=set.intersection(*(set(x) for x in results))
            if len(common)<2: raise AssertionError("Insufficient common live balls")
            # Compare the two common most-recent deliveries (cross-machine clocks require synchronization).
            worst=max(x[i] for x in results for i in sorted(common)[-2:])
            print(f"50 clients, {len(common)} common balls; worst observed {worst*1000:.1f} ms")
            assert 0<=worst<1,"Latency exceeded 1s or clocks are not synchronized"
        finally:
            await asyncio.gather(*[ws.close() for ws in sockets])
        last=max(common)
        await asyncio.sleep(7)
        expected=(await http.get(f"/api/matches/demo/balls?since={last}")).json()["balls"]
        assert len(expected)>=2
        async with websockets.connect(wsbase+str(last)) as ws:
            got=[]
            while len(got)<len(expected):
                b=json.loads(await asyncio.wait_for(ws.recv(),15))
                if b["type"]=="ball":got.append(b["seq"])
        assert got==[b["seq"] for b in expected]
        print(f"Replay PASS: {len(got)} ordered deliveries; health PASS.")
        print("AI configuration:",(await http.get("/api/config")).json())

if __name__=="__main__":
    if len(sys.argv)!=2:raise SystemExit("Usage: python tests/live_smoke.py https://your-host")
    asyncio.run(main(sys.argv[1]))
