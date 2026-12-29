import { formatRating } from '../rankings/rankingFormat'
import { RATING_SPORT_LABELS } from '../rankings/ratingLabels'
import type { UserRanking } from '../rankings/types'

interface ProfileRatingSummaryProps {
  ranking: UserRanking | null
}

export function ProfileRatingSummary({ ranking }: ProfileRatingSummaryProps) {
  const position = ranking?.position ?? null

  return (
    <section
      className="profile-rating-summary"
      aria-labelledby="profile-rating-summary-title"
      aria-busy={ranking === null}
    >
      <div className="profile-section-heading">
        <h2 id="profile-rating-summary-title">Мой рейтинг</h2>
        <span className="profile-rating-scope">
          {ranking ? RATING_SPORT_LABELS[ranking.kind] : 'Все виды'}
        </span>
      </div>
      <dl className="profile-rating-stats">
        <div>
          <dt>Статус</dt>
          <dd>
            {ranking?.title ? (
              <span style={{ color: ranking.title.color }}>
                {ranking.title.name}
              </span>
            ) : (
              '—'
            )}
          </dd>
        </div>
        <div>
          <dt>Баллы</dt>
          <dd>{ranking ? formatRating(ranking.rating) : '—'}</dd>
        </div>
        <div>
          <dt>Место</dt>
          <dd>{position !== null ? `#${position}` : '—'}</dd>
        </div>
      </dl>
    </section>
  )
}
