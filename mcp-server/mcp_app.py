"""The single FastMCP instance shared by every tool module."""

from mcp.server.fastmcp import FastMCP

import config

mcp = FastMCP("searxng-research", host=config.MCP_HOST, port=config.MCP_PORT)
