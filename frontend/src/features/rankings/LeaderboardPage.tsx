import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { FormField } from '../../shared/components/FormField'
import { SelectField } from '../../shared/components/SelectField'
import { clientLogger } from '../../shared/logging/clientLogger'
import { useAuth } from '../auth/auth-context'
import { WORKOUT_KIND_LABELS, type WorkoutKind } from '../workouts/types'
import { formatRating } from './rankingFormat'
import {
  getRankingMeta,
  isAbortError,
  listRankings,
  rankingLoadMessage,
} from './rankingsApi'
import type {
  RankingListFilters,
  RankingMeta,
  RankingRow,
} from './types'
import './rankings.css'

const PAGE_SIZE = 20

const KIND_OPTIONS = [
  { value: '', label: 'Все виды' },
  ...Object.entries(WORKOUT_KIND_LABELS).map(([value, label]) => ({
    value,
    label,
  })),
]

interface LeaderboardPageProps {
  embedded?: boolean
}

export function LeaderboardPage({
  embedded = false,
}: LeaderboardPageProps) {
  const { user } = useAuth()
  const [meta, setMeta] = useState<RankingMeta | null>(null)
  const [metaError, setMetaError] = useState(false)
  const [kind, setKind] = useState<WorkoutKind | ''>('')
  const [category, setCategory] = useState('')
  const [city, setCity] = useState('')
  const [query, setQuery] = useState('')
  const [queryError, setQueryError] = useState<string | undefined>()
  const [applied, setApplied] = useState<RankingListFilters>({})
  const [items, setItems] = useState<RankingRow[]>([])
  const [nextCursor, setNextCursor] = useState<string | null>(null)
  const [hasMore, setHasMore] = useState(false)
  const [windowDays, setWindowDays] = useState<number | null>(null)
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading')
  const [error, setError] = useState<string | null>(null)
  const [moreError, setMoreError] = useState<string | null>(null)
  const [loadingMore, setLoadingMore] = useState(false)
  const [reloadKey, setReloadKey] = useState(0)
  const requestVersion = useRef(0)

  useEffect(() => {
    if (embedded) {
      return
    }
    const controller = new AbortController()
    getRankingMeta(controller.signal)
      .then((result) => {
        setMeta(result)
        setMetaError(false)
      })
      .catch((loadError: unknown) => {
        if (isAbortError(loadError)) {
          return
        }
        setMetaError(true)
      })
    return () => controller.abort()
  }, [embedded])

  useEffect(() => {
    const controller = new AbortController()
    requestVersion.current += 1
    listRankings({ ...applied, limit: PAGE_SIZE }, controller.signal)
      .then((page) => {
        setItems(page.items)
        setNextCursor(page.next_cursor)
        setHasMore(page.has_more)
        setWindowDays(page.window_days)
        setStatus('ready')
      })
      .catch((loadError: unknown) => {
        if (isAbortError(loadError)) {
          return
        }
        setError(rankingLoadMessage(loadError))
        setStatus('error')
      })
    return () => controller.abort()
  }, [applied, reloadKey])

  const beginLoad = () => {
    setStatus('loading')
    setError(null)
    setMoreError(null)
    setLoadingMore(false)
  }

  const applyFilters = () => {
    const nextQuery = query.trim()
    if (nextQuery.length > 100) {
      setQueryError('Слишком длинный запрос.')
      return
    }
    setQueryError(undefined)
    clientLogger.info('ranking.filters_applied', {
      has_kind: Boolean(kind),
      has_category: Boolean(category),
      has_city: Boolean(city),
      has_search: Boolean(nextQuery),
    })
    beginLoad()
    setApplied({
      kind: kind || null,
      category: category || null,
      city: city || null,
      q: nextQuery || null,
    })
  }

  const resetFilters = () => {
    beginLoad()
    setKind('')
    setCategory('')
    setCity('')
    setQuery('')
    setQueryError(undefined)
    setApplied({})
  }

  const loadMore = async () => {
    if (!nextCursor || loadingMore) {
      return
    }
    const version = requestVersion.current
    setLoadingMore(true)
    setMoreError(null)
    try {
      const page = await listRankings({
        ...applied,
        limit: PAGE_SIZE,
        cursor: nextCursor,
      })
      if (version !== requestVersion.current) {
        return
      }
      setItems((current) => [...current, ...page.items])
      setNextCursor(page.next_cursor)
      setHasMore(page.has_more)
    } catch (loadError: unknown) {
      if (isAbortError(loadError)) {
        return
      }
      setMoreError(rankingLoadMessage(loadError))
    } finally {
      setLoadingMore(false)
    }
  }

  const categoryOptions = [
    { value: '', label: 'Все категории' },
    ...(meta?.categories ?? []).map((item) => ({
      value: item.code,
      label: item.name,
    })),
  ]
  const cityOptions = [
    { value: '', label: 'Все города' },
    ...(meta?.cities ?? []).map((item) => ({
      value: item,
      label: item,
    })),
  ]
  const filtersActive = Boolean(
    kind || category || city || query || applied.kind || applied.category || applied.city || applied.q,
  )

  return (
    <div
      className={
        embedded
          ? 'rankings-page rankings-page--embedded theme-rankings'
          : 'rankings-page theme-rankings'
      }
    >
      {!embedded ? (
        <header className="rankings-header">
          <div>
            <p className="eyebrow">FEAT-015 · Спортивный рейтинг</p>
            <h1>Таблица лидеров</h1>
            <p className="rankings-lead">
              Баллы за тренировки в окне{' '}
              {windowDays ?? meta?.window_days ?? 90} дней. Фильтруйте по виду,
              категории и городу или найдите участника по имени и нику.
            </p>
          </div>
        </header>
      ) : null}

      {!embedded && metaError ? (
        <div className="rankings-notice" role="status">
          Не удалось загрузить справочники фильтров. Доступны вид, поиск и
          общий рейтинг.
        </div>
      ) : null}

      {!embedded ? (
        <form
          className="leaderboard-filters"
          aria-label="Фильтры рейтинга"
          onSubmit={(event) => {
            event.preventDefault()
            applyFilters()
          }}
        >
        <SelectField
          name="kind"
          label="Вид"
          value={kind}
          onChange={(value) => setKind(value as WorkoutKind | '')}
          onBlur={() => undefined}
          options={KIND_OPTIONS}
          disabled={status === 'loading'}
        />
        <SelectField
          name="category"
          label="Категория"
          value={category}
          onChange={setCategory}
          onBlur={() => undefined}
          options={categoryOptions}
          disabled={status === 'loading'}
        />
        <SelectField
          name="city"
          label="Город"
          value={city}
          onChange={setCity}
          onBlur={() => undefined}
          options={cityOptions}
          disabled={status === 'loading'}
        />
        <FormField
          name="q"
          label="Поиск по ФИО и нику"
          type="search"
          value={query}
          onChange={(value) => {
            setQuery(value)
            setQueryError(undefined)
          }}
          onBlur={() => {
            setQueryError(
              query.trim().length > 100 ? 'Слишком длинный запрос.' : undefined,
            )
          }}
          error={queryError}
          placeholder="Например, Иванов или runner"
          maxLength={100}
          required={false}
          disabled={status === 'loading'}
        />
        <div className="leaderboard-filters-actions">
          <button
            type="submit"
            className="rankings-button"
            disabled={status === 'loading'}
          >
            Применить
          </button>
          <button
            type="button"
            className="rankings-button rankings-button--ghost"
            onClick={resetFilters}
            disabled={!filtersActive || status === 'loading'}
          >
            Сбросить
          </button>
        </div>
        </form>
      ) : null}

      {status === 'loading' ? (
        <div className="rankings-state" role="status">
          Загружаем рейтинг…
        </div>
      ) : null}

      {status === 'error' ? (
        <div className="rankings-state rankings-state--error" role="alert">
          <p>{error}</p>
          <button
            type="button"
            className="rankings-button"
            onClick={() => {
              beginLoad()
              setReloadKey((value) => value + 1)
            }}
          >
            Повторить
          </button>
        </div>
      ) : null}

      {status === 'ready' && items.length === 0 ? (
        <div className="rankings-state">
          <p>По выбранным фильтрам участников не найдено.</p>
          {filtersActive ? (
            <button
              type="button"
              className="rankings-button rankings-button--ghost"
              onClick={resetFilters}
            >
              Сбросить фильтры
            </button>
          ) : null}
        </div>
      ) : null}

      {status === 'ready' && items.length > 0 ? (
        <>
          <div className="leaderboard-head" aria-hidden="true">
            <span>Место</span>
            <span>Участник</span>
            <span>Категория</span>
            <span>Город</span>
            <span>Титул</span>
            <span>Баллы</span>
          </div>
          <ul className="leaderboard-list" aria-label="Рейтинг участников">
            {items.map((item) => {
              const isMe = user?.id === item.user_id
              return (
                <li key={item.user_id}>
                  <Link
                    to={`/users/${encodeURIComponent(item.username)}`}
                    className={
                      isMe
                        ? 'leaderboard-row leaderboard-row--me'
                        : 'leaderboard-row'
                    }
                    aria-current={isMe ? 'true' : undefined}
                  >
                    <span className="leaderboard-position">
                      {item.position}
                    </span>
                    <span className="leaderboard-person">
                      <strong
                        style={
                          item.title ? { color: item.title.color } : undefined
                        }
                      >
                        {item.username}
                      </strong>
                      {isMe ? (
                        <span className="leaderboard-me">вы</span>
                      ) : null}
                      {item.full_name ? (
                        <span className="leaderboard-fullname">
                          {item.full_name}
                        </span>
                      ) : null}
                    </span>
                    <span className="leaderboard-meta">
                      {item.category?.name ?? '—'}
                    </span>
                    <span className="leaderboard-meta">
                      {item.city ?? '—'}
                    </span>
                    <span
                      className="leaderboard-title"
                      style={
                        item.title ? { color: item.title.color } : undefined
                      }
                    >
                      {item.title?.name ?? '—'}
                    </span>
                    <span className="leaderboard-rating">
                      {formatRating(item.rating)}
                    </span>
                  </Link>
                </li>
              )
            })}
          </ul>

          {moreError ? (
            <div className="rankings-state rankings-state--error" role="alert">
              <p>{moreError}</p>
            </div>
          ) : null}

          {hasMore ? (
            <div className="leaderboard-more">
              <button
                type="button"
                className="rankings-button rankings-button--ghost"
                onClick={() => void loadMore()}
                disabled={loadingMore}
              >
                {loadingMore ? 'Загружаем…' : 'Показать ещё'}
              </button>
            </div>
          ) : null}
        </>
      ) : null}
    </div>
  )
}
