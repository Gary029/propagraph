"""The MCP server starts over stdio and exposes every tool."""
import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent


def test_mcp_tools():
    async def run():
        params = StdioServerParameters(command=sys.executable, args=["-m", "propagraph.mcp_server"], cwd=str(ROOT))
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                names = {t.name for t in (await s.list_tools()).tools}
                res = await s.call_tool("trace_origin", {"post_id": "post-001"})
                return names, res.content[0].text

    names, text = asyncio.run(run())
    assert names == {"list_narratives", "list_headlines", "trace_origin", "match_text", "debunk_gaps",
                     "amplifier_rings", "run_cypher", "live_check", "check_article", "file_finding", "list_findings", "find_factchecks"}
    assert '"hops": 5' in text


def test_run_cypher_refuses_writes():
    async def run():
        params = StdioServerParameters(command=sys.executable, args=["-m", "propagraph.mcp_server"], cwd=str(ROOT))
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                res = await s.call_tool("run_cypher", {"query": "CREATE (:Post {id: 'x'})"})
                return res.content[0].text

    assert "refused" in asyncio.run(run())
