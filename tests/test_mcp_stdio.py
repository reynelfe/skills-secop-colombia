"""Smoke test del transporte MCP real, sin consultar Socrata."""

import asyncio
import os
from pathlib import Path
import sys
import unittest

try:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
except ModuleNotFoundError as exc:
    if exc.name != "mcp":
        raise
    ClientSession = None


@unittest.skipIf(ClientSession is None, "instalar el extra [mcp]")
class McpTransportTest(unittest.TestCase):
    def test_initialize_catalog_and_read_only_call(self):
        async def run():
            root = Path(__file__).resolve().parents[1]
            command = StdioServerParameters(
                command=sys.executable,
                args=["-c", "from secop_colombia.mcp_server import main; main()"],
                cwd=str(root),
                env={"PYTHONUNBUFFERED": "1", "PATH": os.environ.get("PATH", "")},
            )
            async with stdio_client(command) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    catalog = await session.list_tools()
                    self.assertSetEqual(
                        {tool.name for tool in catalog.tools},
                        {
                            "search_processes",
                            "get_process",
                            "search_contracts",
                            "search_paa",
                            "get_contract_history",
                            "sources",
                        },
                    )
                    for tool in catalog.tools:
                        self.assertIsNotNone(tool.annotations)
                        self.assertTrue(tool.annotations.readOnlyHint)
                    result = await session.call_tool("sources", {})
                    self.assertFalse(result.isError)
                    self.assertIn("p6dx-8zbt", result.model_dump_json())
                    self.assertIn("jbjy-vk9h", result.model_dump_json())

        asyncio.run(asyncio.wait_for(run(), timeout=15))
