from backend.bot.handlers.admin import router as admin_router
from backend.bot.handlers.catch_all_handler import router as catch_all_router
from backend.bot.handlers.reminders_handler import router as reminders_router
from backend.bot.handlers.start_handler import router as start_router

start_router.include_router(admin_router)

routers = (start_router, reminders_router, catch_all_router)
