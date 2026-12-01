import asyncio

from app.agent.nodes import classify_query_node
from app.agent.source_nodes import school_db_node
from app.main import app


async def main():
    query = "Show me all students"
    state = {
        "query": query,
        "source_results": [],
        "conversation_id": "student-db-node-test",
    }
    state.update(classify_query_node(state))

    async with app.router.lifespan_context(app):
        result = school_db_node(state)

    print("\n========== SCHOOL DB NODE TEST ==========")
    print("Query:", query)
    print("Result:", result)


if __name__ == "__main__":
    asyncio.run(main())
