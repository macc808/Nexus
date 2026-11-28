import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import './App.css'

const djangoOrigin = import.meta.env.DEV
  ? `${window.location.protocol}//${window.location.hostname}:8000`
  : window.location.origin
const frontendReturnQuery = `?next=${encodeURIComponent(window.location.origin)}`
const djangoLoginUrl = `${djangoOrigin}/login/${frontendReturnQuery}`
const djangoRegisterUrl = `${djangoOrigin}/register/${frontendReturnQuery}`
const djangoLogoutUrl = `${djangoOrigin}/logout/${frontendReturnQuery}`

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

function ImagePreview({
  src,
  alt,
  className = '',
  triggerClassName = '',
  referrerPolicy,
}) {
  const [isOpen, setIsOpen] = useState(false)
  const [zoom, setZoom] = useState(1)
  const [imageSize, setImageSize] = useState(null)
  const [viewportSize, setViewportSize] = useState({
    width: window.innerWidth,
    height: window.innerHeight,
  })
  const [isPanning, setIsPanning] = useState(false)
  const viewerRef = useRef(null)
  const panRef = useRef(null)
  const suppressClickRef = useRef(false)
  const suppressClickTimerRef = useRef(null)

  useEffect(() => {
    if (!isOpen) return undefined
    const closeOnEscape = (event) => {
      if (event.key === 'Escape') setIsOpen(false)
    }
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const updateViewportSize = () => {
      setViewportSize({
        width: window.innerWidth,
        height: window.innerHeight,
      })
    }
    const zoomWithWheel = (event) => {
      event.preventDefault()
      setZoom((current) => Math.min(
        8,
        Math.max(0.25, current * (event.deltaY < 0 ? 1.15 : 1 / 1.15)),
      ))
    }
    window.addEventListener('keydown', closeOnEscape)
    window.addEventListener('resize', updateViewportSize)
    viewerRef.current?.addEventListener('wheel', zoomWithWheel, { passive: false })
    return () => {
      document.body.style.overflow = previousOverflow
      window.removeEventListener('keydown', closeOnEscape)
      window.removeEventListener('resize', updateViewportSize)
      viewerRef.current?.removeEventListener('wheel', zoomWithWheel)
    }
  }, [isOpen])

  const fitScale = imageSize
    ? Math.min(
      1,
      Math.max(viewportSize.width - 48, 1) / imageSize.width,
      Math.max(viewportSize.height - 48, 1) / imageSize.height,
    )
    : 1
  const imageWidth = imageSize
    ? Math.round(imageSize.width * fitScale * zoom)
    : null
  const imageHeight = imageSize
    ? Math.round(imageSize.height * fitScale * zoom)
    : null

  function changeZoom(amount) {
    setZoom((current) => Math.min(8, Math.max(0.25, current * amount)))
  }

  function startPanning(event) {
    if (
      zoom <= 1
      || event.button !== 0
      || !event.target.closest('.image-viewer-image')
      || !viewerRef.current
    ) {
      return
    }
    event.preventDefault()
    panRef.current = {
      pointerId: event.pointerId,
      x: event.clientX,
      y: event.clientY,
      scrollLeft: viewerRef.current.scrollLeft,
      scrollTop: viewerRef.current.scrollTop,
      moved: false,
    }
  }

  function movePanning(event) {
    if (
      !panRef.current
      || panRef.current.pointerId !== event.pointerId
      || !viewerRef.current
    ) return
    const deltaX = panRef.current.x - event.clientX
    const deltaY = panRef.current.y - event.clientY
    if (!panRef.current.moved && Math.max(Math.abs(deltaX), Math.abs(deltaY)) < 3) {
      return
    }
    if (!panRef.current.moved) {
      panRef.current.moved = true
      viewerRef.current.setPointerCapture(event.pointerId)
      setIsPanning(true)
    }
    viewerRef.current.scrollLeft = (
      panRef.current.scrollLeft + deltaX
    )
    viewerRef.current.scrollTop = (
      panRef.current.scrollTop + deltaY
    )
  }

  function stopPanning(event) {
    if (!panRef.current || panRef.current.pointerId !== event.pointerId) return
    const wasDragged = panRef.current.moved
    panRef.current = null
    if (viewerRef.current?.hasPointerCapture(event.pointerId)) {
      viewerRef.current.releasePointerCapture(event.pointerId)
    }
    setIsPanning(false)
    if (event.type === 'pointerup' && wasDragged) {
      suppressClickRef.current = true
      window.clearTimeout(suppressClickTimerRef.current)
      suppressClickTimerRef.current = window.setTimeout(() => {
        suppressClickRef.current = false
      }, 0)
    } else if (event.type === 'pointercancel') {
      suppressClickRef.current = false
    }
  }

  function handleViewerClick(event) {
    if (suppressClickRef.current) {
      suppressClickRef.current = false
      window.clearTimeout(suppressClickTimerRef.current)
      event.preventDefault()
      event.stopPropagation()
      return
    }
    if (event.target === event.currentTarget) setIsOpen(false)
  }

  return (
    <>
      <button
        className={`image-preview-trigger ${triggerClassName}`}
        type="button"
        aria-label={`View image: ${alt || 'image'}`}
        onClick={() => {
          setZoom(1)
          setImageSize(null)
          setViewportSize({
            width: window.innerWidth,
            height: window.innerHeight,
          })
          setIsOpen(true)
        }}
      >
        <img
          className={className}
          src={src}
          alt={alt}
          referrerPolicy={referrerPolicy}
        />
      </button>
      {isOpen && createPortal(
        <div
          className={isPanning ? 'image-viewer-backdrop is-panning' : 'image-viewer-backdrop'}
          ref={viewerRef}
          onPointerDown={startPanning}
          onPointerMove={movePanning}
          onPointerUp={stopPanning}
          onPointerCancel={stopPanning}
          onLostPointerCapture={stopPanning}
          onClick={handleViewerClick}
        >
          <div
            className={zoom > 1 ? 'image-viewer-dialog is-zoomed' : 'image-viewer-dialog'}
            role="dialog"
            aria-modal="true"
            aria-label={`Image preview: ${alt || 'image'}`}
            style={{
              width: Math.max(viewportSize.width - 48, (imageWidth || 0) + 48),
              height: Math.max(viewportSize.height - 48, (imageHeight || 0) + 48),
            }}
            onClick={(event) => {
              if (event.target === event.currentTarget) setIsOpen(false)
            }}
          >
            <button
              className="image-viewer-close"
              type="button"
              aria-label="Close image preview"
              autoFocus
              onClick={() => setIsOpen(false)}
            >
              ×
            </button>
            <div className="image-viewer-controls">
              <button
                type="button"
                aria-label="Zoom out"
                disabled={zoom <= 0.25}
                onClick={() => changeZoom(1 / 1.25)}
              >
                −
              </button>
              <span>{Math.round(zoom * 100)}%</span>
              <button
                type="button"
                aria-label="Zoom in"
                disabled={zoom >= 8}
                onClick={() => changeZoom(1.25)}
              >
                +
              </button>
            </div>
            <img
              className="image-viewer-image"
              src={src}
              alt={alt}
              referrerPolicy={referrerPolicy}
              style={imageSize ? {
                width: imageWidth,
                height: imageHeight,
                maxWidth: 'none',
                maxHeight: 'none',
              } : undefined}
              onLoad={(event) => {
                setImageSize({
                  width: event.currentTarget.naturalWidth,
                  height: event.currentTarget.naturalHeight,
                })
              }}
            />
          </div>
        </div>,
        document.body,
      )}
    </>
  )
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
    const errors = data.errors || data
    const formErrors = Object.values(errors)
      .flatMap((items) => (Array.isArray(items) ? items : [items]))
      .map((item) => (typeof item === 'string' ? item : item.message || ''))
      .filter(Boolean)
      .join(' ')
    throw new Error(
      data.error || data.detail || formErrors || 'The request could not be completed.',
    )
  }
  return data
}

function NotificationsLink({ authenticated = false }) {
  const [unreadCount, setUnreadCount] = useState(0)
  const [loadError, setLoadError] = useState('')

  useEffect(() => {
    if (!authenticated) return undefined
    let active = true
    const refresh = () => {
      apiRequest('/api/notifications/')
        .then((data) => {
          if (active) {
            setUnreadCount(data.unread_count)
            setLoadError('')
          }
        })
        .catch((error) => {
          if (active) setLoadError(error.message)
        })
    }
    refresh()
    const timer = window.setInterval(refresh, 30000)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [authenticated])

  return (
    <>
      <a href="/notifications/">
        Notifications
        {unreadCount > 0 && <span className="notification-badge">{unreadCount}</span>}
      </a>
      {loadError && <span className="nav-error" role="status">{loadError}</span>}
    </>
  )
}

function SiteNavigation({ children }) {
  const [isOpen, setIsOpen] = useState(false)

  useEffect(() => {
    if (!isOpen) return undefined
    const closeOnEscape = (event) => {
      if (event.key === 'Escape') setIsOpen(false)
    }
    window.addEventListener('keydown', closeOnEscape)
    return () => window.removeEventListener('keydown', closeOnEscape)
  }, [isOpen])

  return (
    <>
      <button
        className="site-nav-toggle"
        type="button"
        aria-expanded={isOpen}
        aria-controls="site-navigation"
        aria-label={isOpen ? 'Close navigation menu' : 'Open navigation menu'}
        onClick={() => setIsOpen((open) => !open)}
      >
        {isOpen ? 'Close' : 'Menu'}
      </button>
      <nav
        id="site-navigation"
        className={isOpen ? 'site-navigation is-open' : 'site-navigation'}
        aria-label="Account"
        onClick={() => setIsOpen(false)}
      >
        {children}
      </nav>
    </>
  )
}

function ReviewPanel({ targetType, targetId, isAuthenticated }) {
  const [opened, setOpened] = useState(false)
  const [reviewData, setReviewData] = useState(null)
  const [rating, setRating] = useState('5')
  const [text, setText] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const targetKey = targetType === 'post' ? 'post_id' : 'group_id'

  async function loadReviews() {
    const data = await apiRequest(`/api/reviews/?${targetKey}=${targetId}`)
    setReviewData(data)
    const ownReview = data.viewer_review
    setRating(String(ownReview?.rating || 5))
    setText(ownReview?.text || '')
  }

  async function toggleReviews() {
    if (opened) {
      setOpened(false)
      return
    }
    setError('')
    try {
      await loadReviews()
      setOpened(true)
    } catch (loadError) {
      setError(loadError.message)
    }
  }

  async function submitReview(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await apiRequest('/api/reviews/', {
        method: 'POST',
        body: JSON.stringify({
          [targetKey]: targetId,
          rating: Number(rating),
          text,
        }),
      })
      await loadReviews()
    } catch (saveError) {
      setError(saveError.message)
    } finally {
      setBusy(false)
    }
  }

  async function removeReview() {
    setBusy(true)
    setError('')
    try {
      await apiRequest(`/api/reviews/${reviewData.viewer_review_id}/`, {
        method: 'DELETE',
      })
      await loadReviews()
    } catch (removeError) {
      setError(removeError.message)
    } finally {
      setBusy(false)
    }
  }

  const ownReview = reviewData?.viewer_review

  return (
    <section className="review-panel">
      <button className="text-button" type="button" onClick={toggleReviews}>
        {opened ? 'Hide reviews' : `Reviews${reviewData ? ` · ${reviewData.count}` : ''}`}
      </button>
      {error && <p className="inline-notice" role="alert">{error}</p>}
      {opened && reviewData && (
        <div className="review-content">
          <p className="review-summary">
            {reviewData.count
              ? `Average ${Number(reviewData.average_rating).toFixed(1)} / 5 · ${reviewData.count} review${reviewData.count === 1 ? '' : 's'}`
              : 'No reviews yet.'}
          </p>
          {reviewData.reviews.map((review) => (
            <article className="review-item" key={review.id}>
              <strong>{review.username}</strong>
              <span>{review.rating}/5</span>
              {review.text && <p>{review.text}</p>}
            </article>
          ))}
          {isAuthenticated ? (
            <form className="review-form" onSubmit={submitReview}>
              <label>
                Your rating
                <select value={rating} onChange={(event) => setRating(event.target.value)}>
                  {[5, 4, 3, 2, 1].map((value) => (
                    <option key={value} value={value}>{value} / 5</option>
                  ))}
                </select>
              </label>
              <label>
                Review (optional)
                <textarea
                  value={text}
                  onChange={(event) => setText(event.target.value)}
                  rows="3"
                  maxLength="2000"
                />
              </label>
              <div className="form-actions">
                <button className="button button-outline" disabled={busy}>
                  {ownReview ? 'Update review' : 'Submit review'}
                </button>
                {ownReview && (
                  <button
                    className="text-button moderation-remove"
                    type="button"
                    disabled={busy}
                    onClick={removeReview}
                  >
                    Remove review
                  </button>
                )}
              </div>
            </form>
          ) : (
            <a href={djangoLoginUrl}>Sign in to leave a review.</a>
          )}
        </div>
      )}
    </section>
  )
}

function PostCard({
  post,
  isAuthenticated,
  canManage = false,
  onRepost,
  onDeleted,
}) {
  const [currentPost, setCurrentPost] = useState(post)
  const [comments, setComments] = useState(null)
  const [commentText, setCommentText] = useState('')
  const [commentError, setCommentError] = useState('')
  const [working, setWorking] = useState(false)
  const [editing, setEditing] = useState(false)
  const [editTitle, setEditTitle] = useState(post.title)
  const [editText, setEditText] = useState(post.text)
  const [editImage, setEditImage] = useState(null)
  const [deleted, setDeleted] = useState(false)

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

  async function saveEdit(event) {
    event.preventDefault()
    setWorking(true)
    setCommentError('')
    try {
      const formData = new FormData()
      formData.append('title', editTitle)
      formData.append('text', editText)
      if (editImage) formData.append('image', editImage)
      const result = await apiRequest(`/api/posts/${post.id}/`, {
        method: 'PATCH',
        body: formData,
      })
      setCurrentPost((current) => ({ ...current, ...result.post }))
      setEditImage(null)
      setEditing(false)
    } catch (editError) {
      setCommentError(editError.message)
    } finally {
      setWorking(false)
    }
  }

  async function deletePost() {
    setWorking(true)
    setCommentError('')
    try {
      await apiRequest(`/api/posts/${post.id}/`, { method: 'DELETE' })
      setDeleted(true)
      onDeleted?.(post.id)
    } catch (deleteError) {
      setCommentError(deleteError.message)
    } finally {
      setWorking(false)
    }
  }

  if (deleted) return null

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
        {canManage && (
          <div className="post-management">
            <button
              className="action-button"
              type="button"
              disabled={working}
              onClick={() => setEditing((current) => !current)}
            >
              {editing ? 'Cancel edit' : 'Edit'}
            </button>
            <button
              className="action-button action-button-danger"
              type="button"
              disabled={working}
              onClick={deletePost}
            >
              Delete
            </button>
          </div>
        )}
      </div>
      {editing && (
        <form className="post-edit-form" onSubmit={saveEdit}>
          <label>
            Title
            <input
              value={editTitle}
              onChange={(event) => setEditTitle(event.target.value)}
              maxLength="300"
              required
            />
          </label>
          <label>
            Body text
            <textarea
              value={editText}
              onChange={(event) => setEditText(event.target.value)}
              rows="4"
              maxLength="5000"
            />
          </label>
          <label>
            Replace photo (optional)
            <input
              type="file"
              accept="image/*"
              onChange={(event) => setEditImage(event.target.files?.[0] || null)}
            />
          </label>
          {editImage && <span className="muted">{editImage.name}</span>}
          <button className="button button-primary" disabled={working}>
            {working ? 'Saving…' : 'Save changes'}
          </button>
        </form>
      )}
      {!editing && currentPost.title && <h3 className="post-title">{currentPost.title}</h3>}
      {!editing && currentPost.text && <p>{currentPost.text}</p>}
      {!editing && currentPost.repost_of && (
        <div className="reposted-post">
          <strong>{currentPost.repost_of.author}</strong>
          {currentPost.repost_of.title && (
            <h4 className="post-title">{currentPost.repost_of.title}</h4>
          )}
          {currentPost.repost_of.text && <p>{currentPost.repost_of.text}</p>}
          {currentPost.repost_of.media_url && (
            <ImagePreview
              src={currentPost.repost_of.media_url}
              alt="Shared post media"
            />
          )}
          {currentPost.repost_of.link_url && (
            <a href={currentPost.repost_of.link_url} target="_blank" rel="noreferrer">
              {currentPost.repost_of.link_url}
            </a>
          )}
        </div>
      )}
      {!editing && !currentPost.repost_of && currentPost.media_url && (
        currentPost.post_type === 'video' ? (
          <video className="post-media" controls src={currentPost.media_url}>
            Your browser does not support video playback.
          </video>
        ) : (
          <ImagePreview
            className="post-media"
            src={currentPost.media_url}
            alt="Post media"
          />
        )
      )}
      {!editing && !currentPost.repost_of && currentPost.link_url && (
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
          className={currentPost.liked_by_viewer ? 'action-button like-button is-liked' : 'action-button like-button'}
          type="button"
          onClick={toggleLike}
          disabled={working || !isAuthenticated}
          aria-label={currentPost.liked_by_viewer ? 'Unlike post' : 'Like post'}
        >
          <svg aria-hidden="true" viewBox="0 0 24 24">
            <path d="M20.8 4.8a5.4 5.4 0 0 0-7.6 0L12 6l-1.2-1.2a5.4 5.4 0 0 0-7.6 7.6l1.2 1.2L12 21l7.6-7.4 1.2-1.2a5.4 5.4 0 0 0 0-7.6Z" />
          </svg>
          <span>{currentPost.like_count}</span>
        </button>
        <button className="action-button" type="button" onClick={toggleComments}>
          Comments · {currentPost.comment_count}
        </button>
        {isAuthenticated && !currentPost.group && (
          <button className="action-button" type="button" onClick={repost}>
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
      <ReviewPanel
        targetType="post"
        targetId={post.id}
        isAuthenticated={isAuthenticated}
      />
    </article>
  )
}

function NotificationsPage() {
  const [notifications, setNotifications] = useState([])
  const [friendInvitations, setFriendInvitations] = useState([])
  const [preferences, setPreferences] = useState(null)
  const [unreadCount, setUnreadCount] = useState(0)
  const [activeTab, setActiveTab] = useState('activity')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const loadPage = useCallback(async () => {
    const [notificationData, preferenceData] = await Promise.all([
      apiRequest('/api/notifications/'),
      apiRequest('/api/notifications/preferences/'),
    ])
    setNotifications(notificationData.notifications)
    setFriendInvitations(notificationData.friend_invitations)
    setUnreadCount(notificationData.unread_count)
    setPreferences(preferenceData)
  }, [])

  useEffect(() => {
    let active = true
    Promise.all([
      apiRequest('/api/notifications/'),
      apiRequest('/api/notifications/preferences/'),
    ])
      .then(([notificationData, preferenceData]) => {
        if (!active) return
        setNotifications(notificationData.notifications)
        setFriendInvitations(notificationData.friend_invitations)
        setUnreadCount(notificationData.unread_count)
        setPreferences(preferenceData)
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

  async function updatePreference(event) {
    const { name, checked } = event.target
    setError('')
    try {
      const updated = await apiRequest('/api/notifications/preferences/', {
        method: 'PATCH',
        body: JSON.stringify({ [name]: checked }),
      })
      setPreferences(updated)
    } catch (updateError) {
      setError(updateError.message)
    }
  }

  async function changeNotification(id, method) {
    setError('')
    try {
      await apiRequest(`/api/notifications/${id}/`, { method })
      await loadPage()
    } catch (changeError) {
      setError(changeError.message)
    }
  }

  async function markAllRead() {
    setError('')
    try {
      await apiRequest('/api/notifications/', { method: 'POST' })
      await loadPage()
    } catch (changeError) {
      setError(changeError.message)
    }
  }

  async function respondToInvitation(requestId, action) {
    setError('')
    try {
      await apiRequest(`/api/notifications/friend-invitations/${requestId}/`, {
        method: 'POST',
        body: JSON.stringify({ action }),
      })
      await loadPage()
    } catch (actionError) {
      setError(actionError.message)
    }
  }

  return (
    <main className="profile-page social-page">
      <header className="site-header">
        <a className="site-brand" href="/">Nexus</a>
        <SiteNavigation>
          <a href="/">News feed</a>
          <a href="/communities/">Communities</a>
          <a href="/chats/">Chats</a>
          <a href="/notifications/">Notifications</a>
        </SiteNavigation>
      </header>
      {error && (
        <div className="notice notice-error" role="alert">
          {error} <a href={djangoLoginUrl}>Sign in</a>
        </div>
      )}
      <div className="section-heading">
        <div>
          <h1>Notifications</h1>
          <p className="muted">{unreadCount} unread</p>
        </div>
        <button
          className="button button-outline"
          type="button"
          onClick={markAllRead}
          disabled={!unreadCount}
        >
          Mark all read
        </button>
      </div>
      <div className="notification-layout">
        <section className="content-card notification-list">
          <div className="notification-tabs" role="tablist" aria-label="Notifications">
            <button
              className={activeTab === 'activity' ? 'notification-tab is-active' : 'notification-tab'}
              type="button"
              role="tab"
              aria-selected={activeTab === 'activity'}
              onClick={() => setActiveTab('activity')}
            >
              Activity
            </button>
            <button
              className={activeTab === 'invitations' ? 'notification-tab is-active' : 'notification-tab'}
              type="button"
              role="tab"
              aria-selected={activeTab === 'invitations'}
              onClick={() => setActiveTab('invitations')}
            >
              Friend invitations · {friendInvitations.length}
            </button>
          </div>
          {loading ? (
            <p className="muted">Loading…</p>
          ) : activeTab === 'activity' && notifications.length ? (
            notifications.map((notification) => (
              <article
                className={notification.is_read ? 'notification-item' : 'notification-item is-unread'}
                key={notification.id}
              >
                <div>
                  <strong>{notification.actor || 'Nexus'}</strong>
                  <p>{notification.message}</p>
                  <time dateTime={notification.created_at}>
                    {new Date(notification.created_at).toLocaleString()}
                  </time>
                </div>
                <div className="notification-actions">
                  {!notification.is_read && (
                    <button
                      className="text-button"
                      type="button"
                      onClick={() => changeNotification(notification.id, 'PATCH')}
                    >
                      Mark read
                    </button>
                  )}
                  <button
                    className="text-button moderation-remove"
                    type="button"
                    onClick={() => changeNotification(notification.id, 'DELETE')}
                  >
                    Remove
                  </button>
                  {notification.target_type === 'conversation' && (
                    <a href={`/chats/?conversation=${notification.target_id}`}>Open chat</a>
                  )}
                  {notification.kind === 'friend_request' && notification.actor && (
                    <a href={`/profiles/${encodeURIComponent(notification.actor)}/`}>View profile</a>
                  )}
                  {notification.target_type === 'post' && <a href="/">Open feed</a>}
                </div>
              </article>
            ))
          ) : activeTab === 'invitations' && friendInvitations.length ? (
            friendInvitations.map((invitation) => (
              <article className="friend-invitation" key={invitation.id}>
                <div>
                  <a href={`/profiles/${encodeURIComponent(invitation.username)}/`}>
                    {invitation.username}
                  </a>
                  <span>wants to be your friend</span>
                  <time dateTime={invitation.created_at}>
                    {new Date(invitation.created_at).toLocaleString()}
                  </time>
                </div>
                <div className="friend-invitation-actions">
                  <button
                    className="button button-primary"
                    type="button"
                    onClick={() => respondToInvitation(invitation.id, 'accept')}
                  >
                    Accept
                  </button>
                  <button
                    className="button button-outline"
                    type="button"
                    onClick={() => respondToInvitation(invitation.id, 'reject')}
                  >
                    Decline
                  </button>
                </div>
              </article>
            ))
          ) : (
            <p className="empty-state">
              {activeTab === 'invitations'
                ? 'No pending friend invitations.'
                : 'You’re all caught up.'}
            </p>
          )}
        </section>
        {preferences && (
          <section className="content-card notification-preferences">
            <h2>Notification settings</h2>
            {[
              ['friend_requests', 'Friend requests'],
              ['likes', 'Likes'],
              ['comments', 'Comments'],
            ].map(([field, label]) => (
              <label className="preference-toggle" key={field}>
                <input
                  type="checkbox"
                  name={field}
                  checked={preferences[field]}
                  onChange={updatePreference}
                />
                <span>{label}</span>
              </label>
            ))}
          </section>
        )}
      </div>
    </main>
  )
}

function AdminPage() {
  const [users, setUsers] = useState([])
  const [content, setContent] = useState({
    posts: [],
    groups: [],
    reviews: [],
    comments: [],
  })
  const [search, setSearch] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  const loadAdminData = useCallback(async (searchTerm = '') => {
    const query = searchTerm ? `?search=${encodeURIComponent(searchTerm)}` : ''
    const [userData, contentData] = await Promise.all([
      apiRequest(`/api/admin/users/${query}`),
      apiRequest('/api/admin/content/'),
    ])
    setUsers(userData.users)
    setContent(contentData)
  }, [])

  useEffect(() => {
    let active = true
    Promise.all([
      apiRequest('/api/admin/users/'),
      apiRequest('/api/admin/content/'),
    ])
      .then(([userData, contentData]) => {
        if (!active) return
        setUsers(userData.users)
        setContent(contentData)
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

  async function toggleAccount(user) {
    setError('')
    try {
      await apiRequest(`/api/admin/users/${user.id}/`, {
        method: 'PATCH',
        body: JSON.stringify({ is_active: !user.is_active }),
      })
      await loadAdminData()
    } catch (actionError) {
      setError(actionError.message)
    }
  }

  async function removeContent(type, id) {
    setError('')
    try {
      await apiRequest(`/api/admin/${type}/${id}/`, { method: 'DELETE' })
      await loadAdminData()
    } catch (actionError) {
      setError(actionError.message)
    }
  }

  async function searchUsers(event) {
    event.preventDefault()
    setLoading(true)
    try {
      await loadAdminData(search)
    } catch (loadError) {
      setError(loadError.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="profile-page social-page">
      <header className="site-header">
        <a className="site-brand" href="/">Nexus</a>
        <SiteNavigation>
          <a href="/">News feed</a>
          <a href="/notifications/">Notifications</a>
        </SiteNavigation>
      </header>
      <h1>Administration</h1>
      {error && <p className="notice notice-error" role="alert">{error}</p>}
      {loading ? (
        <p className="muted">Loading…</p>
      ) : (
        <>
          <section className="content-card admin-section">
            <h2>Users</h2>
            <form className="admin-search" onSubmit={searchUsers}>
              <input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search username or email"
                aria-label="Search users"
              />
              <button className="button button-outline">Search</button>
            </form>
            <div className="admin-list">
              {users.map((user) => (
                <article className="admin-row" key={user.id}>
                  <div>
                    <strong>{user.username}</strong>
                    <span>{user.email || 'No email'} · {user.posts_count} posts</span>
                  </div>
                  <button
                    className={user.is_active ? 'button button-outline' : 'button button-primary'}
                    disabled={user.is_staff}
                    type="button"
                    onClick={() => toggleAccount(user)}
                  >
                    {user.is_active ? 'Suspend' : 'Restore'}
                  </button>
                </article>
              ))}
            </div>
          </section>
          <section className="content-card admin-section">
            <h2>Communities</h2>
            <div className="admin-list">
              {content.groups.map((group) => (
                <article className="admin-row" key={group.id}>
                  <div>
                    <strong>{group.name}</strong>
                    <span>by {group.owner} · {group.member_count} members</span>
                  </div>
                  <button
                    className="button button-outline moderation-remove"
                    type="button"
                    onClick={() => removeContent('groups', group.id)}
                  >
                    Remove
                  </button>
                </article>
              ))}
            </div>
          </section>
          <section className="content-card admin-section">
            <h2>Posts</h2>
            <div className="admin-list">
              {content.posts.map((post) => (
                <article className="admin-row" key={post.id}>
                  <div>
                    <strong>{post.title || 'Untitled post'}</strong>
                    <span>by {post.author}{post.group ? ` · ${post.group}` : ''}</span>
                  </div>
                  <button
                    className="button button-outline moderation-remove"
                    type="button"
                    onClick={() => removeContent('posts', post.id)}
                  >
                    Remove
                  </button>
                </article>
              ))}
            </div>
          </section>
          <section className="content-card admin-section">
            <h2>Comments</h2>
            <div className="admin-list">
              {content.comments.map((comment) => (
                <article className="admin-row" key={comment.id}>
                  <div>
                    <strong>{comment.post} · {comment.author}</strong>
                    <span>{comment.text}</span>
                  </div>
                  <button
                    className="button button-outline moderation-remove"
                    type="button"
                    onClick={() => removeContent('comments', comment.id)}
                  >
                    Remove
                  </button>
                </article>
              ))}
            </div>
          </section>
          <section className="content-card admin-section">
            <h2>Reviews</h2>
            <div className="admin-list">
              {content.reviews.map((review) => (
                <article className="admin-row" key={review.id}>
                  <div>
                    <strong>{review.rating}/5 · {review.target}</strong>
                    <span>by {review.username}{review.text ? ` · ${review.text}` : ''}</span>
                  </div>
                  <button
                    className="button button-outline moderation-remove"
                    type="button"
                    onClick={() => removeContent('reviews', review.id)}
                  >
                    Remove
                  </button>
                </article>
              ))}
            </div>
          </section>
        </>
      )}
    </main>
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
        <SiteNavigation>
          <a href="/communities/">Communities</a>
          <a href="/chats/">Chats</a>
          <NotificationsLink authenticated={isAuthenticated} />
          {isOwner ? (
            <a href={djangoLogoutUrl}>Log out</a>
          ) : (
            <>
              <a href={djangoLoginUrl}>Sign in</a>
              <a className="nav-register" href={djangoRegisterUrl}>
                Create account
              </a>
            </>
          )}
        </SiteNavigation>
      </header>

      <section className="profile-card" aria-labelledby="profile-name">
        <div className="cover-image">
          {profile.cover_url && (
            <ImagePreview
              src={profile.cover_url}
              alt={`${profile.username}'s cover photo`}
              triggerClassName="cover-image-preview"
            />
          )}
        </div>
        <div className="profile-identity">
          {profile.avatar_url ? (
            <ImagePreview
              className="avatar"
              src={profile.avatar_url}
              alt={`${profile.username}'s profile photo`}
              triggerClassName="avatar-preview-trigger"
            />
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
                canManage={isOwner}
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
  const [notice, setNotice] = useState('')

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
      setNotice('Post published.')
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
        <SiteNavigation>
          <a href="/communities/">Communities</a>
          <a href="/chats/">Chats</a>
          <NotificationsLink authenticated={Boolean(feed?.username)} />
          {feed?.username ? (
            <>
              <a href={`/profiles/${encodeURIComponent(feed.username)}/`}>
                {feed.username}
              </a>
              {feed.is_admin && <a href="/admin-tools/">Admin</a>}
              <a href={djangoLogoutUrl}>Log out</a>
            </>
          ) : (
            <>
              <a href={djangoLoginUrl}>Sign in</a>
              <a className="nav-register" href={djangoRegisterUrl}>Create account</a>
            </>
          )}
        </SiteNavigation>
      </header>

      <div className="feed-heading">
        <div>
          <h1>News feed</h1>
          <p>Discover posts from across Nexus.</p>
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
      {notice && <p className="notice notice-success" role="status">{notice}</p>}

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
          <section className="content-card recommendation-list">
            <div className="section-heading">
              <h2>Latest posts</h2>
              <span>{Math.min(feed.posts.length, 2)}</span>
            </div>
            <p className="muted">
              Up to two newest posts from you, your friends, and accounts you follow.
            </p>
            {feed.posts.length ? (
              feed.posts.slice(0, 2).map((post) => (
                <PostCard
                  key={post.id}
                  post={post}
                  isAuthenticated
                  canManage={post.author === feed.username}
                  onRepost={() => loadFeed()}
                  onDeleted={(postId) => {
                    setFeed((current) => ({
                      ...current,
                      posts: current.posts.filter((item) => item.id !== postId),
                    }))
                  }}
                />
              ))
            ) : (
              <p className="empty-state">No posts from your network yet.</p>
            )}
          </section>
          <section className="content-card recommendation-list">
            <div className="section-heading">
              <h2>Recommended posts</h2>
              <span>{feed.recommendations.length}</span>
            </div>
            <p className="muted">
              Up to 10 non-community posts from authors other than you, your
              friends, or followed accounts, ranked by likes, comments, then newest.
            </p>
            {feed.recommendations.length ? (
              feed.recommendations.map((post) => (
                <PostCard
                  key={post.id}
                  post={post}
                  isAuthenticated
                  canManage={post.author === feed.username}
                  onRepost={() => loadFeed()}
                  onDeleted={(postId) => {
                    setFeed((current) => ({
                      ...current,
                      recommendations: current.recommendations.filter(
                        (item) => item.id !== postId,
                      ),
                    }))
                  }}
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

  async function moderateMember(action, username) {
    await changeMembership(action, username)
  }

  return (
    <main className="profile-page social-page">
      <header className="site-header">
        <a className="site-brand" href="/">Nexus</a>
        <SiteNavigation>
          <a href="/communities/">Communities</a>
          <a href="/chats/">Chats</a>
          <NotificationsLink authenticated={Boolean(groupData || groups.length)} />
          <a href="/">News feed</a>
        </SiteNavigation>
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
                    canManage={
                      groupData.group.is_admin
                      || post.author === groupData.group.viewer_username
                    }
                    onDeleted={(postId) => {
                      setPosts((current) => current.filter((item) => item.id !== postId))
                    }}
                  />
                )) : <p className="empty-state">No posts yet. Start the conversation.</p>}
                <ReviewPanel
                  targetType="group"
                  targetId={groupData.group.id}
                  isAuthenticated
                />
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

function SharedContentSummary({ sharedContent }) {
  return (
    <section className="group-shared-content">
      <h3>Shared content</h3>
      {[
        ['Photos', sharedContent.photos],
        ['Videos', sharedContent.videos],
        ['Files', sharedContent.files],
        ['GIFs', sharedContent.gifs],
      ].map(([label, count]) => (
        <div className="group-shared-content-row" key={label}>
          <span>{label}</span>
          <strong>{count}</strong>
        </div>
      ))}
    </section>
  )
}

function ChatsPage() {
  const conversationId = Number(
    new URLSearchParams(window.location.search).get('conversation'),
  ) || 0
  const [conversations, setConversations] = useState([])
  const [viewerUsername, setViewerUsername] = useState('')
  const [messages, setMessages] = useState([])
  const [chatName, setChatName] = useState('')
  const [directModalOpen, setDirectModalOpen] = useState(false)
  const [directUserQuery, setDirectUserQuery] = useState('')
  const [directUserResults, setDirectUserResults] = useState([])
  const [directUserSearchLoading, setDirectUserSearchLoading] = useState(false)
  const [directUserSearchError, setDirectUserSearchError] = useState('')
  const [selectedDirectUser, setSelectedDirectUser] = useState(null)
  const [groupModalOpen, setGroupModalOpen] = useState(false)
  const [groupUserQuery, setGroupUserQuery] = useState('')
  const [groupUserResults, setGroupUserResults] = useState([])
  const [groupUserSearchLoading, setGroupUserSearchLoading] = useState(false)
  const [groupUserSearchError, setGroupUserSearchError] = useState('')
  const [selectedGroupUsers, setSelectedGroupUsers] = useState([])
  const [groupSettingsOpen, setGroupSettingsOpen] = useState(false)
  const [groupSettingsLoading, setGroupSettingsLoading] = useState(false)
  const [groupSettingsSaving, setGroupSettingsSaving] = useState(false)
  const [groupSettingsError, setGroupSettingsError] = useState('')
  const [groupInfo, setGroupInfo] = useState(null)
  const [directChatInfo, setDirectChatInfo] = useState(null)
  const [groupNameDraft, setGroupNameDraft] = useState('')
  const [groupAvatarFile, setGroupAvatarFile] = useState(null)
  const [groupMemberQuery, setGroupMemberQuery] = useState('')
  const [groupMemberResults, setGroupMemberResults] = useState([])
  const [groupMemberLoading, setGroupMemberLoading] = useState(false)
  const [messageText, setMessageText] = useState('')
  const [attachment, setAttachment] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [connectionStatus, setConnectionStatus] = useState('Connecting…')
  const [messageMenu, setMessageMenu] = useState(null)
  const [replyTarget, setReplyTarget] = useState(null)
  const [editingMessageId, setEditingMessageId] = useState(null)
  const [editText, setEditText] = useState('')
  const [forwardMessage, setForwardMessage] = useState(null)
  const [forwardConversationId, setForwardConversationId] = useState('')
  const [gifPickerOpen, setGifPickerOpen] = useState(false)
  const [gifQuery, setGifQuery] = useState('')
  const [gifs, setGifs] = useState([])
  const [gifLoading, setGifLoading] = useState(false)
  const [gifError, setGifError] = useState('')
  const [selectedGif, setSelectedGif] = useState(null)
  const attachmentInput = useRef(null)
  const groupAvatarInput = useRef(null)

  useEffect(() => {
    const query = directUserQuery.trim()
    if (!directModalOpen || !query) return undefined

    let active = true
    const timer = window.setTimeout(() => {
      setDirectUserSearchLoading(true)
      apiRequest(`/api/chats/users/?q=${encodeURIComponent(query)}`)
        .then((data) => {
          if (active) setDirectUserResults(data.users)
        })
        .catch((searchError) => {
          if (active) {
            setDirectUserResults([])
            setDirectUserSearchError(searchError.message)
          }
        })
        .finally(() => {
          if (active) setDirectUserSearchLoading(false)
        })
    }, 250)

    return () => {
      active = false
      window.clearTimeout(timer)
    }
  }, [directModalOpen, directUserQuery])

  useEffect(() => {
    const query = groupUserQuery.trim()
    if (!groupModalOpen || !query) return undefined

    let active = true
    const timer = window.setTimeout(() => {
      setGroupUserSearchLoading(true)
      apiRequest(`/api/chats/users/?q=${encodeURIComponent(query)}`)
        .then((data) => {
          if (active) setGroupUserResults(data.users)
        })
        .catch((searchError) => {
          if (active) {
            setGroupUserResults([])
            setGroupUserSearchError(searchError.message)
          }
        })
        .finally(() => {
          if (active) setGroupUserSearchLoading(false)
        })
    }, 250)

    return () => {
      active = false
      window.clearTimeout(timer)
    }
  }, [groupModalOpen, groupUserQuery])

  useEffect(() => {
    const query = groupMemberQuery.trim()
    if (!groupSettingsOpen || !query) return undefined

    let active = true
    const timer = window.setTimeout(() => {
      setGroupMemberLoading(true)
      apiRequest(`/api/chats/users/?q=${encodeURIComponent(query)}`)
        .then((data) => {
          if (active) setGroupMemberResults(data.users)
        })
        .catch((searchError) => {
          if (active) {
            setGroupMemberResults([])
            setGroupSettingsError(searchError.message)
          }
        })
        .finally(() => {
          if (active) setGroupMemberLoading(false)
        })
    }, 250)

    return () => {
      active = false
      window.clearTimeout(timer)
    }
  }, [groupSettingsOpen, groupMemberQuery])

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
        if (active) {
          setMessages(data.messages)
          setConversations((current) => current.map((conversation) => (
            conversation.id === conversationId
              ? { ...conversation, unread_count: 0 }
              : conversation
          )))
        }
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
      } else if (payload.type === 'message_updated' && active) {
        setMessages((current) => current.map((message) => (
          message.id === payload.message.id ? payload.message : message
        )))
      } else if (payload.type === 'message_deleted' && active) {
        setMessages((current) => current.filter(
          (message) => message.id !== payload.message_id,
        ))
      }
    }
    return () => {
      active = false
      window.clearInterval(poll)
      socket.close()
    }
  }, [conversationId])

  const activeConversation = conversations.find((item) => item.id === conversationId)
  const availableGroupUsers = groupUserResults.filter(
    (user) => !selectedGroupUsers.some((selected) => selected.id === user.id),
  )

  function showMessageMenu(message, event) {
    event.preventDefault()
    const bounds = event.currentTarget.getBoundingClientRect()
    const left = Math.max(
      8,
      Math.min(event.clientX || bounds.right, window.innerWidth - 228),
    )
    const top = Math.max(
      8,
      Math.min(event.clientY || bounds.bottom, window.innerHeight - 320),
    )
    setMessageMenu({ message, left, top })
  }

  function replaceMessage(updatedMessage) {
    setMessages((current) => current.map((message) => (
      message.id === updatedMessage.id ? updatedMessage : message
    )))
    setConversations((current) => current.map((conversation) => (
      conversation.id === conversationId
      && conversation.last_message?.id === updatedMessage.id
        ? { ...conversation, last_message: updatedMessage }
        : conversation
    )))
  }

  async function toggleReaction(message, emoji) {
    setError('')
    const currentReaction = message.reactions.find(
      (reaction) => reaction.emoji === emoji,
    )
    const reacted = !currentReaction?.users.includes(viewerUsername)
    try {
      const data = await apiRequest(
        `/api/chats/${conversationId}/messages/${message.id}/reactions/`,
        { method: 'POST', body: JSON.stringify({ emoji, reacted }) },
      )
      replaceMessage(data.message)
      setMessageMenu(null)
    } catch (actionError) {
      setError(actionError.message)
    }
  }

  async function removeMessage(message, scope) {
    setError('')
    try {
      if (scope === 'everyone') {
        await apiRequest(
          `/api/chats/${conversationId}/messages/${message.id}/`,
          { method: 'DELETE' },
        )
        setMessages((current) => current.filter((item) => item.id !== message.id))
      } else {
        await apiRequest(
          `/api/chats/${conversationId}/messages/${message.id}/hide/`,
          { method: 'POST' },
        )
        setMessages((current) => current.filter((item) => item.id !== message.id))
      }
      setMessageMenu(null)
      const data = await apiRequest('/api/chats/')
      setConversations(data.conversations)
    } catch (actionError) {
      setError(actionError.message)
    }
  }

  async function saveMessageEdit(event) {
    event.preventDefault()
    if (!editingMessageId) return
    setError('')
    try {
      const data = await apiRequest(
        `/api/chats/${conversationId}/messages/${editingMessageId}/`,
        { method: 'PATCH', body: JSON.stringify({ text: editText }) },
      )
      replaceMessage(data.message)
      setEditingMessageId(null)
      setEditText('')
    } catch (actionError) {
      setError(actionError.message)
    }
  }

  async function forwardSelectedMessage(event) {
    event.preventDefault()
    if (!forwardMessage || !forwardConversationId) return
    setError('')
    try {
      await apiRequest(
        `/api/chats/${conversationId}/messages/${forwardMessage.id}/forward/`,
        {
          method: 'POST',
          body: JSON.stringify({ conversation_id: Number(forwardConversationId) }),
        },
      )
      setForwardMessage(null)
      setForwardConversationId('')
      const data = await apiRequest('/api/chats/')
      setConversations(data.conversations)
    } catch (actionError) {
      setError(actionError.message)
    }
  }

  async function searchGifs(event) {
    event.preventDefault()
    setGifError('')
    setGifLoading(true)
    try {
      const data = await apiRequest(
        `/api/chats/gifs/?q=${encodeURIComponent(gifQuery.trim())}`,
      )
      setGifs(data.gifs)
    } catch (searchError) {
      setGifError(searchError.message)
      setGifs([])
    } finally {
      setGifLoading(false)
    }
  }

  async function startConversation(event, kind) {
    event.preventDefault()
    setError('')
    try {
      const body = kind === 'direct'
        ? { kind, username: selectedDirectUser?.username || '' }
        : {
            kind,
            name: chatName.trim(),
            participants: selectedGroupUsers.map((user) => user.username),
          }
      const result = await apiRequest('/api/chats/', {
        method: 'POST',
        body: JSON.stringify(body),
      })
      window.location.href = `/chats/?conversation=${result.conversation.id}`
    } catch (actionError) {
      if (kind === 'group') setGroupUserSearchError(actionError.message)
      else setDirectUserSearchError(actionError.message)
    }
  }

  function openDirectModal() {
    setDirectUserQuery('')
    setDirectUserResults([])
    setDirectUserSearchError('')
    setDirectUserSearchLoading(false)
    setSelectedDirectUser(null)
    setDirectModalOpen(true)
  }

  function selectDirectUser(user) {
    setSelectedDirectUser(user)
    setDirectUserQuery('')
    setDirectUserResults([])
    setDirectUserSearchError('')
  }

  function applyDirectChatInfo(chat) {
    setDirectChatInfo(chat)
    setConversations((current) => current.map((conversation) => (
      conversation.id === chat.id
        ? { ...conversation, avatar_url: chat.avatar_url, is_muted: chat.is_muted }
        : conversation
    )))
  }

  async function openChatSettings() {
    if (!activeConversation) return
    setGroupSettingsOpen(true)
    setGroupSettingsLoading(true)
    setGroupSettingsError('')
    setGroupInfo(null)
    setDirectChatInfo(null)
    setGroupMemberQuery('')
    setGroupMemberResults([])
    setGroupMemberLoading(false)
    setGroupAvatarFile(null)
    try {
      const data = await apiRequest(
        `/api/chats/${activeConversation.id}/settings/`,
      )
      if (activeConversation.kind === 'group') applyGroupInfo(data.group)
      else applyDirectChatInfo(data.chat)
    } catch (loadError) {
      setGroupSettingsError(loadError.message)
    } finally {
      setGroupSettingsLoading(false)
    }
  }

  function openGroupModal() {
    setChatName('')
    setGroupUserQuery('')
    setGroupUserResults([])
    setGroupUserSearchError('')
    setGroupUserSearchLoading(false)
    setSelectedGroupUsers([])
    setGroupModalOpen(true)
  }

  function selectGroupUser(user) {
    setSelectedGroupUsers((current) => (
      current.some((selected) => selected.id === user.id) || current.length >= 19
        ? current
        : [...current, user]
    ))
    setGroupUserQuery('')
    setGroupUserResults([])
    setGroupUserSearchError('')
  }

  function applyGroupInfo(group) {
    setGroupInfo(group)
    setGroupNameDraft(group.name)
    setConversations((current) => current.map((conversation) => (
      conversation.id === group.id
        ? {
            ...conversation,
            name: group.name,
            avatar_url: group.avatar_url,
            is_muted: group.is_muted,
            participants: group.members
              .filter((member) => !member.is_viewer)
              .map((member) => member.username),
          }
        : conversation
    )))
  }

  async function saveGroupSettings(event) {
    event.preventDefault()
    if (!groupInfo) return
    setGroupSettingsSaving(true)
    setGroupSettingsError('')
    const formData = new FormData()
    formData.append('name', groupNameDraft)
    if (groupAvatarFile) formData.append('avatar', groupAvatarFile)
    try {
      const data = await apiRequest(
        `/api/chats/${groupInfo.id}/settings/`,
        { method: 'PATCH', body: formData },
      )
      applyGroupInfo(data.group)
      setGroupAvatarFile(null)
      if (groupAvatarInput.current) groupAvatarInput.current.value = ''
    } catch (saveError) {
      setGroupSettingsError(saveError.message)
    } finally {
      setGroupSettingsSaving(false)
    }
  }

  async function toggleChatMute() {
    const currentInfo = activeConversation?.kind === 'group'
      ? groupInfo
      : directChatInfo
    if (!currentInfo) return
    setGroupSettingsError('')
    try {
      const data = await apiRequest(
        `/api/chats/${currentInfo.id}/settings/`,
        {
          method: 'PATCH',
          body: JSON.stringify({ muted: !currentInfo.is_muted }),
        },
      )
      if (activeConversation.kind === 'group') applyGroupInfo(data.group)
      else applyDirectChatInfo(data.chat)
    } catch (muteError) {
      setGroupSettingsError(muteError.message)
    }
  }

  async function addGroupMember(user) {
    if (!groupInfo) return
    setGroupSettingsError('')
    try {
      const data = await apiRequest(
        `/api/chats/${groupInfo.id}/settings/`,
        {
          method: 'POST',
          body: JSON.stringify({ participants: [user.username] }),
        },
      )
      applyGroupInfo(data.group)
      setGroupMemberQuery('')
      setGroupMemberResults([])
    } catch (addError) {
      setGroupSettingsError(addError.message)
    }
  }

  async function leaveGroup() {
    if (!groupInfo || !window.confirm('Leave this group chat?')) return
    setGroupSettingsError('')
    try {
      await apiRequest(
        `/api/chats/${groupInfo.id}/settings/`,
        { method: 'DELETE' },
      )
      setConversations((current) => current.filter(
        (conversation) => conversation.id !== groupInfo.id,
      ))
      setGroupSettingsOpen(false)
      window.location.href = '/chats/'
    } catch (leaveError) {
      setGroupSettingsError(leaveError.message)
    }
  }

  async function sendMessage(event) {
    event.preventDefault()
    setError('')
    const formData = new FormData()
    formData.append('text', messageText)
    if (attachment) formData.append('attachment', attachment)
    if (replyTarget) formData.append('reply_to', String(replyTarget.id))
    if (selectedGif) formData.append('gif_url', selectedGif.url)
    try {
      const result = await apiRequest(
        `/api/chats/${conversationId}/messages/`,
        { method: 'POST', body: formData },
      )
      setMessages((current) => mergeMessages(current, [result.message]))
      setMessageText('')
      setReplyTarget(null)
      setAttachment(null)
      setSelectedGif(null)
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
        <SiteNavigation>
          <a href="/communities/">Communities</a>
          <a href="/chats/">Chats</a>
          <NotificationsLink authenticated={Boolean(viewerUsername)} />
          <a href="/">News feed</a>
        </SiteNavigation>
      </header>
      <div className="section-heading chat-page-heading">
        <div>
          <h1>Messages</h1>
          <p className="muted">Private and group conversations.</p>
        </div>
        {activeConversation && <span className="connection-indicator">{connectionStatus}</span>}
      </div>
      {error && <p className="notice notice-error" role="alert">{error}</p>}
      <div className={activeConversation ? 'chat-layout has-active-conversation' : 'chat-layout'}>
        <aside className="content-card chat-sidebar">
          <div className="chat-start-forms">
            <button
              className="button button-outline"
              onClick={openDirectModal}
              type="button"
            >
              New direct chat
            </button>
            <button
              className="button button-primary"
              onClick={openGroupModal}
              type="button"
            >
              New group chat
            </button>
          </div>
          <h2>Your conversations</h2>
          {loading ? (
            <p className="muted">Loading…</p>
          ) : conversations.length ? (
            <div className="conversation-list">
              {conversations.map((conversation) => (
                <a
                  className={[
                    'conversation-link',
                    conversation.id === conversationId && 'is-active',
                    conversation.unread_count > 0 && !conversation.is_muted && 'has-unread',
                  ].filter(Boolean).join(' ')}
                  href={`/chats/?conversation=${conversation.id}`}
                  key={conversation.id}
                >
                  <strong>{conversation.name}</strong>
                  <span>{conversation.last_message?.text || conversation.last_message?.attachment_name || 'No messages yet'}</span>
                  {conversation.unread_count > 0 && !conversation.is_muted && (
                    <span className="unread-chat-badge">
                      {conversation.unread_count} unread
                    </span>
                  )}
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
              <a className="chat-mobile-back" href="/chats/">
                ← All conversations
              </a>
              <div className="chat-panel-heading">
                {activeConversation.kind === 'group' ? (
                  <button
                    className="chat-group-heading"
                    onClick={openChatSettings}
                    type="button"
                    aria-label={`Open ${activeConversation.name} group settings`}
                  >
                    {activeConversation.avatar_url ? (
                      <img src={activeConversation.avatar_url} alt="" />
                    ) : (
                      <span className="chat-group-avatar-placeholder" aria-hidden="true">
                        {activeConversation.name.slice(0, 1).toUpperCase()}
                      </span>
                    )}
                    <span className="chat-group-heading-copy">
                      <strong>{activeConversation.name}</strong>
                      <small>
                        {activeConversation.participants.length + 1} members · Group chat
                      </small>
                    </span>
                  </button>
                ) : (
                  <div className="chat-direct-heading">
                    <a
                      className="chat-direct-person"
                      href={`/profiles/${encodeURIComponent(activeConversation.participants[0] || activeConversation.name)}/`}
                    >
                      {activeConversation.avatar_url ? (
                        <img src={activeConversation.avatar_url} alt="" />
                      ) : (
                        <span className="chat-group-avatar-placeholder" aria-hidden="true">
                          {activeConversation.name.slice(0, 1).toUpperCase()}
                        </span>
                      )}
                      <span className="chat-group-heading-copy">
                        <strong>{activeConversation.name}</strong>
                        <small>Direct message</small>
                      </span>
                    </a>
                    <button
                      className="button button-outline chat-info-button"
                      onClick={openChatSettings}
                      type="button"
                    >
                      Chat info
                    </button>
                  </div>
                )}
              </div>
              <div className="message-list" aria-live="polite">
                {messages.map((message) => (
                  <article
                    className={message.sender === viewerUsername ? 'chat-message is-mine' : 'chat-message'}
                    key={message.id}
                    onContextMenu={(event) => showMessageMenu(message, event)}
                  >
                    <div className="message-meta">
                      <strong>
                        {activeConversation.kind === 'direct' && message.sender !== viewerUsername ? (
                          <a href={`/profiles/${encodeURIComponent(message.sender)}/`}>
                            {message.sender}
                          </a>
                        ) : message.sender}
                      </strong>
                      <time dateTime={message.created_at}>{new Date(message.created_at).toLocaleString()}</time>
                    </div>
                    <button
                      className="message-menu-trigger"
                      type="button"
                      aria-label={`Actions for message from ${message.sender}`}
                      onClick={(event) => showMessageMenu(message, event)}
                    >
                      ⋯
                    </button>
                    {message.forwarded_from && (
                      <p className="forwarded-label">
                        Forwarded from {message.forwarded_from}
                      </p>
                    )}
                    {message.reply_to && (
                      <blockquote className="message-reply-preview">
                        <strong>{message.reply_to.sender}</strong>
                        <span>
                          {message.reply_to.text
                            || message.reply_to.attachment_name
                            || (message.reply_to.gif_url ? 'GIF' : 'Message')}
                        </span>
                      </blockquote>
                    )}
                    {editingMessageId === message.id ? (
                      <form className="message-edit-form" onSubmit={saveMessageEdit}>
                        <textarea
                          aria-label="Edit message"
                          value={editText}
                          onChange={(event) => setEditText(event.target.value)}
                          maxLength="5000"
                          autoFocus
                        />
                        <div>
                          <button className="button button-primary">Save</button>
                          <button
                            className="button button-outline"
                            type="button"
                            onClick={() => setEditingMessageId(null)}
                          >
                            Cancel
                          </button>
                        </div>
                      </form>
                    ) : (
                      message.text && <p>{message.text}</p>
                    )}
                    {message.edited_at && <small className="message-edited-label">edited</small>}
                    {message.gif_url && (
                      <ImagePreview
                        className="message-gif"
                        src={message.gif_url}
                        alt="GIF"
                        referrerPolicy="no-referrer"
                      />
                    )}
                    {message.attachment_url && (
                      message.attachment_type.startsWith('image/') ? (
                        <ImagePreview
                          className="chat-attachment-image"
                          src={message.attachment_url}
                          alt={message.attachment_name}
                        />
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
                    {message.reactions.length > 0 && (
                      <div className="message-reactions" aria-label="Message reactions">
                        {message.reactions.map((reaction) => (
                          <button
                            className={reaction.users.includes(viewerUsername) ? 'message-reaction is-selected' : 'message-reaction'}
                            key={reaction.emoji}
                            type="button"
                            aria-label={`${reaction.emoji}, ${reaction.count} reactions`}
                            onClick={() => toggleReaction(message, reaction.emoji)}
                          >
                            {reaction.emoji} {reaction.count}
                          </button>
                        ))}
                      </div>
                    )}
                  </article>
                ))}
                {!messages.length && <p className="empty-state">Send the first message.</p>}
              </div>
              {messageMenu && (
                <div
                  className="message-menu-backdrop"
                  onClick={() => setMessageMenu(null)}
                  onContextMenu={(event) => event.preventDefault()}
                >
                  <div
                    className="message-context-menu"
                    style={{ left: messageMenu.left, top: messageMenu.top }}
                    onClick={(event) => event.stopPropagation()}
                  >
                    <div className="message-menu-reactions">
                      {['👍', '❤️', '😂', '😮', '😢', '🔥'].map((emoji) => (
                        <button
                          key={emoji}
                          type="button"
                          aria-label={`React with ${emoji}`}
                          onClick={() => toggleReaction(messageMenu.message, emoji)}
                        >
                          {emoji}
                        </button>
                      ))}
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        setReplyTarget(messageMenu.message)
                        setMessageMenu(null)
                      }}
                    >
                      Reply
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setForwardMessage(messageMenu.message)
                        setForwardConversationId('')
                        setMessageMenu(null)
                      }}
                    >
                      Forward
                    </button>
                    {messageMenu.message.sender === viewerUsername && (
                      <>
                        <button
                          type="button"
                          onClick={() => {
                            setEditingMessageId(messageMenu.message.id)
                            setEditText(messageMenu.message.text)
                            setMessageMenu(null)
                          }}
                        >
                          Edit
                        </button>
                        <button
                          className="message-menu-danger"
                          type="button"
                          onClick={() => removeMessage(messageMenu.message, 'everyone')}
                        >
                          Delete for everyone
                        </button>
                      </>
                    )}
                    <button
                      className="message-menu-danger"
                      type="button"
                      onClick={() => removeMessage(messageMenu.message, 'self')}
                    >
                      Delete for me
                    </button>
                  </div>
                </div>
              )}
              {forwardMessage && (
                <form className="forward-message-form" onSubmit={forwardSelectedMessage}>
                  <label>
                    Forward to
                    <select
                      value={forwardConversationId}
                      onChange={(event) => setForwardConversationId(event.target.value)}
                      required
                    >
                      <option value="">Select a conversation</option>
                      {conversations.map((conversation) => (
                        <option key={conversation.id} value={conversation.id}>
                          {conversation.name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <button className="button button-primary">Forward message</button>
                  <button
                    className="button button-outline"
                    type="button"
                    onClick={() => setForwardMessage(null)}
                  >
                    Cancel
                  </button>
                </form>
              )}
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
                {selectedGif && (
                  <div className="selected-gif">
                    <img
                      src={selectedGif.preview_url}
                      alt="Selected GIF"
                      referrerPolicy="no-referrer"
                    />
                    <button
                      className="text-button"
                      type="button"
                      onClick={() => setSelectedGif(null)}
                    >
                      Remove GIF
                    </button>
                  </div>
                )}
                {replyTarget && (
                  <div className="reply-compose-preview">
                    <div>
                      <strong>Replying to {replyTarget.sender}</strong>
                      <span>
                        {replyTarget.text
                          || replyTarget.attachment_name
                          || (replyTarget.gif_url ? 'GIF' : 'Message')}
                      </span>
                    </div>
                    <button
                      className="text-button"
                      type="button"
                      aria-label="Cancel reply"
                      onClick={() => setReplyTarget(null)}
                    >
                      Cancel
                    </button>
                  </div>
                )}
                {gifPickerOpen && (
                  <div className="gif-picker">
                    <div className="gif-search-form">
                      <input
                        aria-label="Search GIFs"
                        value={gifQuery}
                        onChange={(event) => setGifQuery(event.target.value)}
                        placeholder="Search GIFs…"
                        maxLength="80"
                        onKeyDown={(event) => {
                          if (event.key === 'Enter' && gifQuery.trim()) {
                            searchGifs(event)
                          }
                        }}
                      />
                      <button
                        className="button button-primary"
                        type="button"
                        disabled={gifLoading || !gifQuery.trim()}
                        onClick={searchGifs}
                      >
                        {gifLoading ? 'Searching…' : 'Search'}
                      </button>
                    </div>
                    {gifError && <p className="notice notice-error" role="alert">{gifError}</p>}
                    <div className="gif-results">
                      {gifs.map((gif) => (
                        <button
                          key={gif.id || gif.url}
                          type="button"
                          title={gif.title}
                          onClick={() => {
                            setSelectedGif(gif)
                            setGifPickerOpen(false)
                            setAttachment(null)
                            if (attachmentInput.current) attachmentInput.current.value = ''
                          }}
                        >
                          <img
                            src={gif.preview_url}
                            alt={gif.title}
                            loading="lazy"
                            referrerPolicy="no-referrer"
                          />
                        </button>
                      ))}
                    </div>
                    {!gifLoading && !gifError && gifs.length === 0 && (
                      <p className="muted">Search GIPHY to find a GIF.</p>
                    )}
                    <small className="gif-attribution">Powered by GIPHY</small>
                  </div>
                )}
                <div className="message-compose-row">
                  <label className="attachment-picker">
                    <span aria-label="Attach a file">＋</span>
                    <input
                      ref={attachmentInput}
                      type="file"
                      accept=".7z,.avi,.csv,.doc,.docx,.gif,.jpeg,.jpg,.m4v,.mkv,.mov,.mp3,.mp4,.pdf,.png,.ppt,.pptx,.txt,.webm,.webp,.xls,.xlsx,.zip"
                      onChange={(event) => {
                        setAttachment(event.target.files?.[0] || null)
                        if (event.target.files?.[0]) setSelectedGif(null)
                      }}
                    />
                  </label>
                  <button
                    className="gif-picker-toggle"
                    type="button"
                    aria-expanded={gifPickerOpen}
                    onClick={() => setGifPickerOpen((open) => !open)}
                  >
                    GIF
                  </button>
                  <input
                    aria-label="Message"
                    value={messageText}
                    onChange={(event) => setMessageText(event.target.value)}
                    placeholder="Write a message…"
                    maxLength="5000"
                  />
                  <button
                    className="button button-primary"
                    disabled={!messageText.trim() && !attachment && !selectedGif}
                  >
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
      {directModalOpen && (
        <div
          className="modal-backdrop"
          onClick={(event) => {
            if (event.target === event.currentTarget) setDirectModalOpen(false)
          }}
        >
          <section
            className="content-card composer-modal group-chat-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="direct-chat-title"
          >
            <div className="modal-heading">
              <h2 id="direct-chat-title">New direct chat</h2>
              <button
                className="text-button"
                onClick={() => setDirectModalOpen(false)}
                type="button"
                aria-label="Close direct chat dialog"
              >
                Close
              </button>
            </div>
            <form className="social-form" onSubmit={(event) => startConversation(event, 'direct')}>
              <label>
                Find a person
                <input
                  autoComplete="off"
                  placeholder="@username"
                  value={directUserQuery}
                  onChange={(event) => {
                    setDirectUserQuery(event.target.value)
                    setDirectUserResults([])
                    setDirectUserSearchError('')
                    setDirectUserSearchLoading(Boolean(event.target.value.trim()))
                    setSelectedDirectUser(null)
                  }}
                />
              </label>
              {directUserSearchLoading && <p className="muted">Searching…</p>}
              {directUserSearchError && (
                <p className="notice notice-error" role="alert">{directUserSearchError}</p>
              )}
              {directUserQuery.trim() && !directUserSearchLoading && !directUserSearchError && (
                <div className="group-user-results" role="group" aria-label="Matching users">
                  {directUserResults.map((user) => (
                    <button
                      className="group-user-result"
                      key={user.id}
                      onClick={() => selectDirectUser(user)}
                      type="button"
                    >
                      {user.avatar_url ? (
                        <img
                          className="group-user-avatar"
                          src={user.avatar_url}
                          alt=""
                          loading="lazy"
                        />
                      ) : (
                        <span className="group-user-avatar group-user-avatar-placeholder" aria-hidden="true">
                          {user.username.slice(0, 1).toUpperCase()}
                        </span>
                      )}
                      <span>@{user.username}</span>
                    </button>
                  ))}
                  {!directUserResults.length && <span className="muted">No users found.</span>}
                </div>
              )}
              {selectedDirectUser && (
                <div className="group-settings-member">
                  {selectedDirectUser.avatar_url ? (
                    <img src={selectedDirectUser.avatar_url} alt="" />
                  ) : (
                    <span className="group-settings-member-placeholder" aria-hidden="true">
                      {selectedDirectUser.username.slice(0, 1).toUpperCase()}
                    </span>
                  )}
                  <span>@{selectedDirectUser.username}</span>
                  <button
                    className="text-button"
                    onClick={() => setSelectedDirectUser(null)}
                    type="button"
                  >
                    Change
                  </button>
                </div>
              )}
              <div className="group-chat-modal-actions">
                <button
                  className="button button-outline"
                  onClick={() => setDirectModalOpen(false)}
                  type="button"
                >
                  Cancel
                </button>
                <button
                  className="button button-primary"
                  disabled={!selectedDirectUser}
                >
                  Start chat
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
      {groupModalOpen && (
        <div
          className="modal-backdrop"
          onClick={(event) => {
            if (event.target === event.currentTarget) setGroupModalOpen(false)
          }}
        >
          <section
            className="content-card composer-modal group-chat-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="group-chat-title"
          >
            <div className="modal-heading">
              <h2 id="group-chat-title">Create a group chat</h2>
              <button
                className="text-button"
                onClick={() => setGroupModalOpen(false)}
                type="button"
                aria-label="Close group chat dialog"
              >
                Close
              </button>
            </div>
            <form className="social-form" onSubmit={(event) => startConversation(event, 'group')}>
              <label>
                Group name <span className="muted">(optional)</span>
                <input
                  maxLength={100}
                  value={chatName}
                  onChange={(event) => setChatName(event.target.value)}
                  placeholder="Name your group"
                />
              </label>
              <label>
                Add people
                <input
                  autoComplete="off"
                  placeholder="@username"
                  value={groupUserQuery}
                  onChange={(event) => {
                    setGroupUserQuery(event.target.value)
                    setGroupUserResults([])
                    setGroupUserSearchError('')
                    setGroupUserSearchLoading(Boolean(event.target.value.trim()))
                  }}
                />
              </label>
              {groupUserSearchLoading && <p className="muted">Searching…</p>}
              {groupUserSearchError && (
                <p className="notice notice-error" role="alert">{groupUserSearchError}</p>
              )}
              {groupUserQuery.trim() && !groupUserSearchLoading && !groupUserSearchError && (
                <div className="group-user-results" role="group" aria-label="Matching users">
                  {availableGroupUsers.map((user) => (
                    <button
                      className="group-user-result"
                      key={user.id}
                      onClick={() => selectGroupUser(user)}
                      type="button"
                      disabled={selectedGroupUsers.length >= 19}
                    >
                      {user.avatar_url ? (
                        <img
                          className="group-user-avatar"
                          src={user.avatar_url}
                          alt=""
                          loading="lazy"
                        />
                      ) : (
                        <span className="group-user-avatar group-user-avatar-placeholder" aria-hidden="true">
                          {user.username.slice(0, 1).toUpperCase()}
                        </span>
                      )}
                      <span>@{user.username}</span>
                    </button>
                  ))}
                  {!availableGroupUsers.length && <span className="muted">No other users found.</span>}
                </div>
              )}
              {selectedGroupUsers.length > 0 && (
                <div className="group-user-chips" aria-label="Selected participants">
                  {selectedGroupUsers.map((user) => (
                    <span className="group-user-chip" key={user.id}>
                      @{user.username}
                      <button
                        type="button"
                        aria-label={`Remove @${user.username}`}
                        onClick={() => setSelectedGroupUsers((current) => (
                          current.filter((selected) => selected.id !== user.id)
                        ))}
                      >
                        ×
                      </button>
                    </span>
                  ))}
                </div>
              )}
              <p className="muted">
                Choose at least 1 person. You can add up to 19.
                {selectedGroupUsers.length >= 19 && ' Maximum reached.'}
              </p>
              <div className="group-chat-modal-actions">
                <button
                  className="button button-outline"
                  onClick={() => setGroupModalOpen(false)}
                  type="button"
                >
                  Cancel
                </button>
                <button
                  className="button button-primary"
                  disabled={selectedGroupUsers.length < 1}
                >
                  Create group chat
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
      {groupSettingsOpen && activeConversation && (
        <div
          className="modal-backdrop"
          onClick={(event) => {
            if (event.target === event.currentTarget) setGroupSettingsOpen(false)
          }}
        >
          <section
            className="content-card group-settings-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="chat-settings-title"
          >
            <div className="modal-heading">
              <h2 id="chat-settings-title">
                {activeConversation.kind === 'group' ? 'Group info' : 'Chat info'}
              </h2>
              <button
                className="text-button"
                onClick={() => setGroupSettingsOpen(false)}
                type="button"
                aria-label="Close chat information"
              >
                Close
              </button>
            </div>
            {groupSettingsLoading ? (
              <p className="muted">Loading chat information…</p>
            ) : activeConversation.kind === 'group' && groupInfo ? (
              <>
                <div className="group-settings-profile">
                  {groupInfo.avatar_url ? (
                    <img src={groupInfo.avatar_url} alt="" />
                  ) : (
                    <span className="group-settings-avatar-placeholder" aria-hidden="true">
                      {groupInfo.name.slice(0, 1).toUpperCase()}
                    </span>
                  )}
                  <h3>{groupInfo.name}</h3>
                  <p>{groupInfo.member_count} members</p>
                </div>
                <div className="group-settings-actions">
                  <button
                    className="button button-outline"
                    type="button"
                    aria-pressed={groupInfo.is_muted}
                    onClick={toggleChatMute}
                  >
                    {groupInfo.is_muted ? 'Unmute chat' : 'Mute chat'}
                  </button>
                </div>
                {groupSettingsError && (
                  <p className="notice notice-error" role="alert">{groupSettingsError}</p>
                )}
                <form className="group-settings-form" onSubmit={saveGroupSettings}>
                  <label>
                    Group name
                    <input
                      value={groupNameDraft}
                      maxLength={100}
                      required
                      onChange={(event) => setGroupNameDraft(event.target.value)}
                    />
                  </label>
                  <label>
                    Group photo
                    <input
                      ref={groupAvatarInput}
                      type="file"
                      accept="image/*"
                      onChange={(event) => setGroupAvatarFile(event.target.files?.[0] || null)}
                    />
                  </label>
                  {groupAvatarFile && (
                    <span className="muted">Selected: {groupAvatarFile.name}</span>
                  )}
                  <button
                    className="button button-primary"
                    disabled={groupSettingsSaving}
                  >
                    {groupSettingsSaving ? 'Saving…' : 'Save group settings'}
                  </button>
                </form>
                <SharedContentSummary sharedContent={groupInfo.shared_content} />
                <section className="group-settings-members">
                  <div className="group-settings-section-heading">
                    <h3>Members</h3>
                    <span>{groupInfo.member_count}</span>
                  </div>
                  <label className="group-member-search">
                    Add members
                    <input
                      autoComplete="off"
                      placeholder="@username"
                      disabled={groupInfo.member_count >= 20}
                      value={groupMemberQuery}
                      onChange={(event) => {
                        setGroupMemberQuery(event.target.value)
                        setGroupMemberResults([])
                        setGroupSettingsError('')
                        setGroupMemberLoading(Boolean(event.target.value.trim()))
                      }}
                    />
                  </label>
                  {groupInfo.member_count >= 20 && (
                    <p className="muted">This group has reached its 20-member limit.</p>
                  )}
                  {groupMemberLoading && <p className="muted">Searching…</p>}
                  {groupMemberQuery.trim()
                    && !groupMemberLoading
                    && !groupSettingsError
                    && (
                      <div className="group-user-results" role="group" aria-label="Users to add">
                        {groupMemberResults
                          .filter((user) => !groupInfo.members.some(
                            (member) => member.username === user.username,
                          ))
                          .map((user) => (
                            <button
                              className="group-user-result"
                              key={user.id}
                              type="button"
                              disabled={groupInfo.member_count >= 20}
                              onClick={() => addGroupMember(user)}
                            >
                              {user.avatar_url ? (
                                <img className="group-user-avatar" src={user.avatar_url} alt="" />
                              ) : (
                                <span className="group-user-avatar group-user-avatar-placeholder" aria-hidden="true">
                                  {user.username.slice(0, 1).toUpperCase()}
                                </span>
                              )}
                              <span>@{user.username}</span>
                              <span className="group-member-add-label">Add</span>
                            </button>
                          ))}
                        {!groupMemberResults.some((user) => !groupInfo.members.some(
                          (member) => member.username === user.username,
                        )) && (
                          <span className="muted">No new members found.</span>
                        )}
                      </div>
                    )}
                  <div className="group-settings-member-list">
                    {groupInfo.members.map((member) => (
                      <div className="group-settings-member" key={member.id}>
                        {member.avatar_url ? (
                          <img src={member.avatar_url} alt="" />
                        ) : (
                          <span className="group-settings-member-placeholder" aria-hidden="true">
                            {member.username.slice(0, 1).toUpperCase()}
                          </span>
                        )}
                        <span>
                          @{member.username}
                          {member.is_viewer && <small>you</small>}
                        </span>
                      </div>
                    ))}
                  </div>
                </section>
                <button
                  className="button button-outline action-button-danger group-leave-button"
                  type="button"
                  onClick={leaveGroup}
                >
                  Leave group
                </button>
              </>
            ) : activeConversation.kind === 'direct' && directChatInfo ? (
              <>
                <div className="group-settings-profile">
                  {directChatInfo.avatar_url ? (
                    <img src={directChatInfo.avatar_url} alt="" />
                  ) : (
                    <span className="group-settings-avatar-placeholder" aria-hidden="true">
                      {directChatInfo.username.slice(0, 1).toUpperCase()}
                    </span>
                  )}
                  <h3>
                    <a href={`/profiles/${encodeURIComponent(directChatInfo.username)}/`}>
                      @{directChatInfo.username}
                    </a>
                  </h3>
                  <p>Direct chat</p>
                </div>
                <div className="group-settings-actions">
                  <button
                    className="button button-outline"
                    type="button"
                    aria-pressed={directChatInfo.is_muted}
                    onClick={toggleChatMute}
                  >
                    {directChatInfo.is_muted ? 'Unmute chat' : 'Mute chat'}
                  </button>
                  <a
                    className="button button-outline"
                    href={`/profiles/${encodeURIComponent(directChatInfo.username)}/`}
                  >
                    View profile
                  </a>
                </div>
                {groupSettingsError && (
                  <p className="notice notice-error" role="alert">{groupSettingsError}</p>
                )}
                <SharedContentSummary sharedContent={directChatInfo.shared_content} />
              </>
            ) : groupSettingsError ? (
              <p className="notice notice-error" role="alert">{groupSettingsError}</p>
            ) : null}
          </section>
        </div>
      )}
    </main>
  )
}

function App() {
  if (window.location.pathname === '/notifications' || window.location.pathname === '/notifications/') {
    return <NotificationsPage />
  }
  if (window.location.pathname === '/admin-tools' || window.location.pathname === '/admin-tools/') {
    return <AdminPage />
  }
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
