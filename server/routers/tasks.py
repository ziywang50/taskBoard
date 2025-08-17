from datetime import datetime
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

@router.post("/create", response_model=Task, status_code=status.HTTP_201_CREATED)
async def create_task(
    task_data: TaskCreate,
    current_user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Create a new task with the current user as the leader/owner.
    """
    # Create the task
    db_task = TaskModel(
        title=task_data.title,
        description=task_data.description,
        status=task_data.status,
        start_time=task_data.start_time,
        end_time=None,  # Always set to None when creating
        created_at=datetime.utcnow()
    )
    
    db.add(db_task)
    db.commit()
    db.refresh(db_task)
    
    # Add creator as task leader (OWNER role)
    task_leader = TaskMemberModel(
        task_id=db_task.id,
        user_id=current_user.id,
        role=MemberRole.OWNER,  # This makes them the leader
        status=MemberStatus.INCOMPLETE
    )
    
    db.add(task_leader)
    db.commit()
    db.refresh(db_task)
    
    return db_task

@router.delete("/delete/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    task_id: int,
    current_user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db)
):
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
            TaskMemberModel.role == MemberRole.OWNER  # Must be the leader
        )
    ).first()
    
    if not current_user.is_admin and not task_member:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only task leaders or admins can delete tasks"
        )
    
    # Delete the task (cascade will handle members and notes)
    db.delete(task)
    db.commit()
    
    return {"message": "Task deleted successfully"}