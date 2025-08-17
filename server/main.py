import os
from fastapi import FastAPI
from dotenv import load_dotenv
from database import engine, Base
from routers import auth, tasks

# Load environment variables from .env file
load_dotenv()

# Create database tables
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title=os.getenv("APP_NAME", "TaskBoard API"),
    version=os.getenv("APP_VERSION", "1.0.0"),
    debug=os.getenv("DEBUG", "False").lower() == "true",
    description="A comprehensive task management API with user authentication and collaborative features",
    docs_url="/docs",  # Swagger UI URL (default)
    redoc_url="/redoc"  # ReDoc URL (alternative documentation)
)

# Include routers
app.include_router(auth.router, prefix="/auth", tags=["Authentication"])
app.include_router(tasks.router, prefix="/tasks", tags=["Tasks"])

@app.get("/", tags=["Root"])
async def root():
    return {
        "message": "TaskBoard API is up!",
        "environment": os.getenv("DEBUG", "production"),
        "docs": "/docs",
        "redoc": "/redoc"
    }

@app.get("/health", tags=["Health"])
async def health_check():
    return {
        "status": "healthy",
        "database_url": os.getenv("DATABASE_URL", "Not configured"),
        "redis_url": os.getenv("REDIS_URL", "Not configured")
    }