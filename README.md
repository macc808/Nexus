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
`/profiles/<username>/` on that same URL for a profile. Sign in or register on
Django at `http://127.0.0.1:8000/login/` or
`http://127.0.0.1:8000/register/`; the React app uses that Django session.
Vite proxies `/api` requests to Django during development.

The current MVP supports editable profile details, friend requests, following,
status/photo/video/link posts, likes, comments, reposts, and a feed of your own
posts and those from friends and followed accounts, plus recommended posts.
Photos and profile avatars can be uploaded (up to 10 MB each) and are stored
under Django's local `media/` directory. Video posts still use a URL; group
posts are not implemented yet.
