import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from database import engine, Base
from routers import auth, tasks, websocket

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

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],  # React dev server
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth.router, tags=["Authentication"])
app.include_router(tasks.router, tags=["Tasks"])
app.include_router(websocket.router, tags=["WebSocket"])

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