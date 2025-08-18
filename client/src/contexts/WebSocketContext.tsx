import React, { createContext, useContext, useEffect, useState, ReactNode } from 'react';
import { websocketService } from '../services/websocketService';
import { useAuth } from './AuthContext';

interface WebSocketContextType {
  isConnected: boolean;
  connect: () => Promise<void>;
  disconnect: () => void;
  on: (eventType: string, callback: (data: any) => void) => void;
  off: (eventType: string, callback: (data: any) => void) => void;
  send: (data: any) => void;
}

const WebSocketContext = createContext<WebSocketContextType | undefined>(undefined);

interface WebSocketProviderProps {
  children: ReactNode;
}

export const WebSocketProvider: React.FC<WebSocketProviderProps> = ({ children }) => {
  const [isConnected, setIsConnected] = useState(false);
  const { isAuthenticated, user } = useAuth();

  useEffect(() => {
    if (isAuthenticated && user) {
      // Connect when user is authenticated
      connect();
    } else {
      // Disconnect when user is not authenticated
      disconnect();
    }

    return () => {
      disconnect();
    };
  }, [isAuthenticated, user]);

  const connect = async () => {
  try {
    // Don't set isConnected to true immediately
    await websocketService.connect();
    
    // Listen for connection status - this should set isConnected to true
    websocketService.on('connection_established', (data) => {
      console.log('WebSocket connection established:', data);
      setIsConnected(true);
    });
    
    // Also listen for connection close events
    websocketService.on('connection_closed', () => {
      setIsConnected(false);
    });
    
  } catch (error) {
    console.error('Failed to connect WebSocket:', error);
    setIsConnected(false);
  }
};

  const disconnect = () => {
    websocketService.disconnect();
    setIsConnected(false);
  };

  const on = (eventType: string, callback: (data: any) => void) => {
    websocketService.on(eventType, callback);
  };

  const off = (eventType: string, callback: (data: any) => void) => {
    websocketService.off(eventType, callback);
  };

  const send = (data: any) => {
    websocketService.send(data);
  };

  const value: WebSocketContextType = {
    isConnected,
    connect,
    disconnect,
    on,
    off,
    send
  };

  return (
    <WebSocketContext.Provider value={value}>
      {children}
    </WebSocketContext.Provider>
  );
};

export const useWebSocket = (): WebSocketContextType => {
  const context = useContext(WebSocketContext);
  if (!context) {
    throw new Error('useWebSocket must be used within a WebSocketProvider');
  }
  return context;
};