"""Provision the first administrator from a trusted server console only."""

import asyncio
import sys

from backend.core.db import session_scope
from backend.core.facades.admin import AdminFacade


async def main() -> None:
    async with session_scope() as session:
        await AdminFacade(session).bootstrap(int(sys.argv[1]))


if __name__ == "__main__":
    asyncio.run(main())
