from pydantic import BaseModel, EmailStr
from datetime import datetime
from typing import Optional, List
from models import TaskStatus, MemberRole, MemberStatus

# User Schemas
class UserBase(BaseModel):
    username: str
    email: EmailStr
    is_admin: bool = False

class UserCreate(UserBase):
    password: str
    is_admin: Optional[bool] = False

class UserUpdate(BaseModel):
    username: Optional[str] = None
    email: Optional[EmailStr] = None
    is_admin: Optional[bool] = None

class User(UserBase):
    id: int
    created_at: datetime
    
    class Config:
        from_attributes = True

# Task Schemas
class TaskBase(BaseModel):
    title: str
    description: Optional[str] = None
    status: TaskStatus = TaskStatus.TODO
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None

class TaskCreate(BaseModel):
    """Create endpoint accepts only 5 parameters"""
    title: str
    description: Optional[str] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    member_emails: Optional[List[EmailStr]] = []
    # status is NOT included - will default to TODO in backend

# Task Update Schemas
class TaskUpdate(BaseModel):
    """General task update schema"""
    title: Optional[str] = None
    description: Optional[str] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    member_emails: Optional[List[EmailStr]] = None  # Updated to use emails like create

# TaskStatusUpdate class removed

# Task Member Schemas
class TaskMemberBase(BaseModel):
    role: MemberRole = MemberRole.MEMBER
    status: MemberStatus = MemberStatus.INCOMPLETE

class TaskMemberCreate(TaskMemberBase):
    user_id: int

class TaskMemberUpdate(BaseModel):
    role: Optional[MemberRole] = None
    status: Optional[MemberStatus] = None

class TaskMemberStatusUpdate(BaseModel):
    """Schema for updating member status only"""
    status: MemberStatus

class TaskMember(TaskMemberBase):
    task_id: int
    user_id: int
    user: User
    
    class Config:
        from_attributes = True

# Task Note Schemas
class TaskNoteBase(BaseModel):
    text: str

class TaskNoteCreate(TaskNoteBase):
    pass

class TaskNoteUpdate(BaseModel):
    text: Optional[str] = None

class TaskNote(TaskNoteBase):
    id: int
    task_id: int
    user_id: int
    created_at: datetime
    user: User
    
    class Config:
        from_attributes = True

# Complete Task Schema with Members and Notes
class Task(TaskBase):
    id: int
    created_at: datetime
    members: List[TaskMember] = []
    notes: List[TaskNote] = []
    
    class Config:
        from_attributes = True

# Authentication Schemas
class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    username: Optional[str] = None

class LoginRequest(BaseModel):
    """Simple login request with just email and password."""
    email: str
    password: str