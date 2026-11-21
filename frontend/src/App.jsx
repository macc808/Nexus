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

function PostCard({ post, isAuthenticated, onRepost }) {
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
        {isAuthenticated && (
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

function App() {
  return /^\/profiles\/[^/]+\/?$/.test(window.location.pathname)
    ? <ProfilePage />
    : <FeedPage />
}

export default App
