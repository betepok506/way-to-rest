import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useAuth } from '../auth/auth-context'
import { RatingPanel } from '../rankings/RatingPanel'
import { isAbortError } from '../rankings/rankingsApi'
import type { UserRanking } from '../rankings/types'
import { DefaultAvatar } from './components/DefaultAvatar'
import {
  getPublicProfile,
  publicProfileLoadMessage,
  type PublicProfile,
} from './publicProfileApi'
import './profile.css'

export function PublicProfilePage() {
  const { username } = useParams<{ username: string }>()
  const { user } = useAuth()
  const [profile, setProfile] = useState<PublicProfile | null>(null)
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading')
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)
  const [ranking, setRanking] = useState<UserRanking | null>(null)

  useEffect(() => {
    if (!username) {
      return
    }
    const controller = new AbortController()
    getPublicProfile(username, controller.signal)
      .then((result) => {
        setProfile(result)
        setStatus('ready')
      })
      .catch((loadError: unknown) => {
        if (isAbortError(loadError)) {
          return
        }
        setError(publicProfileLoadMessage(loadError))
        setStatus('error')
      })
    return () => controller.abort()
  }, [username, reloadKey])

  if (!username) {
    return (
      <div className="profile-page">
        <div className="profile-state profile-state--error" role="alert">
          Профиль участника не найден.
        </div>
      </div>
    )
  }

  const visibleProfile =
    profile?.username === username ? profile : null
  const isLoading =
    status === 'loading' ||
    (status === 'ready' && visibleProfile === null)
  const isOwnProfile = user?.username === visibleProfile?.username
  const titleColor =
    ranking !== null && ranking.username === visibleProfile?.username
      ? ranking.title?.color
      : undefined
  const location = [
    visibleProfile?.city,
    visibleProfile?.region,
    visibleProfile?.republic,
  ]
    .filter((value): value is string => Boolean(value?.trim()))
    .join(', ')

  return (
    <div className="profile-page public-profile-page">
      <div className="profile-page-top">
        <Link to="/ratings" className="back-link">
          ← К таблице лидеров
        </Link>
      </div>

      {isLoading ? (
        <div className="profile-state" role="status">
          Загружаем профиль…
        </div>
      ) : null}

      {status === 'error' ? (
        <div className="profile-state profile-state--error" role="alert">
          <p>{error}</p>
          <button
            type="button"
            className="profile-save-button"
            onClick={() => {
              setStatus('loading')
              setError(null)
              setReloadKey((value) => value + 1)
            }}
          >
            Повторить
          </button>
        </div>
      ) : null}

      {status === 'ready' && visibleProfile ? (
        <>
          <section
            className="profile-hero public-profile-hero"
            aria-labelledby="public-profile-title"
          >
            <div className="avatar avatar--large">
              <DefaultAvatar />
            </div>
            <div className="profile-identity">
              <p className="eyebrow">Публичный профиль</p>
              <h1 id="public-profile-title">
                {visibleProfile.full_name ?? visibleProfile.username}
              </h1>
              <p
                className="profile-email"
                style={titleColor ? { color: titleColor } : undefined}
              >
                @{visibleProfile.username}
              </p>
              <p className="public-profile-meta">
                {visibleProfile.category?.name ?? 'Категория не указана'}
                {location ? ` · ${location}` : ''}
              </p>
            </div>
            {isOwnProfile ? (
              <Link to="/profile/edit" className="profile-edit-button">
                Редактировать профиль
              </Link>
            ) : null}
          </section>
          <RatingPanel
            username={visibleProfile.username}
            onRankingChange={setRanking}
          />
        </>
      ) : null}
    </div>
  )
}
