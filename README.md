# Nexus

Nexus is a social network MVP built with Django and React.

## Run locally

Start Django from the repository root:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe manage.py migrate
.\venv\Scripts\python.exe manage.py runserver
```

In a second terminal, start the React development server:

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Open the Vite URL printed in the terminal for the React news feed. Visit
`/profiles/<username>/` on that same URL for a profile. Communities are at
`/communities/`, and chats are at `/chats/`. Sign in or register on
Django at `http://127.0.0.1:8000/login/` or
`http://127.0.0.1:8000/register/`; the React app uses that Django session.
Vite proxies `/api` and WebSocket `/ws` requests to Django during development.

The current MVP supports editable profile details, friend requests, following,
titled text/photo posts, likes, comments, reposts, and a feed of your own posts
and those from friends and followed accounts, plus recommended posts. The post
composer requires a title, supports optional body text, and accepts an image
upload. Post photos and profile avatars are limited to 10 MB and stored under
Django's local `media/` directory. Communities support joining, member roles,
moderation, and member-only posts. Chats support direct and group conversations,
file attachments up to 25 MB, message history, and live WebSocket updates.
Private chat files are stored separately and served only to conversation
participants. The in-memory channel layer is for local development; use a
shared channel layer such as Redis when deploying multiple application workers.
