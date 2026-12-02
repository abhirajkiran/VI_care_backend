import asyncio
import sys
from app.services.bootstrap import ensure_schema_and_auth_accounts


async def main():
    clean = "--clean" in sys.argv
    print(f"Initializing PostgreSQL schema (clean_demo_data={clean})...")
    await ensure_schema_and_auth_accounts(clean_demo_data=clean)
    print("Database schema and role login accounts initialized cleanly (zero demo data).")


if __name__ == "__main__":
    asyncio.run(main())
