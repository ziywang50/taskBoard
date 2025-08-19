import React, { useState, useEffect, useCallback } from 'react';
import { Task, taskService, CreateTaskData } from '../services/taskService';
import TaskCard from '../components/TaskCard';
import { useWebSocket } from '../contexts/WebSocketContext';
import {
  DndContext,
  closestCenter,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
  DragEndEvent,
  useDroppable,
  useDraggable, // Add this import
} from '@dnd-kit/core';
import {
  arrayMove,
  SortableContext,
  sortableKeyboardCoordinates,
  verticalListSortingStrategy,
} from '@dnd-kit/sortable';
import {
  useSortable,
} from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';
import './TaskBoard.css';

type ViewMode = 'member' | 'task';

// Draggable Task Card Component
interface DraggableTaskCardProps {
  task: Task;
  onDelete: (taskId: number) => Promise<void>;
  onMemberStatusUpdate?: (taskId: number, status: string) => Promise<void>;
  onTaskUpdate?: (taskId: number, updateData: any) => Promise<void>;
  viewMode: ViewMode;
}

const DraggableTaskCard: React.FC<DraggableTaskCardProps> = (props) => {
  const {
    attributes,
    listeners,
    setNodeRef,
    transform,
    isDragging,
  } = useDraggable({ id: props.task.id });

  const style = {
    transform: transform ? `translate3d(${transform.x}px, ${transform.y}px, 0)` : undefined,
    opacity: isDragging ? 0.5 : 1,
  };

  return (
    <div
      ref={setNodeRef}
      style={style}
      {...attributes}
      className={`draggable-task ${isDragging ? 'dragging' : ''}`}
    >
      {/* Dedicated drag handle */}
      <div 
        {...listeners}
        className="drag-handle"
        title="Drag to move task"
      >
        ⋮⋮
      </div>
      <TaskCard {...props} />
    </div>
  );
};

// Droppable Column Component
interface DroppableColumnProps {
  status: string;
  title: string;
  tasks: Task[];
  onDelete: (taskId: number) => Promise<void>;
  onMemberStatusUpdate?: (taskId: number, status: string) => Promise<void>;
  onTaskUpdate?: (taskId: number, updateData: any) => Promise<void>;
  viewMode: ViewMode;
}

// Add status-to-ID mapping constants at the top
const STATUS_TO_DROP_ID = {
  'incomplete': 1000,
  'inprogress': 1001, 
  'completed': 1002,
  'todo': 2000,
  'end': 2001,
  'pastDue': 2002
};

const DROP_ID_TO_STATUS = {
  1000: 'incomplete',
  1001: 'inprogress',
  1002: 'completed', 
  2000: 'todo',
  2001: 'end',
  2002: 'pastDue'
};

const DroppableColumn: React.FC<DroppableColumnProps> = ({
  status,
  title,
  tasks,
  onDelete,
  onMemberStatusUpdate,
  onTaskUpdate,
  viewMode,
}) => {
  const { setNodeRef } = useDroppable({
    id: STATUS_TO_DROP_ID[status as keyof typeof STATUS_TO_DROP_ID], // Use static number ID
  });

  return (
    <div className="kanban-column">
      <div className="column-header">
        <h3>{title}</h3>
        <span className="task-count">{tasks.length}</span>
      </div>
      <SortableContext items={tasks.map(task => task.id)} strategy={verticalListSortingStrategy}>
        <div ref={setNodeRef} className="column-content">
          {tasks.map(task => (
            <DraggableTaskCard
              key={task.id}
              task={task}
              onDelete={onDelete}
              onMemberStatusUpdate={onMemberStatusUpdate}
              onTaskUpdate={onTaskUpdate}
              viewMode={viewMode}
            />
          ))}
          {tasks.length === 0 && (
            <div className="empty-column">No tasks</div>
          )}
        </div>
      </SortableContext>
    </div>
  );
};

const TaskBoard: React.FC = () => {
  const [viewMode, setViewMode] = useState<ViewMode>('member');
  const [tasksByStatus, setTasksByStatus] = useState<{[key: string]: Task[]}>({});
  const [tasksByMemberStatus, setTasksByMemberStatus] = useState<{[key: string]: Task[]}>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [memberEmailsInput, setMemberEmailsInput] = useState('');
  const [newTask, setNewTask] = useState<CreateTaskData>({
    title: '',
    description: '',
    start_time: '',
    end_time: '',
    member_emails: []
  });

  // WebSocket integration
  const { isConnected, on, off } = useWebSocket();

  // Drag and drop sensors
  const sensors = useSensors(
    useSensor(PointerSensor),
    useSensor(KeyboardSensor, {
      coordinateGetter: sortableKeyboardCoordinates,
    })
  );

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

  const handleDragEnd = async (event: DragEndEvent) => {
    const { active, over } = event;

    if (!over || viewMode !== 'member') {
      return;
    }

    const taskId = active.id as number;
    const sourceStatus = findTaskStatus(taskId);
    
    const targetStatus = DROP_ID_TO_STATUS[over.id as keyof typeof DROP_ID_TO_STATUS];

    if (sourceStatus !== targetStatus) {
      try {
        await handleMemberStatusUpdate(taskId, targetStatus);
      } catch (error) {
        console.error('Error updating member status via drag-and-drop:', error);
      }
    }
  };

  // Helper function to find which status column a task belongs to
  const findTaskStatus = (taskId: number): string => {
    for (const [status, tasks] of Object.entries(tasksByMemberStatus)) {
      if (tasks.some(task => task.id === taskId)) {
        return status;
      }
    }
    return 'incomplete';
  };

  const handleDeleteTask = async (taskId: number) => {
    try {
      await taskService.deleteTask(taskId);
    } catch (err) {
      console.error('Error deleting task:', err);
      alert('Failed to delete task');
    }
  };

  const handleMemberStatusUpdate = async (taskId: number, status: string) => {
    try {
      await taskService.updateMemberStatus(taskId, status);
    } catch (err) {
      console.error('Error updating member status:', err);
      alert('Failed to update member status');
    }
  };

  const handleTaskEdit = async (taskId: number, updateData: any) => {
    try {
      await taskService.updateTask(taskId, updateData);
    } catch (err) {
      console.error('Error updating task:', err);
      alert('Failed to update task');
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
        case 'pastDue': return 'Past Due';
        default: return status;
      }
    }
  };

  const getStatusColumns = (mode: ViewMode) => {
    return mode === 'member' 
      ? ['incomplete', 'inprogress', 'completed']
      : ['todo', 'inprogress', 'end', 'pastDue'];
  };

  const getCurrentTasks = (status: string) => {
    if (viewMode === 'member') {
      return tasksByMemberStatus[status] || [];
    } else {
      return tasksByStatus[status] || [];
    }
  };

  if (loading) {
    return <div className="loading">Loading tasks...</div>;
  }

  if (error) {
    return <div className="error">{error}</div>;
  }

  return (
    <DndContext
      sensors={sensors}
      collisionDetection={closestCenter}
      onDragEnd={handleDragEnd}
    >
      <div className="task-board">
        <div className="task-board-header">
          <h1>Task Board</h1>
          
          <div className={`connection-status ${isConnected ? 'connected' : 'disconnected'}`}>
            <span className="status-dot"></span>
            {isConnected ? 'Live Updates Active' : 'Connecting...'}
          </div>

          <div className="view-toggle">
            <button 
              className={`toggle-btn ${viewMode === 'member' ? 'active' : ''}`}
              onClick={() => setViewMode('member')}
            >
              My Tasks
            </button>
            <button 
              className={`toggle-btn ${viewMode === 'task' ? 'active' : ''}`}
              onClick={() => setViewMode('task')}
            >
              All Tasks
            </button>
          </div>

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
            <DroppableColumn
              key={status}
              status={status}
              title={getColumnTitle(status, viewMode)}
              tasks={getCurrentTasks(status)}
              onDelete={handleDeleteTask}
              onMemberStatusUpdate={viewMode === 'member' ? handleMemberStatusUpdate : undefined}
              onTaskUpdate={viewMode === 'task' ? handleTaskEdit : undefined}
              viewMode={viewMode}
            />
          ))}
        </div>
      </div>
    </DndContext>
  );
};

export default TaskBoard;
