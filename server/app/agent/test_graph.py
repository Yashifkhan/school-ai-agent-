import asyncio

from app.agent.graph import agent_graph
from app.main import app


async def main():
    async with app.router.lifespan_context(app):
        result = await agent_graph.ainvoke({
            "query": "Show me all students",
            "source_results": [],
        })

    print("\n========== CLASSIFICATION ==========")
    print(result.get("classification"))
    print("\n========== SOURCE RESULTS ==========")
    print(result.get("source_results"))
    print("\n========== FINAL ANSWER ==========")
    print(result.get("final_answer"))


if __name__ == "__main__":
    asyncio.run(main())
