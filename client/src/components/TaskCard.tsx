import React from 'react';
import { Task } from '../services/taskService';

interface TaskCardProps {
  task: Task;
}

const TaskCard: React.FC<TaskCardProps> = ({ task }) => {
  const formatDate = (dateString: string) => {
    return new Date(dateString).toLocaleDateString();
  };

  return (
    <div className="task-card">
      <div className="task-header">
        <h4 className="task-title">{task.title}</h4>
      </div>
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
      <div className="task-footer">
        <small className="task-date">
          Created: {formatDate(task.created_at)}
        </small>
      </div>
    </div>
  );
};

export default TaskCard;