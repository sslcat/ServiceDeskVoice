"""Post-call verification and a local queue. No hosted account needed."""
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
import asyncio
import httpx
from events import Receiver, Rejected, route_input
from queue_store import Queue, Conflict


def application(receiver: Receiver, queue: Queue):
    app=FastAPI(title='Call Review',docs_url=None,redoc_url=None,openapi_url=None)

    @app.post('/hooks/post-call')
    async def ingest(request: Request):
        if request.headers.get('content-type','').split(';')[0] != 'application/json':
            raise HTTPException(415,'Expected JSON')
        raw = bytearray()
        async for block in request.stream():
            if len(raw)+len(block)>32768:
                raise HTTPException(413,'Message too large')
            raw.extend(block)
        try:
            key,digest,last = receiver.receive(bytes(raw),request.headers)
            created = await asyncio.to_thread(queue.enqueue,key,digest,route_input(last))
        except Rejected as e:
            raise HTTPException(e.status,e.reason) from None
        except Conflict:
            raise HTTPException(409,'Conversation has conflicting content') from None
        return JSONResponse({'id':key,'created':created},status_code=202 if created else 200)

    @app.get('/runs')
    def runs():
        return queue.report()

    @app.get('/')
    def board():
        from fastapi.responses import HTMLResponse
        return HTMLResponse(Path(__file__).with_name('board.html').read_text(encoding='utf-8'),
                            headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

    return app


def dispatch(queue: Queue, desk_client: httpx.Client) -> bool:
    job=queue.claim()
    if not job:
        return False
    try:
        reply=desk_client.post('/api/turns',json={'event':job['id'],'text':job['tokens']})
        reply.raise_for_status()
        response=reply.json()
        if not isinstance(response,dict) or response.get('event')!=job['id'] or response.get('intent') not in ('handoff','hours','clarify'):
            raise ValueError('Mismatched response')
        outcome=response['intent']
    except (httpx.HTTPError, ValueError):
        outcome=None
    return queue.finish(job,outcome)
