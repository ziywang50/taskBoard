import React, { useState, useEffect } from 'react';
import { Task, taskService } from '../services/taskService';

type ViewMode = 'member' | 'task';

interface TaskCardProps {
  task: Task;
  onDelete: (taskId: number) => Promise<void>;
  onMemberStatusUpdate?: (taskId: number, status: string) => Promise<void>;
  onTaskUpdate?: (taskId: number, updateData: any) => Promise<void>;
  viewMode: ViewMode;
}

const TaskCard: React.FC<TaskCardProps> = ({ 
  task, 
  onDelete, 
  onMemberStatusUpdate, 
  onTaskUpdate,
  viewMode 
}) => {
  const [showEditForm, setShowEditForm] = useState(false);
  const [canEdit, setCanEdit] = useState(false);
  const [checkingPermissions, setCheckingPermissions] = useState(true);
  const [editData, setEditData] = useState({
    title: task.title,
    description: task.description || '',
    start_time: task.start_time ? new Date(task.start_time).toISOString().slice(0, 16) : '',
    end_time: task.end_time ? new Date(task.end_time).toISOString().slice(0, 16) : ''
  });

  // Add permission check when component mounts
  useEffect(() => {
    const checkPermissions = async () => {
      if (viewMode === 'task' && onTaskUpdate) {
        try {
          const result = await taskService.canEditTask(task.id);
          setCanEdit(result.can_edit);
        } catch (error) {
          console.error('Failed to check edit permissions:', error);
          setCanEdit(false);
        }
      }
      setCheckingPermissions(false);
    };

    checkPermissions();
  }, [task.id, viewMode, onTaskUpdate]);

  const formatDate = (dateString: string) => {
    return new Date(dateString).toLocaleDateString();
  };

  const handleDelete = async (e: React.MouseEvent) => {
    e.stopPropagation();
    if (window.confirm(`Are you sure you want to delete "${task.title}"?`)) {
      await onDelete(task.id);
    }
  };

  const handleMemberStatusChange = async (newStatus: string) => {
    if (onMemberStatusUpdate) {
      await onMemberStatusUpdate(task.id, newStatus);
    }
  };

  const handleEditSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (onTaskUpdate) {
      const updateData = {
        title: editData.title,
        description: editData.description,
        start_time: editData.start_time ? new Date(editData.start_time).toISOString() : null,
        end_time: editData.end_time ? new Date(editData.end_time).toISOString() : null
      };
      await onTaskUpdate(task.id, updateData);
      setShowEditForm(false);
    }
  };

  const getCurrentMemberStatus = () => {
    // Find current user's member status from task.members
    const currentMember = task.members?.find(member => 
      member.user
    );
    return currentMember?.status || 'incomplete';
  };

  const renderMemberStatusButtons = () => {
    const currentStatus = getCurrentMemberStatus();
    const statuses = [
      { value: 'incomplete', label: 'Not Started' },
      { value: 'inprogress', label: 'In Progress' },
      { value: 'completed', label: 'Completed' }
    ];

    return (
      <div className="status-buttons">
        <label className="status-label">My Status:</label>
        <div className="button-group">
          {statuses.map(status => (
            <button
              key={status.value}
              className={`status-btn ${currentStatus === status.value ? 'active' : ''}`}
              onClick={() => handleMemberStatusChange(status.value)}
            >
              {status.label}
            </button>
          ))}
        </div>
      </div>
    );
  };

  const renderEditForm = () => (
    <div className="edit-form">
      <form onSubmit={handleEditSubmit}>
        <div className="form-group">
          <label>Title:</label>
          <input
            type="text"
            value={editData.title}
            onChange={(e) => setEditData({...editData, title: e.target.value})}
            required
          />
        </div>
        <div className="form-group">
          <label>Description:</label>
          <textarea
            value={editData.description}
            onChange={(e) => setEditData({...editData, description: e.target.value})}
            rows={3}
          />
        </div>
        <div className="form-row">
          <div className="form-group">
            <label>Start Date:</label>
            <input
              type="datetime-local"
              value={editData.start_time}
              onChange={(e) => setEditData({...editData, start_time: e.target.value})}
            />
          </div>
          <div className="form-group">
            <label>End Date:</label>
            <input
              type="datetime-local"
              value={editData.end_time}
              onChange={(e) => setEditData({...editData, end_time: e.target.value})}
            />
          </div>
        </div>
        <div className="form-actions">
          <button type="submit" className="save-button">Save</button>
          <button type="button" className="cancel-button" onClick={() => setShowEditForm(false)}>Cancel</button>
        </div>
      </form>
    </div>
  );

  return (
    <div className="task-card">
      <div className="task-header">
        <h4 className="task-title">{task.title}</h4>
        <div className="task-actions">
          {/* Updated edit button with permission check */}
          {viewMode === 'task' && onTaskUpdate && canEdit && !checkingPermissions && (
            <button 
              className="edit-button" 
              onClick={() => setShowEditForm(!showEditForm)}
              aria-label="Edit task (Team Leader/Admin)"
              title="Edit Task (Team Leader/Admin only)"
            >
              ✏️
            </button>
          )}
          <button 
            className="delete-button" 
            onClick={handleDelete}
            aria-label="Delete task"
          >
            ×
          </button>
        </div>
      </div>
      
      {showEditForm ? renderEditForm() : (
        <>
          {task.description && (
            <p className="task-description">{task.description}</p>
          )}
          <div className="task-details">
            {task.start_time && (
              <div className="task-date">
                <strong>Start:</strong> {formatDate(task.start_time)}
              </div>
            )}
            {task.end_time && (
              <div className="task-date">
                <strong>Due:</strong> {formatDate(task.end_time)}
              </div>
            )}
            {task.members && task.members.length > 0 && (
              <div className="task-members">
                <strong>Members:</strong> {task.members.length}
              </div>
            )}
          </div>
          
          {/* Only show member status buttons in member view */}
          {viewMode === 'member' && onMemberStatusUpdate && renderMemberStatusButtons()}
          
          <div className="task-footer">
            <small className="task-date">
              Created: {formatDate(task.created_at)}
            </small>
          </div>
        </>
      )}
    </div>
  );
};

export default TaskCard;