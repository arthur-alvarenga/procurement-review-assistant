import os

from mcp.server.fastmcp import FastMCP

from procurement.policy import local_policy

server = FastMCP(
    "Demo purchase policy", host=os.getenv("MCP_HOST", "127.0.0.1"), port=8001,
    stateless_http=True, json_response=True,
)


@server.tool()
def get_purchase_policy() -> str:
    """Return the versioned fictional purchase policy. Read-only; no arguments."""
    return local_policy().model_dump_json()


@server.tool()
def get_part_reference(pn: str) -> str:
    """Read a fictional USD/NE unit-price reference for an exact PN. All timestamps and prices are simulated."""
    from procurement.market import reference_from_json
    import json
    return json.dumps(reference_from_json(pn))


if __name__ == "__main__":
    server.run(transport="streamable-http")
