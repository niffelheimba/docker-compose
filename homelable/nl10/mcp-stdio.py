"""Run the deployed Homelable MCP tools over an authenticated SSH stdio session.

Install on the Docker host and invoke with python3. HTTP remains loopback-only.
Credentials are read inside the existing container, never copied to the client.
"""
import os

SERVER = '''
import asyncio
from mcp.server.stdio import stdio_server
from app.main import mcp_server
from app.backend_client import backend

async def main():
    await backend.start()
    try:
        async with stdio_server() as (reader, writer):
            await mcp_server.run(reader, writer, mcp_server.create_initialization_options())
    finally:
        await backend.stop()

asyncio.run(main())
'''

if __name__ == "__main__":
    os.execvp("docker", ["docker", "exec", "-i", "homelable-mcp-1", "python", "-c", SERVER])
