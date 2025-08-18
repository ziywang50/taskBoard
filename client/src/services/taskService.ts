// Task interfaces matching backend schemas
export interface Task {
  id: number;
  title: string;
  description?: string;
  status: 'todo' | 'inprogress' | 'end' | 'pastDue';
  start_time?: string;
  end_time?: string;
  created_at: string;
  members?: TaskMember[];
  notes?: TaskNote[];
}

export interface TaskMember {
  task_id: number;
  user_id: number;
  role: 'member' | 'team_leader';
  status: 'incomplete' | 'inprogress' | 'completed';
  user: {
    id: number;
    username: string;
    email: string;
  };
}

export interface TaskNote {
  id: number;
  task_id: number;
  user_id: number;
  text: string;
  created_at: string;
  user: {
    id: number;
    username: string;
    email: string;
  };
}

class TaskService {
  private baseURL = 'http://localhost:8001';

  private getAuthHeaders() {
    const token = localStorage.getItem('access_token');
    return {
      'Content-Type': 'application/json',
      'Authorization': token ? `Bearer ${token}` : '',
    };
  }

  async getMyTasks(): Promise<Task[]> {
    const response = await fetch(`${this.baseURL}/tasks/my-tasks`, {
      method: 'GET',
      headers: this.getAuthHeaders(),
    });

    if (!response.ok) {
      throw new Error('Failed to fetch tasks');
    }

    return response.json();
  }
}

export const taskService = new TaskService();