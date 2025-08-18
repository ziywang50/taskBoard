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
    
    # Redis operations
    try:
        # Add task_id to tasks:todo set
        redis_client.sadd('tasks:todo', db_task.id)
        
        # Update task:user:{user_id} hash for ALL task members (creator + assigned members)
        # First, add the task creator (team leader)
        redis_client.hset(f'task:user:{current_user.id}', db_task.id, 'todo')
        
        # Then, add all assigned members from member_emails
        if task_data.member_emails:
            for member_email in task_data.member_emails:
                # Get user_id for this email (we already validated these exist above)
                member_user = db.query(UserModel).filter(UserModel.email == member_email).first()
                if member_user:
                    redis_client.hset(f'task:user:{member_user.id}', db_task.id, 'todo')
        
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
    
    # Redis cleanup operations
    try:
        # Remove task_id from the appropriate status set
        redis_client.srem(f'tasks:{current_task_status}', task_id)
        
        # Remove from all affected users' task hashes
        for member in task_members:
            redis_client.hdel(f'task:user:{member.user_id}', task_id)
        
        # Publish task_deleted event to tasks:updates Pub/Sub
        event_data = {
            'event': 'task_deleted',
            'task_id': task_id,
            'previous_status': current_task_status,
            'affected_users': [member.user_id for member in task_members]
        }
        redis_client.publish('tasks:updates', json.dumps(event_data))
        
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
    Get all tasks for the current user using Redis for fast lookup + DB for complete data.
    """
    try:
        # Fast Redis lookup to get user's task IDs
        user_task_data = redis_client.hgetall(f'task:user:{current_user.id}')
        
        if not user_task_data:
            return []  # No tasks found in Redis
        
        # Extract task IDs
        task_ids = [int(task_id) for task_id in user_task_data.keys()]
        
        # Get complete task details from DB with relationships
        tasks = db.query(TaskModel).filter(
            TaskModel.id.in_(task_ids)
        ).all()
        
        return tasks
        
    except Exception as e:
        # Fallback to DB-only if Redis fails
        print(f"Redis error in get_my_tasks, falling back to DB: {e}")
        
        # DB fallback: get tasks where user is a member
        tasks = db.query(TaskModel).join(
            TaskMemberModel, TaskModel.id == TaskMemberModel.task_id
        ).filter(
            TaskMemberModel.user_id == current_user.id
        ).all()
        
        return tasks