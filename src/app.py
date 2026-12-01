"""
High School Management System API

A super simple FastAPI application that allows students to view and sign up
for extracurricular activities at Mergington High School.
"""

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from pymongo.errors import PyMongoError
import logging
import os
from pathlib import Path
from .backend import routers, database

# Initialize web host
app = FastAPI(
    title="Mergington High School API",
    description="API for viewing and signing up for extracurricular activities"
)

# Initialize database with sample data if empty
database.init_database()

# Mount the static files directory for serving the frontend
current_dir = Path(__file__).parent
app.mount("/static", StaticFiles(directory=os.path.join(current_dir, "static")), name="static")

# Root endpoint to redirect to static index.html
@app.get("/")
def root():
    return RedirectResponse(url="/static/index.html")

# Include routers
app.include_router(routers.activities.router)
app.include_router(routers.auth.router)
app.include_router(routers.announcements.router)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, error):
    if not request.url.path.startswith(("/auth/", "/announcements")):
        return await request_validation_exception_handler(request, error)
    logging.getLogger(__name__).warning("Invalid request to %s", request.url.path)
    return JSONResponse(status_code=422, content=None)


@app.exception_handler(PyMongoError)
async def database_error(request, error):
    logging.getLogger(__name__).exception("Database request failed: %s", request.url.path)
    return JSONResponse(status_code=503, content=None)
