import asyncio
from app.services.bootstrap import ensure_schema_and_auth_accounts


if __name__ == "__main__":
    asyncio.run(ensure_schema_and_auth_accounts(clean_demo_data=True))
