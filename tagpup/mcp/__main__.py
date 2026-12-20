"""python -m tagpup.mcp: the MCP server, over stdio (tagpup.mcp.server)."""
import sys

from tagpup.core import math_threads

math_threads.use(math_threads.LOOKING)   # first: before the server's imports load numpy and faiss

from tagpup.mcp import server  # noqa: E402

if __name__ == "__main__":
    sys.exit(server.main())
