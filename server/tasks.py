# ... existing code ...

# Helper function to calculate task status based on member statuses
def calculate_task_status(task: TaskModel, db: Session) -> TaskStatus:
    """
    Calculate task status based on member statuses:
    - COMPLETED: All members are COMPLETE
    - INPROGRESS: At least one member is INPROGRESS or COMPLETE
    - TODO: All members are INCOMPLETE
    - PASTDUE: Past due date and still in TODO or INPROGRESS
    """
    from datetime import datetime
    
    # Get all member statuses
    member_statuses = [member.status for member in task.members]
    
    if not member_statuses:
        return TaskStatus.TODO
    
    # Check if all members are complete
    if all(status == MemberStatus.COMPLETE for status in member_statuses):
        return TaskStatus.COMPLETED
    
    # Check if at least one member is in progress or complete
    if any(status in [MemberStatus.INPROGRESS, MemberStatus.COMPLETE] for status in member_statuses):
        calculated_status = TaskStatus.INPROGRESS
    else:
        calculated_status = TaskStatus.TODO
    
    # Check for past due
    if task.end_time and datetime.now() > task.end_time:
        if calculated_status in [TaskStatus.TODO, TaskStatus.INPROGRESS]:
            return TaskStatus.PASTDUE
    
    return calculated_status

# New endpoint for updating member status
@router.put("/tasks/{task_id}/member-status", response_model=Task)
async def update_member_status(
    task_id: int,
    status_data: TaskMemberStatusUpdate,
    db: Session = Depends(get_db),
    current_user: UserModel = Depends(get_current_user),
    redis_client: Redis = Depends(get_redis)
):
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
        
        await redis_client.set(f"task:{task.id}", json.dumps(task_dict), ex=3600)
        
        # Publish update to all task members
        affected_user_ids = [m.user_id for m in task.members]
        for user_id in affected_user_ids:
            await redis_client.publish(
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
                
                # Update cache
                redis_client.set(f"task:{task.id}", json.dumps(task_dict), ex=3600)
                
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

# Remove the old update_task_status endpoint
# (The entire function from lines 356-458 should be deleted)

# ... existing code ...