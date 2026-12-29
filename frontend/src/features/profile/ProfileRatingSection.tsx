import { Suspense, lazy, useId, useState, type KeyboardEvent } from 'react'
import { clientLogger } from '../../shared/logging/clientLogger'
import { RatingPanel } from '../rankings/RatingPanel'
import type { UserRanking } from '../rankings/types'

const LeaderboardPage = lazy(() =>
  import('../rankings/LeaderboardPage').then((module) => ({
    default: module.LeaderboardPage,
  })),
)

type RatingTab = 'rating' | 'leaderboard'

const TABS: readonly { id: RatingTab; label: string }[] = [
  { id: 'rating', label: 'Рейтинг' },
  { id: 'leaderboard', label: 'Таблица рейтинга' },
]

interface ProfileRatingSectionProps {
  username: string
  onRankingChange: (ranking: UserRanking | null) => void
}

export function ProfileRatingSection({
  username,
  onRankingChange,
}: ProfileRatingSectionProps) {
  const baseId = useId()
  const [activeTab, setActiveTab] = useState<RatingTab>('rating')

  const selectTab = (tab: RatingTab) => {
    if (tab === activeTab) {
      return
    }
    setActiveTab(tab)
    clientLogger.info('profile.rating_tab_changed', { tab })
  }

  const handleTabKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') {
      return
    }
    event.preventDefault()
    const currentIndex = TABS.findIndex((tab) => tab.id === activeTab)
    const delta = event.key === 'ArrowRight' ? 1 : -1
    const next = TABS[(currentIndex + delta + TABS.length) % TABS.length]
    selectTab(next.id)
    document.getElementById(`${baseId}-tab-${next.id}`)?.focus()
  }

  return (
    <section className="profile-rating-card" aria-label="Рейтинг">
      <div
        className="profile-tabs"
        role="tablist"
        aria-label="Рейтинг и таблица рейтинга"
        onKeyDown={handleTabKeyDown}
      >
        {TABS.map((tab) => (
          <button
            key={tab.id}
            id={`${baseId}-tab-${tab.id}`}
            type="button"
            role="tab"
            className="profile-tab"
            aria-selected={activeTab === tab.id}
            aria-controls={`${baseId}-panel-${tab.id}`}
            tabIndex={activeTab === tab.id ? 0 : -1}
            onClick={() => selectTab(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <div
        id={`${baseId}-panel-rating`}
        role="tabpanel"
        aria-labelledby={`${baseId}-tab-rating`}
        className="profile-tab-panel"
        hidden={activeTab !== 'rating'}
      >
        <RatingPanel
          username={username}
          onRankingChange={onRankingChange}
          showSummary={false}
        />
      </div>

      <div
        id={`${baseId}-panel-leaderboard`}
        role="tabpanel"
        aria-labelledby={`${baseId}-tab-leaderboard`}
        className="profile-tab-panel"
        hidden={activeTab !== 'leaderboard'}
      >
        {activeTab === 'leaderboard' ? (
          <Suspense
            fallback={
              <p className="profile-section-state" role="status">
                Загружаем таблицу рейтинга…
              </p>
            }
          >
            <LeaderboardPage embedded />
          </Suspense>
        ) : null}
      </div>
    </section>
  )
}
