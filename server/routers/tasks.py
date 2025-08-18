from datetime import datetime
from typing import List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import and_

from database import get_db
from models import Task as TaskModel, TaskMember as TaskMemberModel, User as UserModel, TaskNote as TaskNoteModel
from routers.auth import get_current_user
from models import MemberRole, MemberStatus
from schemas import TaskCreate, Task, TaskUpdate, TaskMemberStatusUpdate, TaskNoteCreate, TaskNoteUpdate, TaskNote
from models import TaskStatus
# Add WebSocket import
from routers.websocket import notify_task_update
from routers.websocket import manager
# Create router
router = APIRouter(prefix="/tasks", tags=["Tasks"])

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
    
    # Add WebSocket notification
    await notify_task_update(
        task_id=db_task.id,
        update_type="created",
        data={
            "id": db_task.id,
            "title": db_task.title,
            "description": db_task.description,
            "status": db_task.status.value,
            "start_time": db_task.start_time.isoformat() if db_task.start_time else None,
            "end_time": db_task.end_time.isoformat() if db_task.end_time else None,
            "created_at": db_task.created_at.isoformat(),
            "created_by": current_user.username
        },
        db=db
    )
    
    return db_task

@router.delete("/delete/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    task_id: int,
    current_user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> None:
    """
    Delete a task. Only team leaders or admins can delete tasks.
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
    
    # Check if user has privilege (team leader or admin)
    has_privilege = task_member.role == MemberRole.TEAM_LEADER or current_user.is_admin
    
    if not has_privilege:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only team leaders or admins can delete tasks"
        )
    
    # Capture task data AND members before deletion
    task_title = task.title
    task_members = db.query(TaskMemberModel).filter(TaskMemberModel.task_id == task_id).all()
    member_user_ids = [member.user_id for member in task_members]
    
    # Make sure the deleter is included in notifications
    if current_user.id not in member_user_ids:
        member_user_ids.append(current_user.id)
    
    # Delete task members first (foreign key constraint)
    db.query(TaskMemberModel).filter(TaskMemberModel.task_id == task_id).delete()
    
    # Delete the task
    db.delete(task)
    db.commit()
    
    # Send notifications to all former members (including yourself)
    message = {
        "type": "task_update",
        "update_type": "deleted",
        "task_id": task_id,
        "data": {
            "id": task_id,
            "title": task_title,
            "deleted_by": current_user.username
        }
    }
    
    for user_id in member_user_ids:
        await manager.send_personal_message(message, user_id)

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
    # First, update any past due tasks
    from datetime import datetime, timezone
    
    # Get all user's tasks that might be past due
    user_tasks = db.query(TaskModel).join(
        TaskMemberModel, TaskModel.id == TaskMemberModel.task_id
    ).filter(TaskMemberModel.user_id == current_user.id).all()
    
    # Update status for any past due tasks
    updated_tasks = []
    for task in user_tasks:
        new_status = calculate_task_status(task, db)
        if new_status != task.status:
            task.status = new_status
            updated_tasks.append(task)
    
    if updated_tasks:
        db.commit()
    
    # Now fetch tasks with the requested status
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
    
    # Add WebSocket notification
    await notify_task_update(
        task_id=task.id,
        update_type="updated",
        data={
            "id": task.id,
            "title": task.title,
            "description": task.description,
            "status": task.status.value,
            "start_time": task.start_time.isoformat() if task.start_time else None,
            "end_time": task.end_time.isoformat() if task.end_time else None,
            "updated_by": current_user.username
        },
        db=db
    )
    
    return task

# Helper function to calculate task status based on member statuses
def calculate_task_status(task: TaskModel, db: Session) -> TaskStatus:
    """
    Calculate task status based on member statuses and due date.
    
    @param task: The task model instance to calculate status for
    @param db: Database session for querying related data
    @return: Calculated TaskStatus enum value
    
    Status calculation logic:
    - COMPLETED: All members are COMPLETE
    - INPROGRESS: At least one member is INPROGRESS or COMPLETE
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
):
    """
    Update the current user's status for a specific task.
    Task status will be automatically calculated based on all member statuses.
    
    @param task_id: The ID of the task to update member status for
    @param status_data: TaskMemberStatusUpdate schema containing the new status
    @param db: Database session dependency
    @param current_user: Current authenticated user from JWT token
    @return: Updated Task model with recalculated status
    @raises HTTPException: 404 if task not found, 403 if user not a member, 500 on database error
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
        
        # Add WebSocket notification
        await notify_task_update(
            task_id=task.id,
            update_type="member_status_changed",
            data={
                "id": task.id,
                "title": task.title,
                "status": task.status.value,
                "member_id": current_user.id,
                "member_status": status_data.status.value,
                "updated_by": current_user.username
            },
            db=db
        )
        
        return task
        
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to update member status: {str(e)}")

# Background job function for checking past due tasks
def check_past_due_tasks(db: Session):
    """
    Background job to check and update past due tasks.
    This should be called periodically (e.g., every hour).
    
    @param db: Database session for querying and updating tasks
    @return: Number of tasks that were updated to PASTDUE status
    
    Process:
    1. Find all tasks past their due date but not marked as PASTDUE
    2. Recalculate status for each task
    3. Update database and notify affected users via WebSocket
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
            
            for task in updated_tasks:
                db.refresh(task)
                        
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

# Task Notes CRUD Endpoints

@router.post("/{task_id}/notes", response_model=TaskNote, status_code=status.HTTP_201_CREATED)
async def create_task_note(
    task_id: int,
    note_data: TaskNoteCreate,
    current_user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> TaskNote:
    """
    Create a new note for a task. Only task members can create notes.
    """
    # Check if task exists
    task = db.query(TaskModel).filter(TaskModel.id == task_id).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )
    
    # Check if user is a member of the task
    task_member = db.query(TaskMemberModel).filter(
        and_(
            TaskMemberModel.task_id == task_id,
            TaskMemberModel.user_id == current_user.id
        )
    ).first()
    
    if not task_member:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only task members can create notes"
        )
    
    # Create the note
    note = TaskNoteModel(
        task_id=task_id,
        user_id=current_user.id,
        text=note_data.text
    )
    
    db.add(note)
    db.commit()
    db.refresh(note)
    
    return note

@router.get("/{task_id}/notes", response_model=List[TaskNote])
async def get_task_notes(
    task_id: int,
    current_user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> List[TaskNote]:
    """
    Get all notes for a task. Only task members can view notes.
    """
    # Check if task exists
    task = db.query(TaskModel).filter(TaskModel.id == task_id).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )
    
    # Check if user is a member of the task
    task_member = db.query(TaskMemberModel).filter(
        and_(
            TaskMemberModel.task_id == task_id,
            TaskMemberModel.user_id == current_user.id
        )
    ).first()
    
    if not task_member:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only task members can view notes"
        )
    
    # Get all notes for the task
    notes = db.query(TaskNoteModel).filter(
        TaskNoteModel.task_id == task_id
    ).order_by(TaskNoteModel.created_at.desc()).all()
    
    return notes

@router.put("/{task_id}/notes", response_model=TaskNote)
async def update_task_note(
    task_id: int,
    note_data: TaskNoteUpdate,
    current_user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> TaskNote:
    """
    Update the current user's note for a task. Creates a new note if none exists.
    """
    # Check if task exists
    task = db.query(TaskModel).filter(TaskModel.id == task_id).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )
    
    # Check if user is a member of the task
    task_member = db.query(TaskMemberModel).filter(
        and_(
            TaskMemberModel.task_id == task_id,
            TaskMemberModel.user_id == current_user.id
        )
    ).first()
    
    if not task_member:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only task members can update notes"
        )
    
    # Find the user's existing note for this task
    note = db.query(TaskNoteModel).filter(
        and_(
            TaskNoteModel.task_id == task_id,
            TaskNoteModel.user_id == current_user.id
        )
    ).first()
    
    if note:
        # Update existing note
        if note_data.text is not None:
            note.text = note_data.text
        db.commit()
        db.refresh(note)
    else:
        # Create new note if none exists
        note = TaskNoteModel(
            task_id=task_id,
            user_id=current_user.id,
            text=note_data.text or ""
        )
        db.add(note)
        db.commit()
        db.refresh(note)
    
    return note

@router.delete("/{task_id}/notes", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task_note(
    task_id: int,
    current_user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> None:
    """
    Delete the current user's note for a task.
    """
    # Check if task exists
    task = db.query(TaskModel).filter(TaskModel.id == task_id).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )
    
    # Check if user is a member of the task
    task_member = db.query(TaskMemberModel).filter(
        and_(
            TaskMemberModel.task_id == task_id,
            TaskMemberModel.user_id == current_user.id
        )
    ).first()
    
    if not task_member:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only task members can delete notes"
        )
    
    # Find the user's note for this task
    note = db.query(TaskNoteModel).filter(
        and_(
            TaskNoteModel.task_id == task_id,
            TaskNoteModel.user_id == current_user.id
        )
    ).first()
    
    if not note:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No note found for this task"
        )
    
    # Delete the note
    db.delete(note)
    db.commit()
