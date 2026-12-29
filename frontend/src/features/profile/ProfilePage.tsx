import { useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { MissingIndicator } from '../../shared/components/MissingIndicator'
import { useAuth } from '../auth/auth-context'
import type { UserRanking } from '../rankings/types'
import { DefaultAvatar } from './components/DefaultAvatar'
import { ProfileRatingSection } from './ProfileRatingSection'
import { ProfileRatingSummary } from './ProfileRatingSummary'
import { RecentWorkoutsCard } from './RecentWorkoutsCard'
import { republicLabel } from './regionFormat'
import './profile.css'
import './profile-dashboard.css'

interface ProfileLocationState {
  saved?: unknown
}

function formatDate(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return value
  }
  return new Intl.DateTimeFormat('ru-RU', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  }).format(date)
}

function ProfileValue({ value }: { value: string | null | undefined }) {
  if (value?.trim()) {
    return <>{value}</>
  }
  return (
    <span className="profile-missing-value">
      <span>Не указано</span>
      <MissingIndicator />
    </span>
  )
}

function formatRegion(
  region: string | null | undefined,
  republic: string | null | undefined,
): string | null {
  const parts = [region?.trim(), republic?.trim() ? republicLabel(republic) : null]
    .filter((value): value is string => Boolean(value))
  return parts.length > 0 ? parts.join(', ') : null
}

export function ProfilePage() {
  const { user, profile } = useAuth()
  const location = useLocation()
  const [ranking, setRanking] = useState<UserRanking | null>(null)
  const saved =
    (location.state as ProfileLocationState | null)?.saved === true

  if (!user) {
    return null
  }

  const hasProfileInfo = Boolean(
    profile?.country ||
      profile?.region ||
      profile?.republic ||
      profile?.city ||
      profile?.time_zone ||
      profile?.first_name ||
      profile?.last_name ||
      profile?.middle_name,
  )
  const fullName =
    [profile?.last_name, profile?.first_name, profile?.middle_name]
      .filter((part): part is string => Boolean(part))
      .join(' ') || null
  const visibleRanking =
    ranking?.username === user.username ? ranking : null
  const titleColor = visibleRanking?.title?.color

  return (
    <div className="profile-page profile-dashboard">
      {saved ? (
        <div className="profile-notice" role="status">
          Профиль обновлён.
        </div>
      ) : null}

      <div className="profile-dashboard-grid">
        <aside className="profile-sidebar" aria-label="Профиль">
          <div className="profile-sidebar-card">
            <div className="profile-sidebar-identity">
              <div className="avatar avatar--large">
                <DefaultAvatar />
              </div>
              <p className="eyebrow">Профиль</p>
              <h1
                id="profile-title"
                style={titleColor ? { color: titleColor } : undefined}
              >
                {user.username}
              </h1>
              <p className="profile-email">{user.email}</p>
              {fullName ? (
                <p className="profile-fullname">{fullName}</p>
              ) : null}
              <Link to="/profile/edit" className="profile-edit-button">
                Редактировать профиль
              </Link>
            </div>

            {!hasProfileInfo ? (
              <div className="profile-empty">
                Профиль пока не заполнен. Добавьте информацию о себе — она
                поможет подбирать события и рейтинги.
              </div>
            ) : null}

            <section
              className="profile-sidebar-section"
              aria-labelledby="profile-info-title"
            >
              <h2 id="profile-info-title">Личная информация</h2>
              <dl className="profile-sidebar-list">
                <div>
                  <dt>ФИО</dt>
                  <dd><ProfileValue value={fullName} /></dd>
                </div>
                <div>
                  <dt>Страна</dt>
                  <dd><ProfileValue value={profile?.country} /></dd>
                </div>
                <div>
                  <dt>Регион</dt>
                  <dd>
                    <ProfileValue
                      value={formatRegion(
                        profile?.region,
                        profile?.republic,
                      )}
                    />
                  </dd>
                </div>
                <div>
                  <dt>Город</dt>
                  <dd><ProfileValue value={profile?.city} /></dd>
                </div>
                <div>
                  <dt>Часовой пояс</dt>
                  <dd><ProfileValue value={profile?.time_zone} /></dd>
                </div>
                <div>
                  <dt>Категория</dt>
                  <dd><ProfileValue value={profile?.category?.name} /></dd>
                </div>
              </dl>
            </section>

            <section
              className="profile-sidebar-section"
              aria-labelledby="account-info-title"
            >
              <h2 id="account-info-title">Аккаунт</h2>
              <dl className="profile-sidebar-list">
                <div>
                  <dt>Имя пользователя</dt>
                  <dd>{user.username}</dd>
                </div>
                <div>
                  <dt>Email</dt>
                  <dd>{user.email}</dd>
                </div>
                <div>
                  <dt>Дата регистрации</dt>
                  <dd>{formatDate(user.created_at)}</dd>
                </div>
              </dl>
            </section>
          </div>
        </aside>

        <div className="profile-main">
          <div className="profile-top-row">
            <RecentWorkoutsCard />
            <ProfileRatingSummary ranking={visibleRanking} />
          </div>
          <ProfileRatingSection
            username={user.username}
            onRankingChange={setRanking}
          />
        </div>
      </div>
    </div>
  )
}
