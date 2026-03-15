# Agentic / AI Pipeline Backend Reference

## Architecture Patterns

### 1. Agent Loop (ReAct)
```python
# src/agents/base_agent.py
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any
import logging

@dataclass
class AgentMessage:
    role: str  # "system" | "user" | "assistant" | "tool"
    content: str
    tool_calls: list[dict] | None = None
    tool_call_id: str | None = None

@dataclass
class AgentContext:
    session_id: str
    messages: list[AgentMessage] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)
    max_iterations: int = 10
    iteration: int = 0

class BaseAgent(ABC):
    def __init__(self, name: str, tools: list, llm_client):
        self.name = name
        self.tools = {t.name: t for t in tools}
        self.llm = llm_client
        self.logger = logging.getLogger(f"agent.{name}")

    async def run(self, ctx: AgentContext, user_input: str) -> str:
        ctx.messages.append(AgentMessage(role="user", content=user_input))
        
        while ctx.iteration < ctx.max_iterations:
            ctx.iteration += 1
            response = await self.llm.chat(
                messages=ctx.messages,
                tools=self._get_tool_schemas(),
            )
            
            ctx.messages.append(AgentMessage(
                role="assistant",
                content=response.content or "",
                tool_calls=response.tool_calls,
            ))

            if not response.tool_calls:
                return response.content  # Final answer
            
            # Execute tools
            for tool_call in response.tool_calls:
                result = await self._execute_tool(tool_call, ctx)
                ctx.messages.append(AgentMessage(
                    role="tool",
                    content=str(result),
                    tool_call_id=tool_call.id,
                ))
        
        raise RuntimeError(f"Agent exceeded max iterations ({ctx.max_iterations})")

    async def _execute_tool(self, tool_call, ctx: AgentContext) -> Any:
        tool = self.tools.get(tool_call.function.name)
        if not tool:
            return f"Error: Unknown tool {tool_call.function.name}"
        try:
            import json
            args = json.loads(tool_call.function.arguments)
            return await tool.execute(args, ctx)
        except Exception as e:
            self.logger.error(f"Tool {tool_call.function.name} failed: {e}")
            return f"Tool error: {str(e)}"

    def _get_tool_schemas(self) -> list[dict]:
        return [t.schema() for t in self.tools.values()]

    @abstractmethod
    def get_system_prompt(self) -> str:
        ...
```

### 2. Multi-Agent Orchestration
```python
# src/orchestration/pipeline.py
from dataclasses import dataclass
from enum import Enum
from typing import Callable

class AgentStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"

@dataclass
class PipelineStep:
    name: str
    agent: BaseAgent
    condition: Callable | None = None  # Skip step if condition returns False
    depends_on: list[str] = None       # Step names that must complete first
    timeout: int = 120                 # Seconds
    retry_count: int = 2

class AgentPipeline:
    def __init__(self, steps: list[PipelineStep]):
        self.steps = {s.name: s for s in steps}
        self.results: dict[str, Any] = {}
        self.statuses: dict[str, AgentStatus] = {s.name: AgentStatus.PENDING for s in steps}

    async def run(self, initial_context: dict) -> dict:
        context = dict(initial_context)
        
        for step in self._topological_sort():
            if step.condition and not step.condition(context):
                self.statuses[step.name] = AgentStatus.SKIPPED
                continue
            
            # Check dependencies
            for dep in (step.depends_on or []):
                if self.statuses.get(dep) != AgentStatus.COMPLETED:
                    raise RuntimeError(f"Dependency {dep} not completed")
            
            self.statuses[step.name] = AgentStatus.RUNNING
            agent_ctx = AgentContext(session_id=context["session_id"])
            
            try:
                result = await asyncio.wait_for(
                    step.agent.run(agent_ctx, context.get("input", "")),
                    timeout=step.timeout,
                )
                self.results[step.name] = result
                context[f"{step.name}_result"] = result
                self.statuses[step.name] = AgentStatus.COMPLETED
            except Exception as e:
                self.statuses[step.name] = AgentStatus.FAILED
                raise

        return {"results": self.results, "statuses": self.statuses}
```

### 3. Tool Definition Pattern
```python
# src/agents/tools/base_tool.py
from abc import ABC, abstractmethod
from pydantic import BaseModel

class BaseTool(ABC):
    name: str
    description: str

    @abstractmethod
    def get_input_schema(self) -> type[BaseModel]:
        ...

    @abstractmethod
    async def execute(self, args: dict, ctx: "AgentContext") -> Any:
        ...

    def schema(self) -> dict:
        input_schema = self.get_input_schema()
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": input_schema.model_json_schema(),
            }
        }

# Example tool:
class SIEMQueryTool(BaseTool):
    name = "siem_query"
    description = "Query the SIEM for security events by time range and filters"

    class InputSchema(BaseModel):
        query: str
        start_time: str
        end_time: str
        limit: int = 100

    def get_input_schema(self): return self.InputSchema

    async def execute(self, args: dict, ctx: AgentContext) -> dict:
        validated = self.InputSchema(**args)
        results = await siem_client.search(
            query=validated.query,
            start=validated.start_time,
            end=validated.end_time,
            size=validated.limit,
        )
        return {"events": results, "count": len(results)}
```

### 4. Memory Architecture (Bead Memory pattern)
```python
# src/memory/bead_memory.py
# Multi-tier memory: working → episodic → semantic → long-term
from dataclasses import dataclass, field
from typing import Any
import json

@dataclass
class Bead:
    """Atomic memory unit capturing a single observation or event."""
    bead_id: str
    content: str
    metadata: dict
    embedding: list[float] | None = None
    timestamp: str = ""
    tags: list[str] = field(default_factory=list)
    links: list[str] = field(default_factory=list)  # linked bead_ids (attack chain)

class BeadMemory:
    def __init__(self, vector_store, graph_store, session_id: str):
        self.vector_store = vector_store  # ChromaDB / Qdrant
        self.graph_store = graph_store    # Neo4j
        self.session_id = session_id
        self._working_memory: list[Bead] = []  # In-context, recent

    async def add(self, content: str, metadata: dict, tags: list[str] = None) -> Bead:
        bead = Bead(
            bead_id=str(uuid4()),
            content=content,
            metadata=metadata,
            tags=tags or [],
        )
        # Add to working memory (bounded)
        self._working_memory.append(bead)
        if len(self._working_memory) > 20:
            await self._consolidate()

        # Store in vector DB for semantic search
        await self.vector_store.add(
            ids=[bead.bead_id],
            documents=[content],
            metadatas=[{"session_id": self.session_id, **metadata}],
        )

        # Store in graph for relationship traversal
        await self.graph_store.merge_node("Bead", bead_id=bead.bead_id, **metadata)
        return bead

    async def link(self, bead_id_1: str, bead_id_2: str, relationship: str):
        """Link beads for attack chain correlation."""
        await self.graph_store.merge_edge(
            "Bead", bead_id_1,
            "Bead", bead_id_2,
            relationship,
        )

    async def search(self, query: str, n: int = 5) -> list[Bead]:
        results = await self.vector_store.query(query_texts=[query], n_results=n)
        return [Bead(bead_id=id, content=doc, metadata=meta)
                for id, doc, meta in zip(results["ids"][0], results["documents"][0], results["metadatas"][0])]

    async def get_chain(self, start_bead_id: str, depth: int = 3) -> list[Bead]:
        """Traverse attack chain from a starting event."""
        return await self.graph_store.traverse("Bead", start_bead_id, depth=depth)

    async def _consolidate(self):
        """Move old working memory to episodic (vector store) when buffer full."""
        old = self._working_memory[:-10]
        self._working_memory = self._working_memory[-10:]
        # Could summarize old beads into a single "episode" bead
```

### 5. Streaming Agent Response (SSE)
```python
# src/api/agent_stream.py
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
import json, asyncio

router = APIRouter()

@router.post("/agents/{agent_type}/run/stream")
async def run_agent_stream(agent_type: str, body: AgentRunRequest):
    async def event_generator():
        async for event in agent_service.run_streaming(agent_type, body.input, body.session_id):
            yield f"data: {json.dumps(event)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")

# Agent service streaming
async def run_streaming(agent_type: str, user_input: str, session_id: str):
    agent = agent_factory.get(agent_type)
    ctx = AgentContext(session_id=session_id)
    
    # Yield status events
    yield {"type": "status", "agent": agent_type, "status": "started"}
    
    # Tool use events
    async for tool_event in agent.run_with_events(ctx, user_input):
        yield tool_event  # {"type": "tool_use", "tool": "siem_query", "args": {...}}
    
    yield {"type": "status", "agent": agent_type, "status": "completed"}
```

### 6. HITL (Human-in-the-Loop) Approval
```python
# src/hitl/approval.py
from enum import Enum

class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    TIMED_OUT = "timed_out"

class HITLService:
    def __init__(self, db, notification_service, timeout: int = 300):
        self.db = db
        self.notifier = notification_service
        self.timeout = timeout

    async def request_approval(
        self,
        action_type: str,
        action_payload: dict,
        requested_by: str,
        approver_role: str = "admin",
    ) -> str:
        approval = await self.db.create_approval_request(
            action_type=action_type,
            payload=action_payload,
            requested_by=requested_by,
            required_approver_role=approver_role,
            expires_at=datetime.utcnow() + timedelta(seconds=self.timeout),
        )
        await self.notifier.send_approval_request(approval)
        return approval.id

    async def wait_for_decision(self, approval_id: str) -> ApprovalStatus:
        """Poll for decision with timeout."""
        deadline = asyncio.get_event_loop().time() + self.timeout
        while asyncio.get_event_loop().time() < deadline:
            approval = await self.db.get_approval(approval_id)
            if approval.status != ApprovalStatus.PENDING:
                return approval.status
            await asyncio.sleep(2)
        await self.db.timeout_approval(approval_id)
        return ApprovalStatus.TIMED_OUT
```

### 7. LLM Client Abstraction
```python
# src/llm/client.py — swap providers without changing agent code
from abc import ABC, abstractmethod

class LLMClient(ABC):
    @abstractmethod
    async def chat(self, messages: list[dict], tools: list[dict] | None = None) -> LLMResponse:
        ...

class OpenAIClient(LLMClient):
    def __init__(self, model: str = "gpt-4o", api_key: str = None):
        from openai import AsyncOpenAI
        self.client = AsyncOpenAI(api_key=api_key)
        self.model = model

    async def chat(self, messages, tools=None) -> LLMResponse:
        kwargs = {"model": self.model, "messages": [m.dict() for m in messages]}
        if tools:
            kwargs["tools"] = tools
        response = await self.client.chat.completions.create(**kwargs)
        choice = response.choices[0]
        return LLMResponse(
            content=choice.message.content,
            tool_calls=choice.message.tool_calls,
        )

class AnthropicClient(LLMClient):
    def __init__(self, model: str = "claude-opus-4-6", api_key: str = None):
        from anthropic import AsyncAnthropic
        self.client = AsyncAnthropic(api_key=api_key)
        self.model = model

    async def chat(self, messages, tools=None) -> LLMResponse:
        anthropic_messages = [{"role": m.role, "content": m.content} for m in messages if m.role != "system"]
        system = next((m.content for m in messages if m.role == "system"), "")
        kwargs = {"model": self.model, "max_tokens": 4096, "system": system, "messages": anthropic_messages}
        if tools:
            kwargs["tools"] = [{"name": t["function"]["name"], "description": t["function"]["description"], "input_schema": t["function"]["parameters"]} for t in tools]
        response = await self.client.messages.create(**kwargs)
        content = next((b.text for b in response.content if b.type == "text"), "")
        tool_calls = [{"id": b.id, "function": {"name": b.name, "arguments": json.dumps(b.input)}} for b in response.content if b.type == "tool_use"]
        return LLMResponse(content=content, tool_calls=tool_calls or None)
```

## Agentic API Endpoints
```
POST /api/v1/agents/{type}/run           → Synchronous (short tasks)
POST /api/v1/agents/{type}/run/stream    → SSE streaming
POST /api/v1/agents/{type}/run/async     → Returns job_id, poll for result
GET  /api/v1/jobs/{job_id}               → Job status + result
GET  /api/v1/sessions/{id}/messages      → Full conversation history
POST /api/v1/hitl/approvals/{id}/decide  → Approve/reject HITL action
GET  /api/v1/agents/{type}/capabilities  → Tool list + schema
```
