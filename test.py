from  tools.tavily_tool import tavily_search
from tools.flight_tool import search_flights

# result = tavily_search("Best Season to visit Lapland")
result = search_flights("Plan a 7 days Lapland trip from Chennai")
print(result)