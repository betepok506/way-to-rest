import { useEffect, useState } from 'react'
import { SelectField } from '../../shared/components/SelectField'
import { clientLogger } from '../../shared/logging/clientLogger'
import { logClientError } from '../../shared/logging/logError'
import { RatingChart } from './RatingChart'
import {
  formatAchievementProgress,
  formatRating,
} from './rankingFormat'
import {
  getUserRanking,
  isAbortError,
  rankingLoadMessage,
} from './rankingsApi'
import { RATING_SPORT_LABELS } from './ratingLabels'
import type { RatingSport, UserRanking } from './types'
import { WORKOUT_KIND_LABELS } from '../workouts/types'
import './rankings.css'

const KIND_OPTIONS = [
  { value: 'ALL', label: RATING_SPORT_LABELS.ALL },
  ...(
    ['RUNNING', 'GYM', 'CYCLING', 'SWIMMING', 'WALKING', 'HIKING', 'OTHER'] as const
  ).map((kind) => ({ value: kind, label: WORKOUT_KIND_LABELS[kind] })),
]

interface RatingPanelProps {
  username: string
  onRankingChange?: (ranking: UserRanking | null) => void
  showSummary?: boolean
}

export function RatingPanel({
  username,
  onRankingChange,
  showSummary = true,
}: RatingPanelProps) {
  const [kind, setKind] = useState<RatingSport>('ALL')
  const [ranking, setRanking] = useState<UserRanking | null>(null)
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading')
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    getUserRanking(
      username,
      kind === 'ALL' ? null : kind,
      controller.signal,
    )
      .then((result) => {
        setRanking(result)
        setStatus('ready')
        onRankingChange?.(result)
        clientLogger.info('ranking.profile_loaded', {
          kind: result.kind,
          achievements: result.achievements.length,
        })
      })
      .catch((loadError: unknown) => {
        if (isAbortError(loadError)) {
          return
        }
        logClientError('ranking.profile_load_failed', loadError)
        setError(rankingLoadMessage(loadError))
        setStatus('error')
        onRankingChange?.(null)
      })
    return () => controller.abort()
  }, [username, kind, reloadKey, onRankingChange])

  return (
    <section
      className="rating-panel theme-rankings"
      aria-labelledby="rating-panel-title"
    >
      <div className="rating-panel-header">
        <div>
          <p className="eyebrow">Спортивный рейтинг</p>
          <h2 id="rating-panel-title">Рейтинг участника</h2>
        </div>
        <div className="rating-panel-kind">
          <SelectField
            name="ratingKind"
            label="Вид рейтинга"
            value={kind}
            onBlur={() => undefined}
            onChange={(value) => {
              setStatus('loading')
              setError(null)
              setKind(value as RatingSport)
            }}
            options={KIND_OPTIONS}
            disabled={status === 'loading'}
          />
        </div>
      </div>

      {status === 'loading' ? (
        <div className="rating-panel-state" role="status">
          Загружаем рейтинг…
        </div>
      ) : null}

      {status === 'error' ? (
        <div className="rating-panel-state rating-panel-state--error" role="alert">
          <p>{error}</p>
          <button
            type="button"
            className="rating-button"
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

      {status === 'ready' && ranking ? (
        <>
          {showSummary ? (
            <dl className="rating-summary">
              <div>
                <dt>Баллы</dt>
                <dd>{formatRating(ranking.rating)}</dd>
              </div>
              <div>
                <dt>Место</dt>
                <dd>
                  {ranking.position !== null ? `#${ranking.position}` : '—'}
                </dd>
              </div>
              <div>
                <dt>Титул</dt>
                <dd>
                  {ranking.title ? (
                    <span
                      className="rating-title-badge"
                      style={{ color: ranking.title.color }}
                    >
                      {ranking.title.name}
                    </span>
                  ) : (
                    '—'
                  )}
                </dd>
              </div>
            </dl>
          ) : null}
          <p className="rating-panel-note">
            Баллы за последние {ranking.window_days} дней. График — за{' '}
            {ranking.history_days} дней.
          </p>
          <RatingChart
            points={ranking.history}
            ariaLabel={`График рейтинга за ${ranking.history_days} дней`}
          />
          {ranking.achievements.length > 0 ? (
            <>
              <h3 className="rating-achievements-title">Достижения</h3>
              <ul className="rating-achievements">
                {ranking.achievements.map((achievement) => (
                  <li
                    key={achievement.code}
                    className={
                      achievement.unlocked
                        ? 'rating-achievement rating-achievement--unlocked'
                        : 'rating-achievement'
                    }
                  >
                    <span
                      className="rating-achievement-mark"
                      style={
                        achievement.unlocked
                          ? { backgroundColor: achievement.color }
                          : undefined
                      }
                      aria-hidden="true"
                    />
                    <div>
                      <strong>{achievement.title}</strong>
                      <p>{achievement.description}</p>
                      <span>
                        {achievement.unlocked ? 'Получено: ' : 'Прогресс: '}
                        {formatAchievementProgress(
                          achievement.progress,
                          achievement.target,
                        )}
                      </span>
                    </div>
                  </li>
                ))}
              </ul>
            </>
          ) : null}
        </>
      ) : null}
    </section>
  )
}
