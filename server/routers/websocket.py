from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, HTTPException, status
from fastapi.security import HTTPBearer
from sqlalchemy.orm import Session
from typing import Dict, List
import json
import asyncio
from jose import JWTError, jwt
import os

from database import get_db
from models import User as UserModel
from routers.auth import get_user_by_email

# WebSocket router
router = APIRouter(prefix="/ws", tags=["WebSocket"])

# WebSocket connection manager
class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[int, WebSocket] = {}
        self.user_connections: Dict[int, int] = {}  # user_id -> connection_id
    
    async def connect(self, websocket: WebSocket, user_id: int):
        await websocket.accept()
        connection_id = id(websocket)
        self.active_connections[connection_id] = websocket
        self.user_connections[user_id] = connection_id
        print(f"User {user_id} connected with connection {connection_id}")
    
    def disconnect(self, user_id: int):
        if user_id in self.user_connections:
            connection_id = self.user_connections[user_id]
            if connection_id in self.active_connections:
                del self.active_connections[connection_id]
            del self.user_connections[user_id]
            print(f"User {user_id} disconnected")
    
    async def send_personal_message(self, message: dict, user_id: int):
        if user_id in self.user_connections:
            connection_id = self.user_connections[user_id]
            if connection_id in self.active_connections:
                websocket = self.active_connections[connection_id]
                try:
                    await websocket.send_text(json.dumps(message))
                except:
                    # Connection might be closed, remove it
                    self.disconnect(user_id)
    
    async def broadcast_to_task_members(self, message: dict, task_id: int, db: Session):
        # Get all members of the task
        from models import TaskMember as TaskMemberModel
        task_members = db.query(TaskMemberModel).filter(TaskMemberModel.task_id == task_id).all()
        
        for member in task_members:
            await self.send_personal_message(message, member.user_id)
    
    async def broadcast_to_all(self, message: dict):
        disconnected_users = []
        for user_id, connection_id in self.user_connections.items():
            if connection_id in self.active_connections:
                websocket = self.active_connections[connection_id]
                try:
                    await websocket.send_text(json.dumps(message))
                except:
                    disconnected_users.append(user_id)
        
        # Clean up disconnected users
        for user_id in disconnected_users:
            self.disconnect(user_id)

manager = ConnectionManager()

# WebSocket authentication
def get_user_from_token(token: str, db: Session) -> UserModel:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
    )
    
    try:
        SECRET_KEY = os.getenv("SECRET_KEY", "your-secret-key-here")
        ALGORITHM = "HS256"
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
    
    user = get_user_by_email(db, email=email)
    if user is None:
        raise credentials_exception
    
    return user

@router.websocket("/connect")
async def websocket_endpoint(websocket: WebSocket, token: str, db: Session = Depends(get_db)):
    try:
        # Authenticate user
        user = get_user_from_token(token, db)
        
        # Connect user
        await manager.connect(websocket, user.id)
        
        # Send welcome message
        await manager.send_personal_message({
            "type": "connection_established",
            "message": f"Welcome {user.username}!",
            "user_id": user.id
        }, user.id)
        
        try:
            while True:
                # Keep connection alive and handle incoming messages
                data = await websocket.receive_text()
                message_data = json.loads(data)
                
                # Handle different message types
                if message_data.get("type") == "ping":
                    await manager.send_personal_message({
                        "type": "pong",
                        "timestamp": message_data.get("timestamp")
                    }, user.id)
                
        except WebSocketDisconnect:
            manager.disconnect(user.id)
            
    except HTTPException:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
    except Exception as e:
        print(f"WebSocket error: {e}")
        await websocket.close(code=status.WS_1011_INTERNAL_ERROR)

# Function to send task updates (to be called from task routes)
async def notify_task_update(task_id: int, update_type: str, data: dict, db: Session):
    message = {
        "type": "task_update",
        "update_type": update_type,  # "created", "updated", "deleted", "member_status_changed"
        "task_id": task_id,
        "data": data,
        "timestamp": asyncio.get_event_loop().time()
    }
    await manager.broadcast_to_task_members(message, task_id, db)

# Function to send general notifications
async def notify_user(user_id: int, notification_type: str, data: dict):
    message = {
        "type": "notification",
        "notification_type": notification_type,
        "data": data,
        "timestamp": asyncio.get_event_loop().time()
    }
    await manager.send_personal_message(message, user_id)