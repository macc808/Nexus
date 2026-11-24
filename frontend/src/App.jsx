import { useEffect, useRef, useState } from 'react'
import './App.css'

const djangoOrigin = `${window.location.protocol}//${window.location.hostname}:8000`
const djangoLoginUrl = `${djangoOrigin}/login/`
const djangoRegisterUrl = `${djangoOrigin}/register/`

function getUsernameFromPath() {
  const match = window.location.pathname.match(/^\/profiles\/([^/]+)\/?$/)
  return match ? decodeURIComponent(match[1]) : ''
}

function getCsrfToken() {
  const cookie = document.cookie
    .split('; ')
    .find((item) => item.startsWith('csrftoken='))

  return cookie ? decodeURIComponent(cookie.split('=').slice(1).join('=')) : ''
}

function formatDate(value) {
  return new Date(value).toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  })
}

async function apiRequest(path, options = {}) {
  const headers = { ...options.headers }
  if (options.method && options.method !== 'GET') {
    headers['X-CSRFToken'] = getCsrfToken()
  }
  if (
    options.body &&
    !(options.body instanceof FormData) &&
    !headers['Content-Type']
  ) {
    headers['Content-Type'] = 'application/json'
  }

  const response = await fetch(path, {
    ...options,
    headers,
    credentials: 'same-origin',
  })
  const contentType = response.headers.get('content-type') || ''
  const data = contentType.includes('application/json')
    ? await response.json()
    : { error: `The server returned an unexpected response (${response.status}).` }
  if (!response.ok) {
    const formErrors = data.errors
      ? Object.values(data.errors)
          .flat()
          .map((item) => item.message)
          .join(' ')
      : ''
    throw new Error(formErrors || data.error || 'The request could not be completed.')
  }
  return data
}

function PostCard({ post, isAuthenticated, onRepost, onDelete }) {
  const [currentPost, setCurrentPost] = useState(post)
  const [comments, setComments] = useState(null)
  const [commentText, setCommentText] = useState('')
  const [commentError, setCommentError] = useState('')
  const [working, setWorking] = useState(false)

  async function toggleLike() {
    if (!isAuthenticated) return
    setWorking(true)
    try {
      const method = currentPost.liked_by_viewer ? 'DELETE' : 'POST'
      const result = await apiRequest(`/api/posts/${post.id}/like/`, { method })
      setCurrentPost((current) => ({ ...current, ...result }))
    } catch (actionError) {
      setCommentError(actionError.message)
    } finally {
      setWorking(false)
    }
  }

  async function toggleComments() {
    if (comments !== null) {
      setComments(null)
      return
    }
    try {
      const result = await apiRequest(`/api/posts/${post.id}/comments/`)
      setComments(result.comments)
    } catch (actionError) {
      setCommentError(actionError.message)
    }
  }

  async function submitComment(event) {
    event.preventDefault()
    setCommentError('')
    try {
      const result = await apiRequest(`/api/posts/${post.id}/comments/`, {
        method: 'POST',
        body: JSON.stringify({ text: commentText }),
      })
      setComments((current) => [...(current || []), result.comment])
      setCurrentPost((current) => ({
        ...current,
        comment_count: current.comment_count + 1,
      }))
      setCommentText('')
    } catch (actionError) {
      setCommentError(actionError.message)
    }
  }

  async function repost() {
    setCommentError('')
    try {
      const result = await apiRequest(`/api/posts/${post.id}/repost/`, {
        method: 'POST',
        body: JSON.stringify({ text: '' }),
      })
      onRepost?.(result.post)
      setCommentError('Reposted to your feed.')
    } catch (actionError) {
      setCommentError(actionError.message)
    }
  }

  return (
    <article className="post">
      {currentPost.repost_of && (
        <p className="repost-label">{post.author} reposted</p>
      )}
      <div className="post-meta">
        <a href={`/profiles/${encodeURIComponent(post.author)}/`}>
          <strong>{post.author}</strong>
        </a>
        <time dateTime={post.created_at}>{formatDate(post.created_at)}</time>
        {onDelete && (
          <button
            className="text-button"
            type="button"
            onClick={() => onDelete(currentPost.id)}
          >
            Remove
          </button>
        )}
      </div>
      {currentPost.title && <h3 className="post-title">{currentPost.title}</h3>}
      {currentPost.text && <p>{currentPost.text}</p>}
      {currentPost.repost_of && (
        <div className="reposted-post">
          <strong>{currentPost.repost_of.author}</strong>
          {currentPost.repost_of.title && (
            <h4 className="post-title">{currentPost.repost_of.title}</h4>
          )}
          {currentPost.repost_of.text && <p>{currentPost.repost_of.text}</p>}
          {currentPost.repost_of.media_url && (
            <img src={currentPost.repost_of.media_url} alt="Shared post media" />
          )}
          {currentPost.repost_of.link_url && (
            <a href={currentPost.repost_of.link_url} target="_blank" rel="noreferrer">
              {currentPost.repost_of.link_url}
            </a>
          )}
        </div>
      )}
      {!currentPost.repost_of && currentPost.media_url && (
        currentPost.post_type === 'video' ? (
          <video className="post-media" controls src={currentPost.media_url}>
            Your browser does not support video playback.
          </video>
        ) : (
          <img className="post-media" src={currentPost.media_url} alt="Post media" />
        )
      )}
      {!currentPost.repost_of && currentPost.link_url && (
        <a
          className="post-link"
          href={currentPost.link_url}
          target="_blank"
          rel="noreferrer"
        >
          {currentPost.link_url}
        </a>
      )}
      <div className="post-actions">
        <button
          className={currentPost.liked_by_viewer ? 'text-button is-liked' : 'text-button'}
          type="button"
          onClick={toggleLike}
          disabled={working || !isAuthenticated}
        >
          {currentPost.liked_by_viewer ? 'Liked' : 'Like'} · {currentPost.like_count}
        </button>
        <button className="text-button" type="button" onClick={toggleComments}>
          Comments · {currentPost.comment_count}
        </button>
        {isAuthenticated && !currentPost.group && (
          <button className="text-button" type="button" onClick={repost}>
            Repost
          </button>
        )}
      </div>
      {commentError && <p className="inline-notice" role="status">{commentError}</p>}
      {comments !== null && (
        <div className="comments-panel">
          {comments.map((comment) => (
            <div className="comment" key={comment.id}>
              <strong>{comment.author}</strong>
              <p>{comment.text}</p>
            </div>
          ))}
          {isAuthenticated ? (
            <form className="comment-form" onSubmit={submitComment}>
              <input
                aria-label="Write a comment"
                value={commentText}
                onChange={(event) => setCommentText(event.target.value)}
                placeholder="Write a comment..."
                maxLength="2000"
              />
              <button className="button button-primary" disabled={!commentText.trim()}>
                Send
              </button>
            </form>
          ) : (
            <a href={djangoLoginUrl}>Sign in to comment</a>
          )}
        </div>
      )}
    </article>
  )
}

function ProfilePage() {
  const username = getUsernameFromPath()
  const [profileData, setProfileData] = useState(null)
  const [draft, setDraft] = useState(null)
  const [editing, setEditing] = useState(false)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  useEffect(() => {
    if (!username) {
      return
    }

    const controller = new AbortController()

    async function loadProfile() {
      try {
        const data = await apiRequest(
          `/api/profiles/${encodeURIComponent(username)}/`,
          { signal: controller.signal },
        )
        setProfileData(data)
      } catch (loadError) {
        if (loadError.name !== 'AbortError') {
          setError(loadError.message || 'Could not connect to the server.')
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false)
        }
      }
    }

    loadProfile()
    return () => controller.abort()
  }, [username])

  if (!username) {
    return (
      <main className="page-message">
        <p>Open a profile using /profiles/username/.</p>
      </main>
    )
  }

  function startEditing() {
    setDraft({
      bio: profileData.profile.bio,
      avatar_url: profileData.profile.avatar_url,
      cover_url: profileData.profile.cover_url,
      avatar: null,
    })
    setEditing(true)
    setNotice('')
    setError('')
  }

  function updateDraft(event) {
    const { name, value } = event.target
    setDraft((current) => ({ ...current, [name]: value }))
  }

  async function saveProfile(event) {
    event.preventDefault()
    setSaving(true)
    setError('')
    setNotice('')

    try {
      const formData = new FormData()
      formData.append('bio', draft.bio)
      formData.append('avatar_url', draft.avatar_url)
      formData.append('cover_url', draft.cover_url)
      if (draft.avatar) {
        formData.append('avatar', draft.avatar)
      }

      const data = await apiRequest(
        `/api/profiles/${encodeURIComponent(username)}/`,
        {
          method: 'POST',
          body: formData,
        },
      )

      setProfileData(data)
      setEditing(false)
      setNotice('Profile saved.')
    } catch (saveError) {
      setError(saveError.message || 'Could not connect to the server.')
    } finally {
      setSaving(false)
    }
  }

  async function connectionAction(action) {
    setSaving(true)
    setError('')
    setNotice('')
    try {
      const data = await apiRequest(
        `/api/profiles/${encodeURIComponent(username)}/connections/`,
        { method: 'POST', body: JSON.stringify({ action }) },
      )
      setProfileData(data)
      setNotice('Connections updated.')
    } catch (actionError) {
      setError(actionError.message)
    } finally {
      setSaving(false)
    }
  }

  if (loading) {
    return <main className="page-message">Loading profile…</main>
  }

  if (error && !profileData) {
    return (
      <main className="page-message">
        <p role="alert">{error}</p>
        <a href={djangoLoginUrl}>Sign in</a>
      </main>
    )
  }

  const {
    profile,
    posts,
    friends,
    followers,
    following,
    activity,
    is_owner: isOwner,
    viewer_authenticated: isAuthenticated,
    is_following: isFollowing,
    friend_request_status: friendRequestStatus,
    incoming_request: incomingRequest,
  } = profileData
  const initials = profile.username.slice(0, 2).toUpperCase()

  return (
    <main className="profile-page">
      <header className="site-header">
        <a className="site-brand" href="/">
          Nexus
        </a>
        <nav aria-label="Account">
          <a href="/communities/">Communities</a>
          <a href="/chats/">Chats</a>
          {isOwner ? (
            <a href={`${djangoOrigin}/logout/`}>Log out</a>
          ) : (
            <>
              <a href={djangoLoginUrl}>Sign in</a>
              <a className="nav-register" href={djangoRegisterUrl}>
                Create account
              </a>
            </>
          )}
        </nav>
      </header>

      <section className="profile-card" aria-labelledby="profile-name">
        <div className="cover-image">
          {profile.cover_url && <img src={profile.cover_url} alt="" />}
        </div>
        <div className="profile-identity">
          {profile.avatar_url ? (
            <img className="avatar" src={profile.avatar_url} alt="" />
          ) : (
            <div className="avatar avatar-placeholder" aria-hidden="true">
              {initials}
            </div>
          )}
          <div className="identity-copy">
            <h1 id="profile-name">{profile.username}</h1>
            <p>Member since {formatDate(profile.date_joined)}</p>
          </div>
          {isOwner && !editing && (
            <button className="button button-outline" onClick={startEditing}>
              Edit profile
            </button>
          )}
          {!isOwner && isAuthenticated && (
            <div className="connection-actions">
              {incomingRequest ? (
                <>
                  <button
                    className="button button-primary"
                    disabled={saving}
                    onClick={() => connectionAction('accept')}
                  >
                    Accept request
                  </button>
                  <button
                    className="button button-outline"
                    disabled={saving}
                    onClick={() => connectionAction('reject')}
                  >
                    Decline
                  </button>
                </>
              ) : friendRequestStatus === 'accepted' ? (
                <span className="friend-badge">Friends</span>
              ) : friendRequestStatus === 'pending' ? (
                <span className="friend-badge">Request pending</span>
              ) : (
                <button
                  className="button button-primary"
                  disabled={saving}
                  onClick={() => connectionAction('request')}
                >
                  Add friend
                </button>
              )}
              <button
                className="button button-outline"
                disabled={saving}
                onClick={() => connectionAction(isFollowing ? 'unfollow' : 'follow')}
              >
                {isFollowing ? 'Unfollow' : 'Follow'}
              </button>
            </div>
          )}
          {!isOwner && !isAuthenticated && (
            <a className="button button-primary" href={djangoLoginUrl}>
              Sign in to connect
            </a>
          )}
        </div>

        {editing ? (
          <form className="profile-form" onSubmit={saveProfile}>
            <label>
              About
              <textarea
                name="bio"
                rows="4"
                maxLength="500"
                value={draft.bio}
                onChange={updateDraft}
              />
            </label>
            <label>
              Upload profile photo
              <input
                type="file"
                name="avatar"
                accept="image/*"
                onChange={(event) =>
                  setDraft((current) => ({
                    ...current,
                    avatar: event.target.files?.[0] || null,
                  }))
                }
              />
              {draft.avatar && <span>{draft.avatar.name}</span>}
            </label>
            <label>
              Cover image URL
              <input
                type="url"
                name="cover_url"
                value={draft.cover_url}
                onChange={updateDraft}
                placeholder="https://example.com/cover.jpg"
              />
            </label>
            <div className="form-actions">
              <button className="button button-primary" disabled={saving}>
                {saving ? 'Saving…' : 'Save changes'}
              </button>
              <button
                className="button button-outline"
                type="button"
                disabled={saving}
                onClick={() => setEditing(false)}
              >
                Cancel
              </button>
            </div>
          </form>
        ) : (
          <div className="profile-bio">
            <p>{profile.bio || 'This user has not added a bio yet.'}</p>
            {profile.email && <p className="profile-email">{profile.email}</p>}
          </div>
        )}
      </section>

      {error && <p className="notice notice-error" role="alert">{error}</p>}
      {notice && <p className="notice notice-success" role="status">{notice}</p>}

      <div className="profile-columns">
        <aside className="side-column">
          <section className="content-card">
            <h2>Connections</h2>
            <div className="connection-counts">
              <div>
                <strong>{friends.length}</strong>
                <span>Friends</span>
              </div>
              <div>
                <strong>{followers.length}</strong>
                <span>Followers</span>
              </div>
              <div>
                <strong>{following.length}</strong>
                <span>Following</span>
              </div>
            </div>
            <ConnectionList title="Friends" usernames={friends} />
            <ConnectionList title="Followers" usernames={followers} />
            <ConnectionList title="Following" usernames={following} />
          </section>

          <section className="content-card">
            <h2>Activity</h2>
            <p>
              Joined Nexus on {formatDate(activity[0].created_at)}.
            </p>
            <p>
              {posts.length} post{posts.length === 1 ? '' : 's'} published.
            </p>
          </section>
        </aside>

        <section className="content-card post-list">
          <div className="section-heading">
            <h2>Posts</h2>
            <span>{posts.length}</span>
          </div>
          {posts.length ? (
            posts.map((post) => (
              <PostCard
                key={post.id}
                post={post}
                isAuthenticated={isAuthenticated}
              />
            ))
          ) : (
            <p className="empty-state">No posts have been published yet.</p>
          )}
        </section>
      </div>
    </main>
  )
}

function ConnectionList({ title, usernames }) {
  return (
    <div className="connection-list">
      <h3>{title}</h3>
      {usernames.length ? (
        <ul>
          {usernames.map((username) => (
            <li key={username}>
              <a href={`/profiles/${encodeURIComponent(username)}/`}>{username}</a>
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">No {title.toLowerCase()} yet.</p>
      )}
    </div>
  )
}

function FeedPage() {
  const [feed, setFeed] = useState(null)
  const [title, setTitle] = useState('')
  const [text, setText] = useState('')
  const [imageAttachment, setImageAttachment] = useState(null)
  const imageFile = imageAttachment?.file
  const imagePreviewUrl = imageAttachment?.previewUrl
  const imageInputRef = useRef(null)
  const publishingRef = useRef(false)
  const [loading, setLoading] = useState(true)
  const [publishing, setPublishing] = useState(false)
  const [requestWorking, setRequestWorking] = useState('')
  const [composerOpen, setComposerOpen] = useState(false)
  const [error, setError] = useState('')

  async function loadFeed() {
    setLoading(true)
    setError('')
    try {
      setFeed(await apiRequest('/api/posts/'))
    } catch (loadError) {
      setError(loadError.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    let active = true
    apiRequest('/api/posts/')
      .then((data) => {
        if (active) setFeed(data)
      })
      .catch((loadError) => {
        if (active) setError(loadError.message)
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [])

  useEffect(() => () => {
    if (imageAttachment?.previewUrl) {
      URL.revokeObjectURL(imageAttachment.previewUrl)
    }
  }, [imageAttachment])

  async function publishPost(event) {
    event.preventDefault()
    if (publishingRef.current) return
    publishingRef.current = true
    setPublishing(true)
    setError('')
    try {
      const formData = new FormData()
      formData.append('title', title)
      formData.append('text', text)
      if (imageFile) {
        formData.append('image', imageFile)
      }

      const result = await apiRequest('/api/posts/', {
        method: 'POST',
        body: formData,
      })
      setTitle('')
      setText('')
      setImageAttachment(null)
      if (imageInputRef.current) imageInputRef.current.value = ''
      setComposerOpen(false)
      if (feed) {
        setFeed((current) =>
          current
            ? { ...current, posts: [result.post, ...current.posts] }
            : current,
        )
      } else {
        await loadFeed()
      }
    } catch (publishError) {
      setError(publishError.message)
    } finally {
      publishingRef.current = false
      setPublishing(false)
    }
  }

  async function respondToFriendRequest(username, action) {
    setRequestWorking(username)
    setError('')
    try {
      await apiRequest(
        `/api/profiles/${encodeURIComponent(username)}/connections/`,
        { method: 'POST', body: JSON.stringify({ action }) },
      )
      await loadFeed()
    } catch (actionError) {
      setError(actionError.message)
    } finally {
      setRequestWorking('')
    }
  }

  return (
    <main className="profile-page feed-page">
      <header className="site-header">
        <a className="site-brand" href="/">Nexus</a>
        <nav aria-label="Account">
          <a href="/communities/">Communities</a>
          <a href="/chats/">Chats</a>
          {feed?.username ? (
            <>
              <a href={`/profiles/${encodeURIComponent(feed.username)}/`}>
                {feed.username}
              </a>
              <a href={`${djangoOrigin}/logout/`}>Log out</a>
            </>
          ) : (
            <>
              <a href={djangoLoginUrl}>Sign in</a>
              <a className="nav-register" href={djangoRegisterUrl}>Create account</a>
            </>
          )}
        </nav>
      </header>

      <div className="feed-heading">
        <div>
          <h1>News feed</h1>
          <p>Updates from you and your connections.</p>
        </div>
        <div className="feed-controls">
          <button
            className="button button-primary"
            type="button"
            onClick={() => setComposerOpen(true)}
          >
            Add post
          </button>
          <button
            className="button button-outline"
            type="button"
            onClick={loadFeed}
            disabled={loading}
          >
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="notice notice-error" role="alert">
          <p>{error}</p>
          {!feed && <a href={djangoLoginUrl}>Sign in to view your feed</a>}
        </div>
      )}

      {feed && (
        <>
          {feed.friend_requests.length > 0 && (
            <section className="content-card requests-card">
              <h2>Friend requests</h2>
              {feed.friend_requests.map((request) => (
                <div className="friend-request" key={request.username}>
                  <a href={`/profiles/${encodeURIComponent(request.username)}/`}>
                    {request.username}
                  </a>
                  <div>
                    <button
                      className="button button-primary"
                      disabled={requestWorking === request.username}
                      onClick={() => respondToFriendRequest(request.username, 'accept')}
                    >
                      Accept
                    </button>
                    <button
                      className="button button-outline"
                      disabled={requestWorking === request.username}
                      onClick={() => respondToFriendRequest(request.username, 'reject')}
                    >
                      Decline
                    </button>
                  </div>
                </div>
              ))}
            </section>
          )}
          <div className="feed-columns">
          <section className="content-card post-list">
            <div className="section-heading">
              <h2>Recent posts</h2>
              <span>{feed.posts.length}</span>
            </div>
            {loading ? (
              <p className="empty-state">Loading your feed…</p>
            ) : feed.posts.length ? (
              feed.posts.map((post) => (
                <PostCard
                  key={post.id}
                  post={post}
                  isAuthenticated
                  onRepost={(repost) => {
                    setFeed((current) => ({
                      ...current,
                      posts: [repost, ...current.posts],
                    }))
                  }}
                />
              ))
            ) : (
              <p className="empty-state">
                No posts in your feed yet. Follow someone or add friends to see their updates.
              </p>
            )}
          </section>
          </div>
          <section className="content-card recommendation-list">
            <div className="section-heading">
              <h2>Recommended posts</h2>
              <span>{feed.recommendations.length}</span>
            </div>
            {feed.recommendations.length ? (
              feed.recommendations.map((post) => (
                <PostCard
                  key={post.id}
                  post={post}
                  isAuthenticated
                />
              ))
            ) : (
              <p className="empty-state">No recommendations yet.</p>
            )}
          </section>
        </>
      )}

      {composerOpen && (
        <div className="modal-backdrop">
          <section
            className="content-card composer-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="composer-title"
          >
            <div className="modal-heading">
              <h2 id="composer-title">Create a post</h2>
              <button
                className="text-button"
                type="button"
                onClick={() => setComposerOpen(false)}
                aria-label="Close post composer"
              >
                Close
              </button>
            </div>
            <form onSubmit={publishPost}>
              <label className="post-title-field">
                Title <span aria-hidden="true">*</span>
                <input
                  type="text"
                  value={title}
                  onChange={(event) => setTitle(event.target.value)}
                  placeholder="Give your post a title"
                  maxLength="300"
                  required
                />
              </label>
              <label className="post-body-field">
                Body text <span>(optional)</span>
                <textarea
                  rows="6"
                  value={text}
                  onChange={(event) => setText(event.target.value)}
                  placeholder="Share more details with your community..."
                  maxLength="5000"
                />
              </label>
              <div className="image-upload-section">
                <label className="image-upload-button">
                  <svg aria-hidden="true" viewBox="0 0 24 24">
                    <path d="M4 5.5A1.5 1.5 0 0 1 5.5 4h13A1.5 1.5 0 0 1 20 5.5v13a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 18.5v-13ZM6 6v12h12V6H6Zm.9 10.5 3.2-3.8 2.2 2.5 2.1-2.6 2.7 3.9H6.9Zm2.6-6.1a1.2 1.2 0 1 0 0-2.4 1.2 1.2 0 0 0 0 2.4Z" />
                  </svg>
                  <span>{imageFile ? 'Change image' : 'Add image'}</span>
                  <input
                    ref={imageInputRef}
                    className="image-upload-input"
                    type="file"
                    accept="image/*"
                    onChange={(event) => {
                      const file = event.target.files?.[0]
                      setImageAttachment(
                        file
                          ? { file, previewUrl: URL.createObjectURL(file) }
                          : null,
                      )
                    }}
                  />
                </label>
                <span className="image-upload-hint">PNG, JPG, GIF or WEBP · up to 10 MB</span>
              </div>
              {imageFile && (
                <div className="image-preview-card">
                  {imagePreviewUrl && (
                    <img src={imagePreviewUrl} alt="Selected post preview" />
                  )}
                  <div className="image-preview-details">
                    <span title={imageFile.name}>{imageFile.name}</span>
                    <button
                      className="text-button"
                      type="button"
                      onClick={() => {
                        setImageAttachment(null)
                        if (imageInputRef.current) imageInputRef.current.value = ''
                      }}
                    >
                      Remove
                    </button>
                  </div>
                </div>
              )}
              {error && <p className="notice notice-error" role="alert">{error}</p>}
              <div className="form-actions">
                <button className="button button-primary" disabled={publishing}>
                  {publishing ? 'Publishing…' : 'Publish'}
                </button>
                <button
                  className="button button-outline"
                  type="button"
                  disabled={publishing}
                  onClick={() => setComposerOpen(false)}
                >
                  Cancel
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </main>
  )
}

function CommunitiesPage() {
  const pathMatch = window.location.pathname.match(/^\/communities\/([^/]+)\/?$/)
  const slug = pathMatch ? decodeURIComponent(pathMatch[1]) : ''
  const [groups, setGroups] = useState([])
  const [groupData, setGroupData] = useState(null)
  const [posts, setPosts] = useState([])
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [title, setTitle] = useState('')
  const [text, setText] = useState('')
  const [image, setImage] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function loadGroups() {
    const data = await apiRequest('/api/groups/')
    setGroups(data.groups)
  }

  async function loadGroup() {
    const data = await apiRequest(`/api/groups/${encodeURIComponent(slug)}/`)
    setGroupData(data)
    if (data.group.is_member) {
      const postData = await apiRequest(
        `/api/groups/${encodeURIComponent(slug)}/posts/`,
      )
      setPosts(postData.posts)
    } else {
      setPosts([])
    }
  }

  useEffect(() => {
    let active = true
    Promise.all([
      apiRequest('/api/groups/'),
      slug
        ? apiRequest(`/api/groups/${encodeURIComponent(slug)}/`)
        : Promise.resolve(null),
    ])
      .then(async ([groupList, detail]) => {
        if (!active) return
        setGroups(groupList.groups)
        if (detail) {
          setGroupData(detail)
          if (detail.group.is_member) {
            const postData = await apiRequest(
              `/api/groups/${encodeURIComponent(slug)}/posts/`,
            )
            if (active) setPosts(postData.posts)
          }
        }
      })
      .catch((loadError) => {
        if (active) setError(loadError.message)
      })
    return () => {
      active = false
    }
  }, [slug])

  async function createGroup(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const result = await apiRequest('/api/groups/', {
        method: 'POST',
        body: JSON.stringify({ name, description }),
      })
      window.location.href = `/communities/${encodeURIComponent(result.group.slug)}/`
    } catch (actionError) {
      setError(actionError.message)
    } finally {
      setBusy(false)
    }
  }

  async function changeMembership(action, username) {
    setBusy(true)
    setError('')
    try {
      await apiRequest(
        `/api/groups/${encodeURIComponent(slug)}/membership/`,
        { method: 'POST', body: JSON.stringify({ action, username }) },
      )
      await loadGroups()
      await loadGroup()
    } catch (actionError) {
      setError(actionError.message)
    } finally {
      setBusy(false)
    }
  }

  async function publishGroupPost(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const formData = new FormData()
      formData.append('title', title)
      formData.append('text', text)
      if (image) formData.append('image', image)
      const result = await apiRequest(
        `/api/groups/${encodeURIComponent(slug)}/posts/`,
        { method: 'POST', body: formData },
      )
      setPosts((current) => [result.post, ...current])
      setTitle('')
      setText('')
      setImage(null)
      event.target.reset()
    } catch (actionError) {
      setError(actionError.message)
    } finally {
      setBusy(false)
    }
  }

  async function removeGroupPost(postId) {
    setError('')
    try {
      await apiRequest(
        `/api/groups/${encodeURIComponent(slug)}/posts/${postId}/`,
        { method: 'DELETE' },
      )
      setPosts((current) => current.filter((post) => post.id !== postId))
    } catch (actionError) {
      setError(actionError.message)
    }
  }

  async function moderateMember(action, username) {
    await changeMembership(action, username)
  }

  return (
    <main className="profile-page social-page">
      <header className="site-header">
        <a className="site-brand" href="/">Nexus</a>
        <nav aria-label="Account">
          <a href="/communities/">Communities</a>
          <a href="/chats/">Chats</a>
          <a href={djangoOrigin}>News feed</a>
        </nav>
      </header>
      {error && <p className="notice notice-error" role="alert">{error}</p>}

      {!slug ? (
        <div className="social-columns">
          <section className="content-card">
            <h1>Communities</h1>
            <p className="muted">Find people who share your interests.</p>
            {groups.length ? (
              <div className="community-list">
                {groups.map((item) => (
                  <article className="community-card" key={item.id}>
                    <a href={`/communities/${encodeURIComponent(item.slug)}/`}>
                      <h2>{item.name}</h2>
                    </a>
                    <p>{item.description || 'A new Nexus community.'}</p>
                    <span>{item.member_count} members · by {item.owner}</span>
                    <div className="community-actions">
                      {item.is_member ? (
                        <a className="button button-outline" href={`/communities/${encodeURIComponent(item.slug)}/`}>
                          Open community
                        </a>
                      ) : (
                        <button
                          className="button button-primary"
                          type="button"
                          disabled={busy}
                          onClick={async () => {
                            try {
                              await apiRequest(
                                `/api/groups/${encodeURIComponent(item.slug)}/membership/`,
                                { method: 'POST', body: JSON.stringify({ action: 'join' }) },
                              )
                              await loadGroups()
                            } catch (actionError) {
                              setError(actionError.message)
                            }
                          }}
                        >
                          Join
                        </button>
                      )}
                    </div>
                  </article>
                ))}
              </div>
            ) : (
              <p className="empty-state">No communities yet. Start one.</p>
            )}
          </section>
          <section className="content-card">
            <h2>Create a community</h2>
            <form className="social-form" onSubmit={createGroup}>
              <label>
                Community name
                <input
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  maxLength="80"
                  required
                />
              </label>
              <label>
                Description
                <textarea
                  value={description}
                  onChange={(event) => setDescription(event.target.value)}
                  maxLength="1000"
                  rows="4"
                />
              </label>
              <button className="button button-primary" disabled={busy}>
                Create community
              </button>
            </form>
          </section>
        </div>
      ) : groupData ? (
        <div className="social-columns group-detail-layout">
          <section className="content-card group-main">
            <a className="back-link" href="/communities/">← All communities</a>
            <div className="section-heading group-heading">
              <div>
                <h1>{groupData.group.name}</h1>
                <p className="muted">{groupData.group.description}</p>
                <span>{groupData.group.member_count} members · owned by {groupData.group.owner}</span>
              </div>
              {groupData.group.is_member ? (
                groupData.group.owner === groupData.group.viewer_username
                  ? <span className="member-badge">Owner</span>
                  : (
                    <button
                      className="button button-outline"
                      type="button"
                      disabled={busy}
                      onClick={() => changeMembership('leave')}
                    >
                      Leave
                    </button>
                  )
              ) : (
                <button
                  className="button button-primary"
                  type="button"
                  disabled={busy}
                  onClick={() => changeMembership('join')}
                >
                  Join community
                </button>
              )}
            </div>

            {groupData.group.is_member && (
              <>
                <form className="social-form group-post-form" onSubmit={publishGroupPost}>
                  <h2>Share with the community</h2>
                  <label>
                    Title
                    <input
                      value={title}
                      onChange={(event) => setTitle(event.target.value)}
                      maxLength="300"
                      required
                    />
                  </label>
                  <label>
                    Body text
                    <textarea
                      value={text}
                      onChange={(event) => setText(event.target.value)}
                      rows="4"
                      maxLength="5000"
                    />
                  </label>
                  <label>
                    Add a photo
                    <input
                      type="file"
                      accept="image/*"
                      onChange={(event) => setImage(event.target.files?.[0] || null)}
                    />
                  </label>
                  <button className="button button-primary" disabled={busy}>
                    Publish
                  </button>
                </form>
                <div className="section-heading">
                  <h2>Community posts</h2>
                  <span>{posts.length}</span>
                </div>
                {posts.length ? posts.map((post) => (
                  <PostCard
                    key={post.id}
                    post={post}
                    isAuthenticated
                    onDelete={
                      groupData.group.is_admin
                      || post.author === groupData.group.viewer_username
                        ? removeGroupPost
                        : undefined
                    }
                  />
                )) : <p className="empty-state">No posts yet. Start the conversation.</p>}
              </>
            )}
            {!groupData.group.is_member && (
              <p className="empty-state">Join this community to see its posts and members.</p>
            )}
          </section>

          {groupData.group.is_member && (
            <aside className="content-card community-members">
              <h2>Members</h2>
              {groupData.members.map((member) => (
                <div className="community-member" key={member.username}>
                  <a href={`/profiles/${encodeURIComponent(member.username)}/`}>
                    {member.username}
                  </a>
                  <span>{member.is_owner ? 'Owner' : member.role}</span>
                  {groupData.group.is_admin && !member.is_owner && (
                    <div className="member-moderation">
                      {groupData.group.owner === groupData.group.viewer_username && (
                        <button
                          className="text-button"
                          type="button"
                          onClick={() => moderateMember(
                            member.role === 'admin' ? 'demote' : 'promote',
                            member.username,
                          )}
                        >
                          {member.role === 'admin' ? 'Remove admin' : 'Make admin'}
                        </button>
                      )}
                      <button
                        className="text-button moderation-remove"
                        type="button"
                        onClick={() => moderateMember('remove', member.username)}
                      >
                        Remove
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </aside>
          )}
        </div>
      ) : (
        <p className="empty-state">Loading community…</p>
      )}
    </main>
  )
}

function mergeMessages(current, incoming) {
  const byId = new Map(current.map((message) => [message.id, message]))
  incoming.forEach((message) => byId.set(message.id, message))
  return [...byId.values()].sort((first, second) => first.id - second.id)
}

function ChatsPage() {
  const conversationId = Number(
    new URLSearchParams(window.location.search).get('conversation'),
  ) || 0
  const [conversations, setConversations] = useState([])
  const [viewerUsername, setViewerUsername] = useState('')
  const [messages, setMessages] = useState([])
  const [username, setUsername] = useState('')
  const [chatName, setChatName] = useState('')
  const [participants, setParticipants] = useState('')
  const [messageText, setMessageText] = useState('')
  const [attachment, setAttachment] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [connectionStatus, setConnectionStatus] = useState('Connecting…')
  const attachmentInput = useRef(null)

  useEffect(() => {
    let active = true
    apiRequest('/api/chats/')
      .then((data) => {
        if (active) {
          setConversations(data.conversations)
          setViewerUsername(data.username)
        }
      })
      .catch((loadError) => {
        if (active) setError(loadError.message)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    if (!conversationId) return undefined
    let active = true
    const syncMessages = async () => {
      try {
        const data = await apiRequest(`/api/chats/${conversationId}/messages/`)
        if (active) setMessages((current) => mergeMessages(current, data.messages))
      } catch (loadError) {
        if (active) setError(loadError.message)
      }
    }
    syncMessages()
    const poll = window.setInterval(syncMessages, 5000)
    const scheme = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const socket = new WebSocket(
      `${scheme}//${window.location.host}/ws/chats/${conversationId}/`,
    )
    socket.onopen = () => setConnectionStatus('Live')
    socket.onclose = () => setConnectionStatus('Reconnecting…')
    socket.onerror = () => setConnectionStatus('Polling for updates')
    socket.onmessage = (event) => {
      const payload = JSON.parse(event.data)
      if (payload.type === 'message' && active) {
        setMessages((current) => mergeMessages(current, [payload.message]))
      }
    }
    return () => {
      active = false
      window.clearInterval(poll)
      socket.close()
    }
  }, [conversationId])

  const activeConversation = conversations.find((item) => item.id === conversationId)

  async function startConversation(event, kind) {
    event.preventDefault()
    setError('')
    try {
      const body = kind === 'direct'
        ? { kind, username: username.trim() }
        : {
            kind,
            name: chatName.trim(),
            participants: participants.split(',').map((item) => item.trim()).filter(Boolean),
          }
      const result = await apiRequest('/api/chats/', {
        method: 'POST',
        body: JSON.stringify(body),
      })
      window.location.href = `/chats/?conversation=${result.conversation.id}`
    } catch (actionError) {
      setError(actionError.message)
    }
  }

  async function sendMessage(event) {
    event.preventDefault()
    setError('')
    const formData = new FormData()
    formData.append('text', messageText)
    if (attachment) formData.append('attachment', attachment)
    try {
      const result = await apiRequest(
        `/api/chats/${conversationId}/messages/`,
        { method: 'POST', body: formData },
      )
      setMessages((current) => mergeMessages(current, [result.message]))
      setMessageText('')
      setAttachment(null)
      if (attachmentInput.current) attachmentInput.current.value = ''
      const list = await apiRequest('/api/chats/')
      setConversations(list.conversations)
    } catch (actionError) {
      setError(actionError.message)
    }
  }

  return (
    <main className="profile-page social-page">
      <header className="site-header">
        <a className="site-brand" href="/">Nexus</a>
        <nav aria-label="Account">
          <a href="/communities/">Communities</a>
          <a href="/chats/">Chats</a>
          <a href={djangoOrigin}>News feed</a>
        </nav>
      </header>
      <div className="section-heading chat-page-heading">
        <div>
          <h1>Messages</h1>
          <p className="muted">Private and group conversations.</p>
        </div>
        {activeConversation && <span className="connection-indicator">{connectionStatus}</span>}
      </div>
      {error && <p className="notice notice-error" role="alert">{error}</p>}
      <div className="chat-layout">
        <aside className="content-card chat-sidebar">
          <div className="chat-start-forms">
            <form className="social-form" onSubmit={(event) => startConversation(event, 'direct')}>
              <h2>New direct chat</h2>
              <label>
                Username
                <input
                  value={username}
                  onChange={(event) => setUsername(event.target.value)}
                  required
                />
              </label>
              <button className="button button-outline">Start chat</button>
            </form>
            <details className="new-group-chat">
              <summary>Start a group chat</summary>
              <form className="social-form" onSubmit={(event) => startConversation(event, 'group')}>
                <label>
                  Chat name
                  <input value={chatName} onChange={(event) => setChatName(event.target.value)} required />
                </label>
                <label>
                  Other usernames (comma-separated)
                  <input
                    value={participants}
                    onChange={(event) => setParticipants(event.target.value)}
                    placeholder="alex, sam"
                    required
                  />
                </label>
                <button className="button button-primary">Create group chat</button>
              </form>
            </details>
          </div>
          <h2>Your conversations</h2>
          {loading ? (
            <p className="muted">Loading…</p>
          ) : conversations.length ? (
            <div className="conversation-list">
              {conversations.map((conversation) => (
                <a
                  className={conversation.id === conversationId ? 'conversation-link is-active' : 'conversation-link'}
                  href={`/chats/?conversation=${conversation.id}`}
                  key={conversation.id}
                >
                  <strong>{conversation.name}</strong>
                  <span>{conversation.last_message?.text || conversation.last_message?.attachment_name || 'No messages yet'}</span>
                </a>
              ))}
            </div>
          ) : (
            <p className="muted">Start a conversation to see it here.</p>
          )}
        </aside>
        <section className="content-card chat-panel">
          {activeConversation ? (
            <>
              <div className="chat-panel-heading">
                <div>
                  <h2>{activeConversation.name}</h2>
                  <span>{activeConversation.kind === 'group' ? 'Group chat' : 'Direct message'}</span>
                </div>
              </div>
              <div className="message-list" aria-live="polite">
                {messages.map((message) => (
                  <article
                    className={message.sender === viewerUsername ? 'chat-message is-mine' : 'chat-message'}
                    key={message.id}
                  >
                    <div className="message-meta">
                      <strong>{message.sender}</strong>
                      <time dateTime={message.created_at}>{new Date(message.created_at).toLocaleString()}</time>
                    </div>
                    {message.text && <p>{message.text}</p>}
                    {message.attachment_url && (
                      message.attachment_type.startsWith('image/') ? (
                        <a href={message.attachment_url} target="_blank" rel="noreferrer">
                          <img src={message.attachment_url} alt={message.attachment_name} />
                        </a>
                      ) : message.attachment_type.startsWith('video/') ? (
                        <video controls src={message.attachment_url}>
                          Video playback is not supported.
                        </video>
                      ) : (
                        <a href={message.attachment_url} download={message.attachment_name}>
                          📎 {message.attachment_name}
                        </a>
                      )
                    )}
                  </article>
                ))}
                {!messages.length && <p className="empty-state">Send the first message.</p>}
              </div>
              <form className="message-compose" onSubmit={sendMessage}>
                {attachment && (
                  <div className="selected-attachment">
                    <span>{attachment.name}</span>
                    <button className="text-button" type="button" onClick={() => {
                      setAttachment(null)
                      if (attachmentInput.current) attachmentInput.current.value = ''
                    }}>Remove</button>
                  </div>
                )}
                <div className="message-compose-row">
                  <label className="attachment-picker">
                    <span aria-label="Attach a file">＋</span>
                    <input
                      ref={attachmentInput}
                      type="file"
                      accept=".7z,.avi,.csv,.doc,.docx,.gif,.jpeg,.jpg,.m4v,.mkv,.mov,.mp3,.mp4,.pdf,.png,.ppt,.pptx,.txt,.webm,.webp,.xls,.xlsx,.zip"
                      onChange={(event) => setAttachment(event.target.files?.[0] || null)}
                    />
                  </label>
                  <input
                    aria-label="Message"
                    value={messageText}
                    onChange={(event) => setMessageText(event.target.value)}
                    placeholder="Write a message…"
                    maxLength="5000"
                  />
                  <button className="button button-primary" disabled={!messageText.trim() && !attachment}>
                    Send
                  </button>
                </div>
                <small>Attachments up to 25 MB</small>
              </form>
            </>
          ) : (
            <div className="empty-chat">
              <h2>Your messages</h2>
              <p>Choose a conversation or start a new one.</p>
            </div>
          )}
        </section>
      </div>
    </main>
  )
}

function App() {
  if (/^\/profiles\/[^/]+\/?$/.test(window.location.pathname)) {
    return <ProfilePage />
  }
  if (/^\/communities(?:\/[^/]+)?\/?$/.test(window.location.pathname)) {
    return <CommunitiesPage />
  }
  if (/^\/chats\/?$/.test(window.location.pathname)) {
    return <ChatsPage />
  }
  return <FeedPage />
}

export default App
