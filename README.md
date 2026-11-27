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
On Render, build the frontend before `collectstatic`; Django serves the built
React app at `/` and its client-side routes, while WhiteNoise serves its assets.

The current MVP supports editable profile details, friend requests, following,
titled text/photo posts with author editing and deletion, likes, comments,
reposts, and a home page showing the two newest posts from you, your friends,
and accounts you follow, alongside recommendations. The post composer requires
a title, supports optional body text, and accepts an image upload. Post photos
and profile avatars are limited to 10 MB and stored under
Django's local `media/` directory. Communities support joining, member roles,
moderation, and member-only posts. Chats support direct and group conversations,
starting either chat type by searching and selecting users by `@username`, file
attachments up to 25 MB, message history, and live WebSocket updates. Group info
lets members rename a chat, upload a group photo, mute chat indicators, view
shared-content counts and members, add people, or leave the group. Direct chat
info shows the other person's profile and shared-content counts, and supports
muting; their name opens their profile.
Private chat files are stored separately and served only to conversation
participants. Messages can be edited, unsent for everyone, hidden for yourself,
replied to, forwarded, and reacted to. The chat GIF picker searches GIPHY; its
key can be saved encrypted for the current Windows user. GIF search terms are
sent to GIPHY. Unread messages highlight their conversation
instead of creating notification entries. The in-memory channel layer is for
local development; use a shared channel layer such as Redis when deploying
multiple application workers.

Recommendations are currently popularity-based, not personalized by machine
learning: the API selects up to ten non-community posts from authors who are
not the viewer, an accepted friend, or an account the viewer follows. It ranks
them by like count, then comment count, then newest first. The separate latest
posts section shows at most two newest posts from the viewer, their friends,
and followed accounts.

On Windows, save your GIPHY API key once using the interactive command.
In PowerShell:

```powershell
.\venv\Scripts\python.exe manage.py configure_giphy_key
```

In Git Bash:

```bash
python.exe manage.py configure_giphy_key
```

The key is encrypted with Windows DPAPI and stored in the ignored
`.secrets/giphy_api_key.dpapi` file. Django decrypts it automatically when
started by the same Windows user. Alternatively, `GIPHY_API_KEY` can be set as
an environment variable, which takes precedence over the encrypted file.

The REST API uses Django REST framework with session authentication. New
notification, review, and administration endpoints use DRF views and
serializers. Notifications are available at `/notifications/`, reviews can be
added to posts and communities, and staff moderators can use `/admin-tools/`
or Django's `/admin/` site. Apply database migrations after installing the
requirements:

```powershell
.\venv\Scripts\python.exe manage.py migrate
.\venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\venv\Scripts\python.exe manage.py test apps.users apps.profiles apps.posts apps.groups apps.chat apps.notifications apps.reviews
```

Run the frontend checks from `frontend` with `npm.cmd run lint` and
`npm.cmd run build`.
