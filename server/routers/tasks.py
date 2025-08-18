from datetime import datetime
import redis
from redis import Redis  # Add this import
import json
import os
from typing import List, Dict, Any  # Add this import
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import and_

from database import get_db
from models import Task as TaskModel, TaskMember as TaskMemberModel, User as UserModel
from routers.auth import get_current_user
from models import MemberRole, MemberStatus
from schemas import TaskCreate, Task, TaskUpdate, TaskMemberStatusUpdate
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
        status=TaskStatus.TODO,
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
        # Line 136 - CREATE task (change from tasks:updates to task:updates)
        redis_client.publish('task:updates', json.dumps(event_data))
        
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
        # Line 196 - DELETE task (change from task_updates to task:updates) 
        redis_client.publish('task:updates', json.dumps(event_data))
        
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

# NEW ENDPOINT 1: Get tasks by TaskStatus
@router.get("/by-status/{task_status}", response_model=List[Task])
async def get_tasks_by_status(
    task_status: TaskStatus,
    current_user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> List[Task]:
    """
    Get all tasks filtered by TaskStatus (todo, inprogress, end, pastdue)
    where the current user is a member.
    """
    tasks = db.query(TaskModel).join(
        TaskMemberModel, TaskModel.id == TaskMemberModel.task_id
    ).filter(
        and_(
            TaskMemberModel.user_id == current_user.id,
            TaskModel.status == task_status
        )
    ).all()
    
    return tasks

# NEW ENDPOINT 2: Get tasks by current user's MemberStatus
@router.get("/by-my-status/{member_status}", response_model=List[Task])
async def get_tasks_by_my_status(
    member_status: MemberStatus,
    current_user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> List[Task]:
    """
    Get all tasks filtered by the current user's MemberStatus (incomplete, inprogress, completed)
    in those tasks.
    """
    tasks = db.query(TaskModel).join(
        TaskMemberModel, TaskModel.id == TaskMemberModel.task_id
    ).filter(
        and_(
            TaskMemberModel.user_id == current_user.id,
            TaskMemberModel.status == member_status
        )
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
    
    # Check if user has privilege (team leader or admin)
    has_privilege = task_member.role == MemberRole.TEAM_LEADER or current_user.is_admin
    
    # Only team leaders or admins can update task details
    if not has_privilege:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only team leaders or admins can update task details"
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

# Helper function to calculate task status based on member statuses
def calculate_task_status(task: TaskModel, db: Session) -> TaskStatus:
    """
    Calculate task status based on member statuses:
    - END: All members are COMPLETED
    - INPROGRESS: At least one member is INPROGRESS or COMPLETED
    - TODO: All members are INCOMPLETE
    - PASTDUE: Past due date and still in TODO or INPROGRESS
    """
    from datetime import datetime, timezone
    
    # Get all member statuses
    member_statuses = [member.status for member in task.members]
    
    if not member_statuses:
        return TaskStatus.TODO
    
    # Check if all members are complete
    if all(status == MemberStatus.COMPLETED for status in member_statuses):
        return TaskStatus.END
    
    # Check if at least one member is in progress or complete
    if any(status in [MemberStatus.INPROGRESS, MemberStatus.COMPLETED] for status in member_statuses):
        calculated_status = TaskStatus.INPROGRESS
    else:
        calculated_status = TaskStatus.TODO
    
    # Check for past due - fix timezone comparison
    if task.end_time:
        # Make datetime.now() timezone-aware to match task.end_time
        current_time = datetime.now(timezone.utc)
        if current_time > task.end_time:
            if calculated_status in [TaskStatus.TODO, TaskStatus.INPROGRESS]:
                return TaskStatus.PASTDUE
    
    return calculated_status

# New endpoint for updating member status
@router.put("/{task_id}/member-status", response_model=Task)
async def update_member_status(
    task_id: int,
    status_data: TaskMemberStatusUpdate,
    db: Session = Depends(get_db),
    current_user: UserModel = Depends(get_current_user)
    # Remove: redis_client: Redis = Depends(get_redis)
):
    # Use the global redis_client directly instead of the injected one
    """
    Update the current user's status for a specific task.
    Task status will be automatically calculated based on all member statuses.
    """
    # Get the task
    task = db.query(TaskModel).filter(TaskModel.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    # Check if current user is a member of this task
    member = db.query(TaskMemberModel).filter(
        TaskMemberModel.task_id == task_id,
        TaskMemberModel.user_id == current_user.id
    ).first()
    
    if not member:
        raise HTTPException(
            status_code=403, 
            detail="You are not a member of this task"
        )
    
    # Update member status
    member.status = status_data.status
    
    # Calculate and update task status automatically
    new_task_status = calculate_task_status(task, db)
    task.status = new_task_status
    
    try:
        db.commit()
        db.refresh(task)
        
        # Update Redis cache
        task_dict = {
            "id": task.id,
            "title": task.title,
            "description": task.description,
            "status": task.status.value,
            "start_time": task.start_time.isoformat() if task.start_time else None,
            "end_time": task.end_time.isoformat() if task.end_time else None,
            "created_at": task.created_at.isoformat(),
            "members": [
                {
                    "user_id": m.user_id,
                    "role": m.role.value,
                    "status": m.status.value,
                    "user": {
                        "id": m.user.id,
                        "username": m.user.username,
                        "email": m.user.email
                    }
                } for m in task.members
            ]
        }
                
        # Remove await - use synchronous methods
        redis_client.setex(f"task:{task.id}", 3600, json.dumps(task_dict))
        
        # Publish update to all task members
        affected_user_ids = [m.user_id for m in task.members]
        for user_id in affected_user_ids:
            redis_client.publish(
                f"user:{user_id}:tasks",
                json.dumps({
                    "type": "task_updated",
                    "task": task_dict
                })
            )
        
        return task
        
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to update member status: {str(e)}")

# Background job function for checking past due tasks
def check_past_due_tasks(db: Session, redis_client: Redis):
    """
    Background job to check and update past due tasks.
    This should be called periodically (e.g., every hour).
    """
    from datetime import datetime
    
    # Get all tasks that are past due but not marked as PASTDUE
    now = datetime.now()
    tasks = db.query(TaskModel).filter(
        TaskModel.end_time < now,
        TaskModel.status.in_([TaskStatus.TODO, TaskStatus.INPROGRESS])
    ).all()
    
    updated_tasks = []
    
    for task in tasks:
        # Recalculate status (this will set to PASTDUE if conditions are met)
        new_status = calculate_task_status(task, db)
        if new_status != task.status:
            task.status = new_status
            updated_tasks.append(task)
    
    if updated_tasks:
        try:
            db.commit()
            
            # Update Redis cache and notify users for each updated task
            for task in updated_tasks:
                db.refresh(task)
                
                task_dict = {
                    "id": task.id,
                    "title": task.title,
                    "description": task.description,
                    "status": task.status.value,
                    "start_time": task.start_time.isoformat() if task.start_time else None,
                    "end_time": task.end_time.isoformat() if task.end_time else None,
                    "created_at": task.created_at.isoformat(),
                    "members": [
                        {
                            "user_id": m.user_id,
                            "role": m.role.value,
                            "status": m.status.value,
                            "user": {
                                "id": m.user.id,
                                "username": m.user.username,
                                "email": m.user.email
                            }
                        } for m in task.members
                    ]
                }
                
                # Notify all task members
                affected_user_ids = [m.user_id for m in task.members]
                for user_id in affected_user_ids:
                    redis_client.publish(
                        f"user:{user_id}:tasks",
                        json.dumps({
                            "type": "task_updated",
                            "task": task_dict
                        })
                    )
                        
        except Exception as e:
            db.rollback()
            print(f"Error updating past due tasks: {str(e)}")
    
    return len(updated_tasks)

# Add this new endpoint after the existing endpoints
@router.get("/can-edit/{task_id}", response_model=dict)
async def can_edit_task(
    task_id: int,
    current_user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> dict:
    """
    Check if current user can edit a specific task (team leader or admin)
    """
    # Get the task
    task = db.query(TaskModel).filter(TaskModel.id == task_id).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )
    
    # Check if user is team leader of this task
    task_member = db.query(TaskMemberModel).filter(
        and_(
            TaskMemberModel.task_id == task_id,
            TaskMemberModel.user_id == current_user.id,
            TaskMemberModel.role == MemberRole.TEAM_LEADER
        )
    ).first()
    
    # User can edit if they are admin OR team leader
    can_edit = current_user.is_admin or task_member is not None
    
    return {
        "can_edit": can_edit,
        "reason": "admin" if current_user.is_admin else "team_leader" if task_member else "no_permission"
    }