import React, { useState, useEffect, useCallback } from 'react';
import { Task, taskService, CreateTaskData } from '../services/taskService';
import TaskCard from '../components/TaskCard';
import { useWebSocket } from '../contexts/WebSocketContext';
import './TaskBoard.css';

type ViewMode = 'member' | 'task';

const TaskBoard: React.FC = () => {
  const [viewMode, setViewMode] = useState<ViewMode>('member');
  const [tasksByStatus, setTasksByStatus] = useState<{[key: string]: Task[]}>({});
  const [tasksByMemberStatus, setTasksByMemberStatus] = useState<{[key: string]: Task[]}>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  
  // WebSocket integration
  const { isConnected, on, off } = useWebSocket();
  
  // Simplified form state - no member management
  // Add this new state near the other useState declarations (around line 16)
  const [memberEmailsInput, setMemberEmailsInput] = useState('');

  // Update the newTask initialization to remove member_emails from direct input
  const [newTask, setNewTask] = useState<CreateTaskData>({
    title: '',
    description: '',
    start_time: '',
    end_time: '',
    member_emails: []
  });

  // WebSocket event handlers
  const handleTaskUpdate = useCallback((data: any) => {
    const { update_type, task_id, data: taskData } = data;
    
    switch (update_type) {
      case 'created':
        // Refresh data to get the new task
        fetchData();
        break;
        
      case 'updated':
        // Update existing task in both views
        updateTaskInState(taskData);
        break;
        
      case 'deleted':
        // Remove task from both views
        removeTaskFromState(task_id);
        break;
        
      case 'member_status_changed':
        // Refresh data to reflect status changes
        fetchData();
        break;
        
      default:
        console.log('Unknown task update type:', update_type);
    }
  }, []);

  const updateTaskInState = (updatedTask: Task) => {
    // Update in task status view
    setTasksByStatus(prev => {
      const newState = { ...prev };
      Object.keys(newState).forEach(status => {
        newState[status] = newState[status].map(task => 
          task.id === updatedTask.id ? updatedTask : task
        );
      });
      return newState;
    });

    // Update in member status view
    setTasksByMemberStatus(prev => {
      const newState = { ...prev };
      Object.keys(newState).forEach(status => {
        newState[status] = newState[status].map(task => 
          task.id === updatedTask.id ? updatedTask : task
        );
      });
      return newState;
    });
  };

  const removeTaskFromState = (taskId: number) => {
    // Remove from task status view
    setTasksByStatus(prev => {
      const newState = { ...prev };
      Object.keys(newState).forEach(status => {
        newState[status] = newState[status].filter(task => task.id !== taskId);
      });
      return newState;
    });

    // Remove from member status view
    setTasksByMemberStatus(prev => {
      const newState = { ...prev };
      Object.keys(newState).forEach(status => {
        newState[status] = newState[status].filter(task => task.id !== taskId);
      });
      return newState;
    });
  };

  // Set up WebSocket listeners
  useEffect(() => {
    if (isConnected) {
      on('task_update', handleTaskUpdate);
      
      return () => {
        off('task_update', handleTaskUpdate);
      };
    }
  }, [isConnected, handleTaskUpdate, on, off]);

  useEffect(() => {
    fetchData();
  }, [viewMode]);

  const fetchData = async () => {
    try {
      setLoading(true);
      setError(null);
      
      if (viewMode === 'member') {
        const memberTasks = await taskService.getAllTasksByMemberStatus();
        setTasksByMemberStatus(memberTasks);
      } else {
        const allTasks = await taskService.getAllTasksByStatus();
        setTasksByStatus(allTasks);
      }
    } catch (err) {
      setError(`Failed to load ${viewMode} tasks`);
      console.error(`Error fetching ${viewMode} tasks:`, err);
    } finally {
      setLoading(false);
    }
  };

  const handleCreateTask = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    
    try {
      if (!newTask.title.trim()) {
        setFormError('Title is required');
        return;
      }
      
      await taskService.createTask(newTask);
      
      // Reset form and close it
      setNewTask({
        title: '',
        description: '',
        start_time: '',
        end_time: '',
        member_emails: []
      });
      setShowCreateForm(false);
      
      // Note: We don't need to call fetchData() here anymore
      // The WebSocket will handle the live update when the task is created
    } catch (err: any) {
      setFormError(err.message || 'Failed to create task');
      console.error('Error creating task:', err);
    }
  };

  const handleDeleteTask = async (taskId: number) => {
    try {
      await taskService.deleteTask(taskId);
      // Note: WebSocket will handle the live update
    } catch (err) {
      console.error('Error deleting task:', err);
      alert('Failed to delete task');
    }
  };

  const handleMemberStatusUpdate = async (taskId: number, status: string) => {
    try {
      await taskService.updateMemberStatus(taskId, status);
      // Note: WebSocket will handle the live update
    } catch (err) {
      console.error('Error updating member status:', err);
      alert('Failed to update member status');
    }
  };

  const getColumnTitle = (status: string, mode: ViewMode) => {
    if (mode === 'member') {
      switch (status) {
        case 'incomplete': return 'Not Started';
        case 'inprogress': return 'In Progress';
        case 'completed': return 'Completed';
        default: return status;
      }
    } else {
      switch (status) {
        case 'todo': return 'To Do';
        case 'inprogress': return 'In Progress';
        case 'end': return 'Completed';
        case 'pastdue': return 'Past Due';
        default: return status;
      }
    }
  };

  const getStatusColumns = (mode: ViewMode) => {
    return mode === 'member' 
      ? ['incomplete', 'inprogress', 'completed']
      : ['todo', 'inprogress', 'end', 'pastdue'];
  };

  const getCurrentTasks = (status: string) => {
    if (viewMode === 'member') {
      return tasksByMemberStatus[status] || [];
    } else {
      return tasksByStatus[status] || [];
    }
  };

  const handleTaskEdit = async (taskId: number, updateData: any) => {
    try {
      await taskService.updateTask(taskId, updateData);
      // Note: WebSocket will handle the live update
    } catch (error) {
      console.error('Error updating task:', error);
      setError('Failed to update task');
    }
  };

  if (loading) {
    return <div className="loading">Loading tasks...</div>;
  }

  if (error) {
    return <div className="error">{error}</div>;
  }

  // Add connection status indicator to the render
  return (
    <div className="task-board">
      <div className="task-board-header">
        <h1>Task Board</h1>
        
        {/* Connection status indicator */}
        <div className={`connection-status ${isConnected ? 'connected' : 'disconnected'}`}>
          <span className="status-dot"></span>
          {isConnected ? 'Live Updates Active' : 'Connecting...'}
        </div>

        {/* View toggle */}
        <div className="view-toggle">
          <button 
            className={viewMode === 'member' ? 'active' : ''}
            onClick={() => setViewMode('member')}
          >
            Member View
          </button>
          <button 
            className={viewMode === 'task' ? 'active' : ''}
            onClick={() => setViewMode('task')}
          >
            Task View
          </button>
        </div>

        {/* Create task button */}
        <button 
          className="create-task-btn"
          onClick={() => setShowCreateForm(true)}
        >
          + Create Task
        </button>
      </div>
      
      <div className="view-description">
        {viewMode === 'member' ? (
          <p>Showing tasks where you are a member, organized by your completion status</p>
        ) : (
          <p>Showing all tasks organized by overall task status</p>
        )}
      </div>
      
      {showCreateForm && (
        <div className="create-task-form-container">
          <form className="create-task-form" onSubmit={handleCreateTask}>
            <h2>Create New Task</h2>
            {formError && <div className="form-error">{formError}</div>}
            
            <div className="form-group">
              <label htmlFor="title">Title *</label>
              <input
                type="text"
                id="title"
                value={newTask.title}
                onChange={(e) => setNewTask({...newTask, title: e.target.value})}
                required
              />
            </div>
            
            <div className="form-group">
              <label htmlFor="description">Description</label>
              <textarea
                id="description"
                value={newTask.description}
                onChange={(e) => setNewTask({...newTask, description: e.target.value})}
                rows={3}
              />
            </div>
            
            <div className="form-row">
              <div className="form-group">
                <label htmlFor="start_time">Start Date</label>
                <input
                  type="datetime-local"
                  id="start_time"
                  value={newTask.start_time}
                  onChange={(e) => setNewTask({...newTask, start_time: e.target.value})}
                />
              </div>
              
              <div className="form-group">
                <label htmlFor="end_time">End Date</label>
                <input
                  type="datetime-local"
                  id="end_time"
                  value={newTask.end_time}
                  onChange={(e) => setNewTask({...newTask, end_time: e.target.value})}
                />
              </div>
            </div>
            
            <div className="form-group">
              <label htmlFor="member_emails">Member Emails</label>
              <input
                type="text"
                id="member_emails"
                placeholder="Enter email addresses separated by commas (e.g., user1@example.com, user2@example.com)"
                value={memberEmailsInput}
                onChange={(e) => setMemberEmailsInput(e.target.value)}
                onBlur={() => {
                  // Parse emails when user finishes typing (loses focus)
                  const emails = memberEmailsInput.split(',').map(email => email.trim()).filter(email => email);
                  setNewTask({...newTask, member_emails: emails});
                }}
              />
              <small className="form-help-text">Separate multiple email addresses with commas</small>
            </div>
            
            <div className="form-actions">
              <button type="submit" className="submit-button">Create Task</button>
              <button 
                type="button" 
                className="cancel-button"
                onClick={() => setShowCreateForm(false)}
              >
                Cancel
              </button>
            </div>
          </form>
        </div>
      )}
      
      <div className="kanban-board">
        {getStatusColumns(viewMode).map(status => (
          <div key={status} className="kanban-column">
            <div className="column-header">
              <h3>{getColumnTitle(status, viewMode)}</h3>
              <span className="task-count">
                {getCurrentTasks(status).length}
              </span>
            </div>
            <div className="column-content">
              {getCurrentTasks(status).map(task => (
                <TaskCard 
                  key={task.id} 
                  task={task} 
                  onDelete={handleDeleteTask}
                  onMemberStatusUpdate={viewMode === 'member' ? handleMemberStatusUpdate : undefined}
                  onTaskUpdate={viewMode === 'task' ? handleTaskEdit : undefined}
                  viewMode={viewMode}
                />
              ))}
              {getCurrentTasks(status).length === 0 && (
                <div className="empty-column">No tasks</div>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

export default TaskBoard;