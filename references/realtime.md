# Real-time Reference — WebSockets, SSE, Long Polling

## Decision Tree
```
Chat / bidirectional, persistent connection → WebSocket
Server → client push, no client messages     → SSE (Server-Sent Events) [simpler]
Legacy browsers / firewalls blocking WS      → Long Polling
Low-latency gaming / video                   → WebRTC (rare for backends)
```

## WebSocket — FastAPI
```python
# src/api/ws/chat.py
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from typing import DefaultDict
from collections import defaultdict
import json

router = APIRouter()

class ConnectionManager:
    def __init__(self):
        self.rooms: DefaultDict[str, set[WebSocket]] = defaultdict(set)

    async def connect(self, ws: WebSocket, room_id: str):
        await ws.accept()
        self.rooms[room_id].add(ws)

    def disconnect(self, ws: WebSocket, room_id: str):
        self.rooms[room_id].discard(ws)

    async def broadcast(self, room_id: str, message: dict, exclude: WebSocket | None = None):
        dead = set()
        for connection in self.rooms[room_id]:
            if connection is exclude:
                continue
            try:
                await connection.send_json(message)
            except Exception:
                dead.add(connection)
        self.rooms[room_id] -= dead

manager = ConnectionManager()

@router.websocket("/ws/{room_id}")
async def websocket_endpoint(ws: WebSocket, room_id: str, token: str):
    # Validate token before accepting
    try:
        user = verify_token(token)
    except ValueError:
        await ws.close(code=4001)
        return
    
    await manager.connect(ws, room_id)
    await manager.broadcast(room_id, {"type": "user_joined", "user": user.name}, exclude=ws)
    
    try:
        while True:
            data = await ws.receive_json()
            message = {
                "type": "message",
                "user": user.name,
                "content": data.get("content", ""),
                "timestamp": datetime.utcnow().isoformat(),
            }
            await manager.broadcast(room_id, message)
    except WebSocketDisconnect:
        manager.disconnect(ws, room_id)
        await manager.broadcast(room_id, {"type": "user_left", "user": user.name})
```

## SSE — FastAPI (for agent streaming)
```python
# src/api/events.py
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
import asyncio, json

router = APIRouter()

async def event_stream(job_id: str):
    """Stream job progress as SSE events."""
    while True:
        status = await job_service.get_status(job_id)
        
        event = {"type": "status", "data": status.model_dump()}
        yield f"id: {status.event_id}\ndata: {json.dumps(event)}\n\n"
        
        if status.is_terminal:  # completed / failed
            yield f"event: done\ndata: {{}}\n\n"
            break
        
        await asyncio.sleep(0.5)

@router.get("/jobs/{job_id}/stream")
async def stream_job(job_id: str):
    return StreamingResponse(
        event_stream(job_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
        },
    )
```

## WebSocket — Node.js (ws library)
```typescript
// src/websocket/server.ts
import WebSocket, { WebSocketServer } from 'ws';
import { IncomingMessage } from 'http';
import { verifyToken } from '../auth/jwt';

export function setupWebSocket(server: any) {
  const wss = new WebSocketServer({ server, path: '/ws' });
  const rooms = new Map<string, Set<WebSocket>>();

  wss.on('connection', async (ws: WebSocket, req: IncomingMessage) => {
    const url = new URL(req.url!, `http://${req.headers.host}`);
    const token = url.searchParams.get('token');
    const roomId = url.searchParams.get('room');

    if (!token || !roomId) { ws.close(4001, 'Missing token or room'); return; }

    let user;
    try { user = verifyToken(token); }
    catch { ws.close(4001, 'Invalid token'); return; }

    if (!rooms.has(roomId)) rooms.set(roomId, new Set());
    rooms.get(roomId)!.add(ws);

    ws.on('message', (raw) => {
      const msg = JSON.parse(raw.toString());
      broadcast(rooms.get(roomId)!, { user: user.name, ...msg }, ws);
    });

    ws.on('close', () => { rooms.get(roomId)?.delete(ws); });
  });
}

function broadcast(room: Set<WebSocket>, data: object, exclude?: WebSocket) {
  const payload = JSON.stringify(data);
  room.forEach(client => {
    if (client !== exclude && client.readyState === WebSocket.OPEN) {
      client.send(payload);
    }
  });
}
```

## WebSocket Message Protocol
```typescript
// Always use typed messages with discriminated unions
type WSMessage =
  | { type: "ping" }
  | { type: "pong" }
  | { type: "message"; content: string; room_id: string }
  | { type: "typing"; user_id: string; is_typing: boolean }
  | { type: "error"; code: string; message: string }
  | { type: "agent_event"; agent: string; event: AgentEvent };
```

## Heartbeat / Keepalive
```python
# Send ping every 30s to detect dead connections
@router.websocket("/ws/{room_id}")
async def ws_with_heartbeat(ws: WebSocket, room_id: str):
    await ws.accept()
    
    async def heartbeat():
        while True:
            await asyncio.sleep(30)
            try:
                await ws.send_json({"type": "ping"})
            except Exception:
                break
    
    heartbeat_task = asyncio.create_task(heartbeat())
    try:
        while True:
            data = await ws.receive_json()
            if data.get("type") == "pong":
                continue
            # Handle other messages
    except WebSocketDisconnect:
        pass
    finally:
        heartbeat_task.cancel()
```
