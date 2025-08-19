# Task Board

> **Note:** This branch includes an optional drag and drop function for moving tasks between status columns in member view.

A simple task management app where teams can create tasks, track progress, and leave notes.

## What it does

- Create tasks with deadlines
- Add team members to tasks
- Two views: see tasks by status or by your personal progress
- Add notes to tasks
- Real-time updates when things change

## Tech stuff

**Frontend:** React + TypeScript  
**Backend:** FastAPI + Python  
**Database:** PostgreSQL  
**Real-time:** WebSockets

## Running it

### Backend
```bash
cd server
pip install -r requirements.txt
docker-compose build
docker-compose up -d
```

### Frontend
```bash
cd client
npm install
npm start
```

The frontend will be available at: **http://localhost:3000**

### Database
PostgreSQL will be automatically set up through Docker Compose.

## Features

- **Member View**: See tasks where you're a member, organized by your completion status
- **Task View**: See all tasks organized by overall task status  
- **Notes**: Add personal notes to any task
- **Live Updates**: Changes appear instantly for all users
- **User Auth**: Login/register system

That's it! Pretty straightforward task management.