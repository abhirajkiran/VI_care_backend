import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.bootstrap import ensure_schema_and_auth_accounts


if __name__ == "__main__":
    asyncio.run(ensure_schema_and_auth_accounts(clean_demo_data=True))
