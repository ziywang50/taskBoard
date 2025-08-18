import React, { useState, useEffect } from 'react';
import { Task, taskService } from '../services/taskService';
import TaskCard from '../components/TaskCard';
import './TaskBoard.css';

const TaskBoard: React.FC = () => {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchTasks();
  }, []);

  const fetchTasks = async () => {
    try {
      setLoading(true);
      const fetchedTasks = await taskService.getMyTasks();
      setTasks(fetchedTasks);
      setError(null);
    } catch (err) {
      setError('Failed to load tasks');
      console.error('Error fetching tasks:', err);
    } finally {
      setLoading(false);
    }
  };

  const getTasksByStatus = (status: string) => {
    return tasks.filter(task => task.status === status);
  };

  const getColumnTitle = (status: string) => {
    switch (status) {
      case 'todo': return 'To Do';
      case 'inprogress': return 'In Progress';
      case 'end': return 'Completed';
      case 'pastdue': return 'Past Due';
      default: return status;
    }
  };

  if (loading) {
    return <div className="loading">Loading tasks...</div>;
  }

  if (error) {
    return <div className="error">{error}</div>;
  }

  return (
    <div className="task-board">
      <div className="board-header">
        <h1>My Tasks Dashboard</h1>
      </div>
      
      <div className="kanban-board">
        {['todo', 'inprogress', 'end', 'pastdue'].map(status => (
          <div key={status} className="kanban-column">
            <div className="column-header">
              <h3>{getColumnTitle(status)}</h3>
              <span className="task-count">
                {getTasksByStatus(status).length}
              </span>
            </div>
            <div className="column-content">
              {getTasksByStatus(status).map(task => (
                <TaskCard key={task.id} task={task} />
              ))}
              {getTasksByStatus(status).length === 0 && (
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