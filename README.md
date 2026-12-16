# Nexora AI — Your Intelligent AI Workspace

A general-purpose AI workspace powered by Google Gemini, built with React and FastAPI, and deployed on AWS.

## Live Demo

https://nexoraai.is-pro.dev

## Overview

Nexora AI is a web-based AI assistant for general knowledge and Cloud & DevOps questions. It includes user authentication, conversation history, automatic knowledge retrieval, and evidence-grounded responses.

## Features

- General-purpose AI assistant
- Cloud & DevOps assistance
- Google Gemini integration
- User registration and login
- Conversation history
- Automatic knowledge retrieval
- Evidence-grounded responses with source information when available
- Responsive React interface
- Docker-based deployment
- AWS EC2 hosting with HTTPS

## Technology Stack

- Frontend: React 19, Vite
- Backend: Python, FastAPI
- AI: Google Gemini
- Retrieval: FAISS
- Database: SQLite, SQLAlchemy
- Authentication: JWT, Argon2
- Deployment: Docker, Docker Compose
- Cloud: AWS EC2
- Web server: Nginx

## Architecture

```text
User
 |
 v
React Frontend
 |
Nginx Proxy
 |
 v
FastAPI Backend
 |          |
 v          v
Gemini    FAISS Retrieval
 |          |
 +----+-----+
      |
      v
  AI Response
```

## Run Locally

### Prerequisites

- Python 3.13
- Node.js 22 or later
- npm

### Backend

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Configure your own `backend/.env` using `.env.example` before starting the backend.

### Frontend

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

## AWS Deployment

Configure the production environment variables and AWS server, then run:

```bash
docker compose -f docker-compose.aws.yml up -d --build
```

Configure the domain, HTTPS certificate, and AWS security group before exposing the application publicly.

## Security

- API keys and secrets are stored in environment variables.
- `.env` files are excluded from Git.
- User passwords are hashed.
- Authentication uses JWT.
- HTTPS is enabled on the live deployment.

Never commit API keys, passwords, private keys, or production databases.

## Project Status

The live deployment has been tested with General AI and Cloud & DevOps questions using Google Gemini.

## Author

Developed as a full-stack AI and cloud deployment project demonstrating AI integration, backend development, frontend development, semantic retrieval, Docker, and AWS deployment.

**Live Demo:** https://nexoraai.is-pro.dev
