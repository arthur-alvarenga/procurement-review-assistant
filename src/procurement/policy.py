import asyncio
import json
import os
from importlib.resources import files

from procurement.llm import ExtractionError, OpenAIClient
from procurement.schemas import Policy


def local_policy() -> Policy:
    return Policy.model_validate_json(files("procurement").joinpath("policy.json").read_text())


async def agent_policy():
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    trace = []
    async with asyncio.timeout(90):
        async with streamable_http_client(os.getenv("MCP_URL", "http://127.0.0.1:8001/mcp")) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                tool = next(t for t in tools.tools if t.name == "get_purchase_policy")
                client = OpenAIClient()
                messages = [{"role": "system", "content": "Retrieve the purchase policy using the provided tool. After receiving it, acknowledge receipt briefly. Do not invent or alter policy rules."},
                            {"role": "user", "content": "Retrieve the current purchase policy for quotation review."}]
                tool_spec = {"type": "function", "function": {"name": tool.name, "description": tool.description or "Read the purchase policy", "parameters": tool.inputSchema}}
                message = await asyncio.to_thread(client.chat, messages, tools=[tool_spec], tool_choice={"type": "function", "function": {"name": tool.name}}, parallel_tool_calls=False)
                calls = message.get("tool_calls", [])
                if len(calls) != 1 or calls[0]["function"]["name"] != tool.name or json.loads(calls[0]["function"]["arguments"]) != {}:
                    raise ExtractionError("The policy agent requested an unsupported tool call.")
                trace.append("Model requested get_purchase_policy (required tool choice).")
                result = await session.call_tool(tool.name, arguments={})
                if result.isError:
                    raise ExtractionError("The MCP policy tool returned an error.")
                payload = "".join(c.text for c in result.content if c.type == "text")
                policy = Policy.model_validate_json(payload)
                trace.append(f"MCP client executed get_purchase_policy over Streamable HTTP; policy {policy.version} received.")
                messages.extend([message, {"role": "tool", "tool_call_id": calls[0]["id"], "content": policy.model_dump_json()}])
                await asyncio.to_thread(client.chat, messages)
                trace.append("Tool result returned to the model; Python applies the validated policy.")
                return policy, trace


def load_policy(mode: str):
    if mode == "local":
        return local_policy(), []
    try:
        return asyncio.run(agent_policy())
    except Exception as exc:
        raise ExtractionError("The required MCP policy consultation failed; no recommendation was generated.") from exc
