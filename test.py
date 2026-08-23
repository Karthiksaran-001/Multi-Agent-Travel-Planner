from  tools.tavily_tool import tavily_search
from tools.flight_tool import search_flights
from backend import run_travel_agent
from mcp_client import get_all_tools , tavily_mcp_search
import asyncio


if __name__ == "__main__":
    # asyncio.run(tavily_mcp_search("Best Season to visit Lapland"))
    asyncio.run(get_all_tools())

