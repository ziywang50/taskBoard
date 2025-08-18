// These interfaces EXACTLY match your backend schemas
interface LoginRequest {
  email: string;
  password: string;
}

interface RegisterRequest {
  username: string;
  email: string;
  password: string;
  is_admin: boolean;  // Fixed: was "role", now "is_admin" boolean
}

interface AuthResponse {
  access_token: string;
  token_type: string;
}

const API_BASE_URL = 'http://localhost:8001';

interface User {
  id: number;
  username: string;
  email: string;
  is_admin: boolean;
  created_at: string;
}

class AuthService {
  private currentUser: User | null = null;

  async login(credentials: LoginRequest): Promise<AuthResponse> {
    // Fix: Send JSON instead of FormData
    const response = await fetch(`${API_BASE_URL}/auth/login`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',  // Important: JSON content type
      },
      // Fix the login method - change 'username' to 'email'
      body: JSON.stringify({
        email: credentials.email,  // Changed from 'username' to 'email'
        password: credentials.password
      })
    });

    if (!response.ok) {
      let errorMessage = 'Login failed';
      try {
        const errorData = await response.json();
        console.error('Backend error response:', errorData);
        
        if (errorData.detail) {
          // Handle array of errors
          if (Array.isArray(errorData.detail)) {
            errorMessage = errorData.detail.map((err: any) => err.msg || err).join(', ');
          } else {
            errorMessage = errorData.detail;
          }
        } else if (errorData.message) {
          errorMessage = errorData.message;
        } else {
          errorMessage = `HTTP ${response.status}: ${response.statusText}`;
        }
      } catch (parseError) {
        console.error('Failed to parse error response:', parseError);
        errorMessage = `HTTP ${response.status}: ${response.statusText}`;
      }
      
      throw new Error(errorMessage);
    }

    const data: AuthResponse = await response.json();
    localStorage.setItem('access_token', data.access_token);
    return data;
  }

  async register(userData: RegisterRequest): Promise<AuthResponse> {
    const response = await fetch(`${API_BASE_URL}/auth/register`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify(userData)
    });

    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || 'Registration failed');
    }

    const data: AuthResponse = await response.json();
    localStorage.setItem('access_token', data.access_token);
    return data;
  }

  async getCurrentUser(): Promise<User> {
    if (this.currentUser) {
      return this.currentUser;
    }

    const response = await fetch(`${API_BASE_URL}/auth/me`, {
      method: 'GET',
      headers: {
        'Authorization': `Bearer ${localStorage.getItem('access_token')}`,
        'Content-Type': 'application/json'
      }
    });

    if (!response.ok) {
      throw new Error('Failed to get current user');
    }

    this.currentUser = await response.json();
    
    // Add null check to ensure we return User type
    if (!this.currentUser) {
      throw new Error('Invalid user data received');
    }
    
    return this.currentUser;
  }

  getCurrentUserId(): number | null {
    return this.currentUser?.id || null;
  }

  logout(): void {
    localStorage.removeItem('access_token');
    this.currentUser = null; // Clear cached user data
  }
}

export const authService = new AuthService();
export const getCurrentUserId = () => authService.getCurrentUserId();
export type { LoginRequest, RegisterRequest, AuthResponse, User };