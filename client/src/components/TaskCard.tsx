import React, { useState, useEffect } from 'react';
import { Task, taskService, TaskNote, CreateTaskNoteData, UpdateTaskNoteData } from '../services/taskService';
import { authService } from '../services/authService';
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
  const [isExpanded, setIsExpanded] = useState(false);
  const [showEditForm, setShowEditForm] = useState(false);
  const [canEdit, setCanEdit] = useState(false);
  const [checkingPermissions, setCheckingPermissions] = useState(true);
  
  // Note management state
  const [notes, setNotes] = useState<TaskNote[]>([]);
  const [noteText, setNoteText] = useState('');
  const [editingNote, setEditingNote] = useState(false);
  const [loadingNotes, setLoadingNotes] = useState(false);
  const [currentUserId, setCurrentUserId] = useState<number>(0);
  
  const [editData, setEditData] = useState({
    title: task.title,
    description: task.description || '',
    start_time: task.start_time ? new Date(task.start_time).toISOString().slice(0, 16) : '',
    end_time: task.end_time ? new Date(task.end_time).toISOString().slice(0, 16) : ''
  });

  // Get current user ID when component mounts
  useEffect(() => {
    const fetchUserId = async () => {
      try {
        const user = await authService.getCurrentUser();
        setCurrentUserId(user.id);
      } catch (error) {
        console.error('Failed to get current user:', error);
        setCurrentUserId(0);
      }
    };
    fetchUserId();
  }, []);

  // Load notes when expanded
  useEffect(() => {
    if (isExpanded) {
      loadNotes();
    }
  }, [isExpanded]);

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

  const loadNotes = async () => {
    try {
      setLoadingNotes(true);
      const taskNotes = await taskService.getTaskNotes(task.id);
      setNotes(taskNotes);
      
      // Set current user's note if exists
      const userNote = taskNotes.find(note => note.user_id === currentUserId);
      if (userNote) {
        setNoteText(userNote.text);
      }
    } catch (error) {
      console.error('Failed to load notes:', error);
    } finally {
      setLoadingNotes(false);
    }
  };

  const handleSaveNote = async () => {
    if (!noteText.trim()) return;
    
    try {
      const userNote = notes.find(note => note.user_id === currentUserId);
      
      let updatedNote: TaskNote;
      if (userNote) {
        // Update existing note
        updatedNote = await taskService.updateTaskNote(task.id, { text: noteText });
      } else {
        // Create new note
        updatedNote = await taskService.createTaskNote(task.id, { text: noteText });
      }
      
      // Update the notes array with the new/updated note
      if (userNote) {
        // Update existing note in the array
        setNotes(prevNotes => 
          prevNotes.map(note => 
            note.user_id === currentUserId ? updatedNote : note
          )
        );
      } else {
        // Add new note to the array
        setNotes(prevNotes => [...prevNotes, updatedNote]);
      }
      
      setEditingNote(false);
    } catch (error) {
      console.error('Failed to save note:', error);
    }
  };

  const handleDeleteNote = async () => {
    if (!window.confirm('Are you sure you want to delete your note?')) return;
    
    try {
      await taskService.deleteTaskNote(task.id);
      
      // Remove the user's note from the local state immediately
      setNotes(prevNotes => prevNotes.filter(note => note.user_id !== currentUserId));
      
      // Clear the note text and exit editing mode
      setNoteText('');
      setEditingNote(false);
      
      // Don't need to call loadNotes() since we're updating the state directly
    } catch (error) {
      console.error('Failed to delete note:', error);
      alert('Failed to delete note');
    }
  };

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
    const currentMember = task.members?.find(member => member.user);
    console.log(currentMember?.status || 'incomplete');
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

  const renderNotesSection = () => {
    const userNote = notes.find(note => note.user_id === currentUserId);
    
    return (
      <div className="notes-section">
        <h5>My Notes</h5>
        {loadingNotes ? (
          <p>Loading notes...</p>
        ) : (
          <div>
            {editingNote ? (
              <div className="note-editor">
                <textarea
                  value={noteText}
                  onChange={(e) => setNoteText(e.target.value)}
                  placeholder="Add your note..."
                  rows={3}
                  className="note-textarea"
                />
                <div className="note-actions">
                  <button onClick={handleSaveNote} className="save-note-btn">
                    Save Note
                  </button>
                  <button onClick={() => setEditingNote(false)} className="cancel-note-btn">
                    Cancel
                  </button>
                  {userNote && (
                    <button onClick={handleDeleteNote} className="delete-note-btn">
                      Delete
                    </button>
                  )}
                </div>
              </div>
            ) : (
              <div className="note-display">
                {userNote ? (
                  <div>
                    <p className="note-text">{userNote.text}</p>
                    <button onClick={() => {
                      setNoteText(userNote.text);
                      setEditingNote(true);
                    }} className="edit-note-btn">
                      Edit Note
                    </button>
                  </div>
                ) : (
                  <button onClick={() => setEditingNote(true)} className="add-note-btn">
                    + Add Note
                  </button>
                )}
              </div>
            )}
          </div>
        )}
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
    <div className={`task-card ${isExpanded ? 'expanded' : 'collapsed'}`}>
      {/* Collapsed view - only title and ID */}
      <div 
        className="task-header clickable" 
        onClick={() => setIsExpanded(!isExpanded)}
      >
        <div className="task-summary">
          <h4 className="task-title">#{task.id} - {task.title}</h4>
          <span className="expand-icon">{isExpanded ? '▼' : '▶'}</span>
        </div>
        <div className="task-actions" onClick={(e) => e.stopPropagation()}>
          <button 
            className="delete-button" 
            onClick={handleDelete}
            aria-label="Delete task"
          >
            ×
          </button>
        </div>
      </div>
      
      {/* Expanded view - full details */}
      {isExpanded && (
        <div className="task-content">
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
              
              {/* Task actions */}
              <div className="task-actions-expanded">
                {viewMode === 'task' && onTaskUpdate && canEdit && !checkingPermissions && (
                  <button 
                    className="edit-button" 
                    onClick={() => setShowEditForm(!showEditForm)}
                    title="Edit Task (Team Leader/Admin only)"
                  >
                    ✏️ Edit Task
                  </button>
                )}
              </div>
              
              {/* Member status buttons in member view */}
              {viewMode === 'member' && onMemberStatusUpdate && renderMemberStatusButtons()}
              
              {/* Notes section */}
              {renderNotesSection()}
              
              <div className="task-footer">
                <small className="task-date">
                  Created: {formatDate(task.created_at)}
                </small>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
};

export default TaskCard;
