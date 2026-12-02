import asyncio
from app.services.bootstrap import ensure_schema_and_auth_accounts


async def init_clean_database():
    print("Initializing clean PostgreSQL schema and role logins (no demo data)...")
    await ensure_schema_and_auth_accounts(clean_demo_data=True)
    print("Done.")


if __name__ == "__main__":
    asyncio.run(init_clean_database())
