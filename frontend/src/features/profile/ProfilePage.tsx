import { Link, useLocation } from 'react-router-dom'
import { MissingIndicator } from '../../shared/components/MissingIndicator'
import { clientLogger } from '../../shared/logging/clientLogger'
import { useAuth } from '../auth/auth-context'
import { DefaultAvatar } from './components/DefaultAvatar'
import { republicLabel } from './regionFormat'
import './profile.css'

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
      profile?.time_zone,
  )

  return (
    <div className="profile-page">
      {saved ? (
        <div className="profile-notice" role="status">
          Профиль обновлён.
        </div>
      ) : null}

      <section className="profile-hero" aria-labelledby="profile-title">
        <div className="avatar avatar--large">
          <DefaultAvatar />
        </div>
        <div className="profile-identity">
          <p className="eyebrow">Профиль</p>
          <h1 id="profile-title">{user.username}</h1>
          <p className="profile-email">{user.email}</p>
        </div>
        <Link
          to="/profile/edit"
          className="profile-edit-button"
          onClick={() => clientLogger.info('profile.edit_opened')}
        >
          Редактировать профиль
        </Link>
      </section>

      {!hasProfileInfo ? (
        <div className="profile-empty">
          Профиль пока не заполнен. Добавьте информацию о себе — она поможет
          подбирать события и рейтинги.
        </div>
      ) : null}

      <section className="profile-card" aria-labelledby="profile-info-title">
        <div className="profile-card-heading">
          <h2 id="profile-info-title">Личная информация</h2>
        </div>
        <dl className="profile-grid">
          <div>
            <dt>Страна</dt>
            <dd><ProfileValue value={profile?.country} /></dd>
          </div>
          <div>
            <dt>Регион</dt>
            <dd>
              <ProfileValue
                value={formatRegion(profile?.region, profile?.republic)}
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
        </dl>
      </section>

      <section className="profile-card" aria-labelledby="account-info-title">
        <div className="profile-card-heading">
          <h2 id="account-info-title">Аккаунт</h2>
        </div>
        <dl className="profile-grid">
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
  )
}
