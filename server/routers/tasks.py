from datetime import datetime
import redis
import json
import os
from typing import List, Dict, Any  # Add this import
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import and_

from database import get_db
from models import Task as TaskModel, TaskMember as TaskMemberModel, User as UserModel
from schemas import TaskCreate, Task
from routers.auth import get_current_user
from models import MemberRole, MemberStatus
from schemas import TaskCreate, Task, TaskUpdate, TaskStatusUpdate
from models import TaskStatus

# Create router
router = APIRouter(prefix="/tasks", tags=["Tasks"])

# Redis client
redis_client = redis.Redis(
    host=os.getenv('REDIS_HOST', 'localhost'),
    port=int(os.getenv('REDIS_PORT', 6379)),
    db=int(os.getenv('REDIS_DB', 0)),
    decode_responses=True
)

@router.post("/create", response_model=Task, status_code=status.HTTP_201_CREATED)
async def create_task(
    task_data: TaskCreate,
    current_user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Task:
    """
    Create a new task with the current user as the leader/owner.
    """
    # Validate that end_time is not before start_time
    if task_data.start_time and task_data.end_time and task_data.end_time < task_data.start_time:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="End time cannot be before start time"
        )
    
    # Validate member emails if provided
    member_users = []
    if task_data.member_emails:
        for email in task_data.member_emails:
            # Check if trying to add yourself
            if email == current_user.email:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot add yourself as a member - you are already the team leader"
                )
            
            user = db.query(UserModel).filter(UserModel.email == email).first()
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"User with email {email} not found"
                )
            member_users.append(user)
    
    # Create the task in Postgres
    db_task = TaskModel(
        title=task_data.title,
        description=task_data.description,
        status=task_data.status,
        start_time=task_data.start_time,
        end_time=task_data.end_time,
        created_at=datetime.utcnow()
    )
    
    db.add(db_task)
    db.commit()
    db.refresh(db_task)
    
    # Add creator as task leader (TEAM_LEADER role)
    task_leader = TaskMemberModel(
        task_id=db_task.id,
        user_id=current_user.id,
        role=MemberRole.TEAM_LEADER,
        status=MemberStatus.INCOMPLETE
    )
    db.add(task_leader)
    
    # Add members if provided
    for user in member_users:
        # Skip if the user is already the task leader
        if user.id != current_user.id:
            task_member = TaskMemberModel(
                task_id=db_task.id,
                user_id=user.id,
                role=MemberRole.MEMBER,
                status=MemberStatus.INCOMPLETE
            )
            db.add(task_member)
    
    db.commit()
    db.refresh(db_task)
    
    # Redis operations - only caching and pub/sub
    try:
        # Cache the task object for quick retrieval
        task_dict = {
            "id": db_task.id,
            "title": db_task.title,
            "description": db_task.description,
            "status": db_task.status.value,
            "start_time": db_task.start_time.isoformat() if db_task.start_time else None,
            "end_time": db_task.end_time.isoformat() if db_task.end_time else None,
            "created_at": db_task.created_at.isoformat(),
            "action": "created",
            "created_by": current_user.username
        }
        
        # Cache task for 1 hour
        redis_client.setex(f"task:{db_task.id}", 3600, json.dumps(task_dict))
        
        # Publish task_created event to tasks:updates Pub/Sub
        # Include all affected users in the event
        affected_users = [current_user.id]
        if task_data.member_emails:
            for member_email in task_data.member_emails:
                member_user = db.query(UserModel).filter(UserModel.email == member_email).first()
                if member_user:
                    affected_users.append(member_user.id)
        
        event_data = {
            'event': 'task_created',
            'task_id': db_task.id,
            'affected_users': affected_users,  # All users who should see this task
            'status': 'todo',
            'title': db_task.title
        }
        redis_client.publish('tasks:updates', json.dumps(event_data))
        
    except Exception as e:
        # Log Redis error but don't fail the request
        print(f"Redis error in create_task: {e}")
    
    return db_task

@router.delete("/delete/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    task_id: int,
    current_user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> None:  # Changed from Dict[str, str] to None
    """
    Delete a task. Only the task leader (owner) or admin can delete.
    """
    # Get the task
    task = db.query(TaskModel).filter(TaskModel.id == task_id).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )
    
    # Check if user is the task leader or admin
    task_member = db.query(TaskMemberModel).filter(
        and_(
            TaskMemberModel.task_id == task_id,
            TaskMemberModel.user_id == current_user.id,
            TaskMemberModel.role == MemberRole.TEAM_LEADER  # Must be the leader
        )
    ).first()
    
    if not current_user.is_admin and not task_member:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only task leaders or admins can delete tasks"
        )
    
    # Get all task members for Redis cleanup
    task_members = db.query(TaskMemberModel).filter(
        TaskMemberModel.task_id == task_id
    ).all()
    
    # Get current task status from database for Redis cleanup
    current_task_status = task.status.lower()  # e.g., "todo", "in_progress", "completed"
    
    # Delete the task from Postgres (cascade will handle members and notes)
    db.delete(task)
    db.commit()
    
    # Redis cleanup operations - only pub/sub for real-time updates
    try:
        # Publish task_deleted event to task_updates Pub/Sub
        event_data = {
            'event': 'task_deleted',
            'task_id': task_id,
            'affected_users': [member.user_id for member in task_members]
        }
        redis_client.publish('task_updates', json.dumps(event_data))
        
    except Exception as e:
        # Log Redis error but don't fail the request
        print(f"Redis error in delete_task: {e}")
    
    # Remove the return statement - 204 responses should have no body
    # return {"message": "Task deleted successfully"}  # Remove this line

@router.get("/my-tasks", response_model=List[Task])
async def get_my_tasks(
    current_user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> List[Task]:
    """
    Get all tasks for the current user where they are a member (either user or team leader).
    """
    # Query tasks where user is a member (any role: MEMBER or TEAM_LEADER)
    tasks = db.query(TaskModel).join(
        TaskMemberModel, TaskModel.id == TaskMemberModel.task_id
    ).filter(
        TaskMemberModel.user_id == current_user.id
    ).all()
    
    return tasks

@router.put("/update/{task_id}", response_model=Task)
async def update_task(
    task_id: int,
    task_data: TaskUpdate,
    current_user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Task:
    """
    Update task details (title, description, times, members)
    """
    # Get the task
    task = db.query(TaskModel).filter(TaskModel.id == task_id).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )
    
    # Check if user is a member or team leader of this task
    task_member = db.query(TaskMemberModel).filter(
        and_(
            TaskMemberModel.task_id == task_id,
            TaskMemberModel.user_id == current_user.id
        )
    ).first()
    
    if not task_member:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this task"
        )
    
    # Only team leaders can update task details
    if task_member.role != MemberRole.TEAM_LEADER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only team leaders can update task details"
        )
    
    # Validate time constraints
    start_time = task_data.start_time if task_data.start_time is not None else task.start_time
    end_time = task_data.end_time if task_data.end_time is not None else task.end_time
    
    if start_time and end_time and end_time < start_time:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="End time cannot be before start time"
        )
    
    # Update task fields
    if task_data.title is not None:
        task.title = task_data.title
    if task_data.description is not None:
        task.description = task_data.description
    if task_data.start_time is not None:
        task.start_time = task_data.start_time
    if task_data.end_time is not None:
        task.end_time = task_data.end_time
    
    # Handle member updates
    if task_data.member_emails is not None:
        # Remove existing members (except team leader)
        db.query(TaskMemberModel).filter(
            and_(
                TaskMemberModel.task_id == task_id,
                TaskMemberModel.role != MemberRole.TEAM_LEADER
            )
        ).delete()
        
        # Add new members
        for email in task_data.member_emails:
            if email == current_user.email:
                continue  # Skip team leader
            
            user = db.query(UserModel).filter(UserModel.email == email).first()
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"User with email {email} not found"
                )
            
            # Add as member
            new_member = TaskMemberModel(
                task_id=task_id,
                user_id=user.id,
                role=MemberRole.MEMBER,
                status=MemberStatus.INCOMPLETE
            )
            db.add(new_member)
    
    db.commit()
    db.refresh(task)
    
    # Update Redis
    try:
        # Create task data for caching and pub/sub
        task_dict = {
            "id": task.id,
            "title": task.title,
            "description": task.description,
            "status": task.status.value,
            "start_time": task.start_time.isoformat() if task.start_time else None,
            "end_time": task.end_time.isoformat() if task.end_time else None,
            "created_at": task.created_at.isoformat(),
            "action": "updated",
            "updated_by": current_user.username
        }
        
        # Cache the task object (1 hour expiry)
        redis_client.setex(f"task:{task.id}", 3600, json.dumps(task_dict))
        
        # Publish task update event for real-time updates
        affected_users = [current_user.id]
        if task_data.member_emails:
            for member_email in task_data.member_emails:
                member_user = db.query(UserModel).filter(UserModel.email == member_email).first()
                if member_user:
                    affected_users.append(member_user.id)
        
        event_data = {
            'event': 'task_updated',
            'task': task_dict,
            'affected_users': affected_users
        }
        redis_client.publish('task_updates', json.dumps(event_data))
        
    except Exception as e:
        # Log Redis error but don't fail the request
        print(f"Redis error in update_task: {e}")
    
    return task
