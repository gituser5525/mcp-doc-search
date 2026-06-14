import anyio
import click
from mcp import types
from mcp.server import Server, ServerRequestContext
from urllib.parse import urlparse
from pathlib import Path

DOCS_DIR = Path(__file__).parent / "docs"


async def fetch_query(
    query: str,
) -> list[types.ContentBlock]:

    results = []

    for file_path in DOCS_DIR.glob("*.txt"):
        content = file_path.read_text(encoding="utf-8")

        if query.lower() in content.lower():

            snippet = content[:100].replace("\n", " ")

            results.append( # type: ignore
                f"""
Resource: docs://{file_path.stem}

Preview:
{snippet}
""".strip()
            )

    if not results:
        result_text = f"No documents found containing '{query}'"
    else:
        result_text = "\n\n" + ("=" * 60) + "\n\n".join(results) # type: ignore

    return [
        types.TextContent(
            type="text",
            text=result_text,
        )
    ]

async def handle_list_tools(
    ctx: ServerRequestContext, params: types.PaginatedRequestParams | None
) -> types.ListToolsResult:
    return types.ListToolsResult(
        tools=[
            types.Tool(
                name="search_docs",
                title="Docs Searcher",
                description="Search the query text in the docs",
                input_schema={
                    "type": "object",
                    "required": ["query"],
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Query to search",
                        }
                    },
                },
            )
        ]
    )


async def handle_call_tool(ctx: ServerRequestContext, params: types.CallToolRequestParams) -> types.CallToolResult:
    arguments = params.arguments or {}
    if params.name == "search_docs":
        if "query" not in arguments:
            raise ValueError("Missing required argument 'url'")
        content = await fetch_query(arguments["query"])
        return types.CallToolResult(content=content)
    else :
        raise ValueError(f"Unknown tool: {params.name}")
    

async def handle_list_resources(
    ctx: ServerRequestContext,
    params: types.PaginatedRequestParams | None,
) -> types.ListResourcesResult:

    resources = []

    for file_path in DOCS_DIR.glob("*.txt"):
        resources.append( # type: ignore
            types.Resource(
                uri=f"docs://{file_path.stem}",
                name=file_path.stem,
                title=file_path.stem.replace("_", " ").title(),
                description=f"Documentation for {file_path.stem}",
                mime_type="text/plain",
            )
        )

    return types.ListResourcesResult(resources=resources) # type: ignore


async def handle_read_resource(
    ctx: ServerRequestContext,
    params: types.ReadResourceRequestParams,
) -> types.ReadResourceResult:

    parsed = urlparse(str(params.uri))

    doc_name = parsed.netloc

    file_path = DOCS_DIR / f"{doc_name}.txt"

    if not file_path.exists():
        raise ValueError(f"Unknown resource: {params.uri}")

    content = file_path.read_text(encoding="utf-8")

    return types.ReadResourceResult(
        contents=[
            types.TextResourceContents(
                uri=str(params.uri),
                text=content,
                mime_type="text/plain",
            )
        ]
    )


@click.command()
@click.option("--port", default=8000, help="Port to listen on for HTTP")
@click.option(
    "--transport",
    type=click.Choice(["stdio", "streamable-http"]),
    default="stdio",
    help="Transport type",
)
def main(port: int, transport: str) -> int:
    app = Server(
        "mcp-doc-search",
        on_list_tools=handle_list_tools,
        on_call_tool=handle_call_tool,
        on_list_resources=handle_list_resources,
        on_read_resource=handle_read_resource,
    )

    if transport == "streamable-http":
        import uvicorn

        uvicorn.run(app.streamable_http_app(), host="127.0.0.1", port=port)
    else:
        from mcp.server.stdio import stdio_server

        async def arun():
            async with stdio_server() as streams:
                await app.run(streams[0], streams[1], app.create_initialization_options())

        anyio.run(arun)

    return 0
