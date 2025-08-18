import React from 'react';
import { Task, TaskMember } from '../services/taskService';

interface MemberTaskCardProps {
  task: Task;
  currentUserId: number;
  onStatusUpdate: (taskId: number, newStatus: string) => void;
}

const MemberTaskCard: React.FC<MemberTaskCardProps> = ({ 
  task, 
  currentUserId, 
  onStatusUpdate 
}) => {
  const myMembership = task.members?.find(m => m.user_id === currentUserId);
  const isTeamLeader = myMembership?.role === 'team_leader';

  const handleStatusChange = (newStatus: string) => {
    onStatusUpdate(task.id, newStatus);
  };

  return (
    <div className="member-task-card">
      <div className="task-header">
        <h4 className="task-title">{task.title}</h4>
        <div className="role-badge">
          {isTeamLeader ? '👑 Leader' : '👤 Member'}
        </div>
      </div>
      
      {task.description && (
        <p className="task-description">{task.description}</p>
      )}
      
      <div className="member-status-controls">
        <label>My Status:</label>
        <select 
          value={myMembership?.status || 'incomplete'}
          onChange={(e) => handleStatusChange(e.target.value)}
          className="status-select"
        >
          <option value="incomplete">Not Started</option>
          <option value="inprogress">In Progress</option>
          <option value="completed">Completed</option>
        </select>
      </div>
      
      <div className="task-details">
        {task.end_time && (
          <div className="task-date">
            <strong>Due:</strong> {new Date(task.end_time).toLocaleDateString()}
          </div>
        )}
        <div className="team-progress">
          <strong>Team Progress:</strong> 
          {task.members?.filter(m => m.status === 'completed').length || 0}/
          {task.members?.length || 0} completed
        </div>
      </div>
    </div>
  );
};

export default MemberTaskCard;