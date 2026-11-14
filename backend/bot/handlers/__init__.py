from backend.bot.handlers.catch_all_handler import router as catch_all_router
from backend.bot.handlers.start_handler import router as start_router

routers = (start_router, catch_all_router)
