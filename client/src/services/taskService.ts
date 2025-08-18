// Task interfaces matching backend schemas
export interface Task {
  id: number;
  title: string;
  description?: string;
  status: 'todo' | 'inprogress' | 'end' | 'pastDue';
  start_time: string;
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

// New interface for task creation
export interface CreateTaskData {
  title: string;
  description?: string;
  start_time: string;
  end_time?: string;
  member_emails: string[];
}

// New interfaces for task note operations
export interface CreateTaskNoteData {
  text: string;
}

export interface UpdateTaskNoteData {
  text?: string;
}

const API_BASE_URL = 'http://localhost:8001';

class TaskService {

  private getAuthHeaders() {
    const token = localStorage.getItem('access_token');
    return {
      'Content-Type': 'application/json',
      'Authorization': token ? `Bearer ${token}` : '',
    };
  }

  async getMyTasks(): Promise<Task[]> {
    const response = await fetch(`${API_BASE_URL}/tasks/my-tasks`, {
      method: 'GET',
      headers: this.getAuthHeaders(),
    });

    if (!response.ok) {
      throw new Error('Failed to fetch tasks');
    }

    return response.json();
  }

  async createTask(taskData: CreateTaskData): Promise<Task> {
    const response = await fetch(`${API_BASE_URL}/tasks/create`, {
      method: 'POST',
      headers: this.getAuthHeaders(),
      body: JSON.stringify(taskData),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(errorData.detail || 'Failed to create task');
    }

    return response.json();
  }

  async deleteTask(taskId: number): Promise<void> {
    const response = await fetch(`${API_BASE_URL}/tasks/delete/${taskId}`, {
      method: 'DELETE',
      headers: this.getAuthHeaders(),
    });

    if (!response.ok) {
      throw new Error('Failed to delete task');
    }
  }

  async updateMemberStatus(taskId: number, status: string): Promise<void> {
    const response = await fetch(`${API_BASE_URL}/tasks/${taskId}/member-status`, {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${localStorage.getItem('access_token')}`
      },
      body: JSON.stringify({ status })
    });

    if (!response.ok) {
      throw new Error('Failed to update member status');
    }
  }

  async getTasksByStatus(taskStatus: 'todo' | 'inprogress' | 'end' | 'pastDue'): Promise<Task[]> {
    const response = await fetch(`${API_BASE_URL}/tasks/by-status/${taskStatus}`, {
      method: 'GET',
      headers: this.getAuthHeaders(),
    });

    if (!response.ok) {
      throw new Error('Failed to fetch tasks by status');
    }

    return response.json();
  }

  async getTasksByMemberStatus(memberStatus: 'incomplete' | 'inprogress' | 'completed'): Promise<Task[]> {
    const response = await fetch(`${API_BASE_URL}/tasks/by-my-status/${memberStatus}`, {
      method: 'GET',
      headers: this.getAuthHeaders(),
    });

    if (!response.ok) {
      throw new Error('Failed to fetch tasks by member status');
    }

    return response.json();
  }

  async getAllTasksByStatus(): Promise<{[key: string]: Task[]}> {
    const statuses = ['todo', 'inprogress', 'end', 'pastDue'] as const;
    const results: {[key: string]: Task[]} = {};
    
    await Promise.all(
      statuses.map(async (status) => {
        try {
          results[status] = await this.getTasksByStatus(status);
        } catch (error) {
          console.error(`Failed to fetch tasks for status ${status}:`, error);
          results[status] = [];
        }
      })
    );
    
    return results;
  }

  async getAllTasksByMemberStatus(): Promise<{[key: string]: Task[]}> {
    const statuses = ['incomplete', 'inprogress', 'completed'] as const;
    const results: {[key: string]: Task[]} = {};
    
    await Promise.all(
      statuses.map(async (status) => {
        try {
          results[status] = await this.getTasksByMemberStatus(status);
        } catch (error) {
          console.error(`Failed to fetch tasks for member status ${status}:`, error);
          results[status] = [];
        }
      })
    );
    
    return results;
  }

  // Add method to update task status (for team leaders/admins)
  async updateTaskStatus(taskId: number, status: 'todo' | 'inprogress' | 'end' | 'pastDue'): Promise<void> {
    const response = await fetch(`${API_BASE_URL}/tasks/update/${taskId}`, {
      method: 'PUT',
      headers: this.getAuthHeaders(),
      body: JSON.stringify({ status })
    });

    if (!response.ok) {
      throw new Error('Failed to update task status');
    }
  }

  async updateTask(taskId: number, updateData: {
    title?: string;
    description?: string;
    start_time?: string | null;
    end_time?: string | null;
    member_emails?: string[];
  }): Promise<Task> {
    const response = await fetch(`${API_BASE_URL}/tasks/update/${taskId}`, {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${localStorage.getItem('access_token')}`
      },
      body: JSON.stringify(updateData)
    });

    if (!response.ok) {
      throw new Error('Failed to update task');
    }

    return response.json();
  }

  // Task Note CRUD operations
  async createTaskNote(taskId: number, noteData: CreateTaskNoteData): Promise<TaskNote> {
    const response = await fetch(`${API_BASE_URL}/tasks/${taskId}/notes`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${localStorage.getItem('access_token')}`
      },
      body: JSON.stringify(noteData)
    });

    if (!response.ok) {
      throw new Error('Failed to create task note');
    }

    return response.json();
  }

  async getTaskNotes(taskId: number): Promise<TaskNote[]> {
    const response = await fetch(`${API_BASE_URL}/tasks/${taskId}/notes`, {
      method: 'GET',
      headers: this.getAuthHeaders(),
    });

    if (!response.ok) {
      throw new Error('Failed to fetch task notes');
    }

    return response.json();
  }

  async updateTaskNote(taskId: number, noteData: UpdateTaskNoteData): Promise<TaskNote> {
    console.log('Updating note for task:', taskId, 'with data:', noteData);
    
    const response = await fetch(`${API_BASE_URL}/tasks/${taskId}/notes`, {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${localStorage.getItem('access_token')}`
      },
      body: JSON.stringify(noteData)
    });

    console.log('Update response status:', response.status);
    console.log('Update response ok:', response.ok);

    if (!response.ok) {
      const errorText = await response.text();
      console.error('Update failed with response:', errorText);
      throw new Error(`Failed to update task note: ${response.status} - ${errorText}`);
    }

    const result = await response.json();
    console.log('Update successful, result:', result);
    return result;
  }

  async deleteTaskNote(taskId: number): Promise<void> {
    const response = await fetch(`${API_BASE_URL}/tasks/${taskId}/notes`, {
      method: 'DELETE',
      headers: this.getAuthHeaders(),
    });

    if (!response.ok) {
      throw new Error('Failed to delete task note');
    }
  }

  // Add the canEditTask method here
  async canEditTask(taskId: number): Promise<{can_edit: boolean, reason: string}> {
    const response = await fetch(`${API_BASE_URL}/tasks/can-edit/${taskId}`, {
      method: 'GET',
      headers: this.getAuthHeaders(),
    });

    if (!response.ok) {
      throw new Error('Failed to check edit permissions');
    }

    return response.json();
  }
}

export const taskService = new TaskService();
export const getTasks = () => taskService.getMyTasks();
