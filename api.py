import json
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from src.backend import create_graph

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class ResearchRequest(BaseModel):
    query: str

@app.post("/research")
async def research(req: ResearchRequest):
    graph = create_graph()

    async def generate():
        async for chunk in graph.astream({
            "user_query": req.query,
            "search_queries": [],
            "search_results": [],
            "final_report": "",
            "is_sufficient": False,
            "missing_aspects": [],
            "iteration": 0
        }):
            node_name = list(chunk.keys())[0]
            node_data = chunk[node_name]

            # search_results 内容太大，只传摘要给前端
            payload = {"node": node_name, "data": {}}
            if "final_report" in node_data:
                payload["data"]["final_report"] = node_data["final_report"]
            if "search_results" in node_data:
                payload["data"]["sources"] = [
                    {"source_id": r["source_id"], "title": r["title"], "url": r["url"]}
                    for r in node_data["search_results"]
                ]
            if "search_queries" in node_data:
                payload["data"]["queries_count"] = len(node_data["search_queries"])
            if "iteration" in node_data:
                payload["data"]["iteration"] = node_data["iteration"]

            yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")
