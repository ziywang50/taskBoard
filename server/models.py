from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey, Enum, Index
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from database import Base
import enum

class TaskStatus(str, enum.Enum):
    TODO = "todo"
    INPROGRESS = "inprogress"
    END = "end"
    PASTDUE = "pastDue"

class MemberRole(str, enum.Enum):
    MEMBER = "member"
    TEAM_LEADER = "team_leader"

class MemberStatus(str, enum.Enum):
    INCOMPLETE = "incomplete"
    INPROGRESS = "inprogress"
    COMPLETED = "completed"

class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), nullable=False)
    email = Column(String(100), nullable=False, unique=True, index=True)  # 🔍 Login lookups
    password = Column(String(255), nullable=False)
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    task_memberships = relationship("TaskMember", back_populates="user")
    task_notes = relationship("TaskNote", back_populates="user")

class Task(Base):
    __tablename__ = "tasks"
    
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(Enum(TaskStatus), nullable=False, default=TaskStatus.TODO, index=True)  # 🔍 Status filtering
    start_time = Column(DateTime(timezone=False), nullable=True)
    end_time = Column(DateTime(timezone=True), nullable=True, index=True)  # 🔍 Deadline queries
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)  # 🔍 Sorting
    
    # Relationships
    members = relationship("TaskMember", back_populates="task", cascade="all, delete-orphan")
    notes = relationship("TaskNote", back_populates="task", cascade="all, delete-orphan")
    
    # Critical composite index for dashboard queries
    __table_args__ = (
        Index('idx_task_status_created', 'status', 'created_at'),  # Status filtering + sorting
    )

class TaskMember(Base):
    __tablename__ = "task_members"
    
    task_id = Column(Integer, ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role = Column(Enum(MemberRole), nullable=False, default=MemberRole.MEMBER)
    status = Column(Enum(MemberStatus), nullable=False, default=MemberStatus.INCOMPLETE, index=True)  # 🔍 Progress tracking
    
    # Relationships
    task = relationship("Task", back_populates="members")
    user = relationship("User", back_populates="task_memberships")

class TaskNote(Base):
    __tablename__ = "task_notes"
    
    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)  # 🔍 Task notes lookup
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    text = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    task = relationship("Task", back_populates="notes")
    user = relationship("User", back_populates="task_notes")
