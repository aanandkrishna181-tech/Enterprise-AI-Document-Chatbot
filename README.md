# Nexora AI — Your Intelligent AI Workspace

**A general-purpose AI workspace for intelligent conversations, knowledge retrieval, and Cloud & DevOps assistance.**

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Nexora%20AI-8055dc?style=for-the-badge)](https://nexoraai.is-pro.dev)
[![GitHub](https://img.shields.io/badge/GitHub-Repository-181717?style=for-the-badge&logo=github)](https://github.com/aanandkrishna181-tech/Enterprise-AI-Document-Chatbot)
[![AWS](https://img.shields.io/badge/Deployed%20on-AWS-FF9900?style=for-the-badge&logo=amazonaws)](https://aws.amazon.com/)

## Overview

Nexora AI is a full-stack AI workspace built using React, FastAPI, and Google Gemini. It provides a conversational interface for general knowledge and Cloud & DevOps topics, with user authentication, persistent conversation history, and automatic knowledge retrieval.

The application is containerized with Docker and deployed on AWS EC2 with HTTPS.

## Key Features

- **General AI:** Ask questions across a wide range of topics.
- **Cloud & DevOps Assistance:** Get help understanding AWS, Docker, Kubernetes, Linux, and DevOps concepts.
- **Google Gemini Integration:** Generate AI-powered responses.
- **User Authentication:** Registration, login, and JWT-based authentication.
- **Conversation History:** Save and revisit previous conversations.
- **Automatic Knowledge Retrieval:** Retrieve relevant information from the shared indexed knowledge base.
- **Evidence-Grounded Responses:** Provide source information when relevant evidence is available.
- **Responsive Interface:** Modern React-based user experience.
- **Production Deployment:** Docker, Nginx, AWS EC2, and HTTPS.

## Live Application

**Try Nexora AI:** https://nexoraai.is-pro.dev

## Technology Stack

| Category | Technologies |
|---|---|
| Frontend | React 19, Vite |
| Backend | Python, FastAPI |
| AI Integration | Google Gemini |
| Semantic Retrieval | FAISS |
| Database | SQLite, SQLAlchemy |
| Authentication | JWT, Argon2 |
| Deployment | Docker, Docker Compose |
| Cloud Infrastructure | AWS EC2 |
| Web Server | Nginx |
| Version Control | Git, GitHub |

## System Architecture

```text
                 USER
                   |
                   v
             React Frontend
                   |
                   v
               Nginx
                   |
                   v
             FastAPI Backend
                   |
          +--------+---------+
          |                  |
          v                  v
      Gemini API       FAISS Retrieval
          |                  |
          +--------+---------+
                   |
                   v
            AI Response
                   |
                   v
             React UI
```

## Running Locally

### Prerequisites

- Python 3.13
- Node.js 22 or later
- npm
- Google Gemini API key

### 1. Clone the repository

```bash
git clone https://github.com/aanandkrishna181-tech/Enterprise-AI-Document-Chatbot.git
cd Enterprise-AI-Document-Chatbot
```

### 2. Configure the backend

Create your backend environment file using the provided example:

```bash
cd backend
```

Configure your own `.env` with the required environment variables, including your Gemini API key.

Install dependencies:

```bash
pip install -r requirements.txt
```

Start the backend:

```bash
uvicorn app.main:app --reload --port 8000
```

### 3. Start the frontend

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the local Vite URL shown in your terminal.

## AWS Deployment

Nexora AI is deployed on AWS EC2 using Docker Compose.

Production deployment command:

```bash
docker compose -f docker-compose.aws.yml up -d --build
```

Production infrastructure includes:

- AWS EC2 hosting
- Docker containerization
- Nginx reverse proxy
- HTTPS with Let's Encrypt
- Environment-based configuration

Configure your production environment variables, domain, SSL certificate, and AWS security group before deployment.

## Security

- API keys and secrets are managed through environment variables.
- Environment files are excluded from Git.
- Passwords are securely hashed.
- JWT-based authentication protects user sessions.
- HTTPS secures production traffic.

**Never commit API keys, passwords, private keys, or production databases.**

## Project Status

Nexora AI is deployed and available through its live demo.

The production application has been tested with General AI and Cloud & DevOps questions using Google Gemini.

## Author

Developed as a full-stack AI and Cloud/DevOps project, demonstrating:

- AI integration and prompt engineering
- REST API development
- Frontend and backend integration
- Semantic search and knowledge retrieval
- Authentication and database management
- Docker-based deployment
- AWS cloud hosting and HTTPS configuration

**Live Demo:** https://nexoraai.is-pro.dev

**GitHub Repository:** https://github.com/aanandkrishna181-tech/Enterprise-AI-Document-Chatbot