import { useEffect, useMemo, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useForm } from '../../shared/forms/useForm'
import { clientLogger } from '../../shared/logging/clientLogger'
import { logClientError } from '../../shared/logging/logError'
import { EventPhoto } from './EventPhoto'
import { EventMap } from './EventMap'
import { EventMapFilters } from './EventMapFilters'
import { ExpandableText } from './ExpandableText'
import {
  EMPTY_EVENT_FILTERS,
  normalizeEventFilters,
  validateEventFilters,
} from './eventFilters'
import {
  accessTypeLabel,
  formatDistance,
  formatEventDateRange,
  formatParticipants,
  formatShortEventAddress,
  getEventPlaceName,
} from './eventFormat'
import {
  eventLoadMessage,
  isAbortError,
  listSportTypes,
  streamEventsInBounds,
} from './eventsApi'
import { buildEventCreatePath } from './eventCreateForm'
import { readEventMapFocus } from './eventMapFocus'
import type { LeafletLatLng } from './leaflet'
import type {
  Event,
  EventFiltersValues,
  MapBounds,
  SportType,
} from './types'
import './events.css'

function EventDetails({ event }: { event: Event }) {
  const distance = formatDistance(event)
  const placeName = getEventPlaceName(event)
  return (
    <article className="event-details" aria-labelledby="selected-event-title">
      <EventPhoto />
      <div className="event-details__content">
        <div className="event-details__heading">
          <p className="eyebrow">Выбранное событие</p>
          <ExpandableText
            as="h2"
            id="selected-event-title"
            text={event.name}
            lines={2}
            label="название"
          />
          <ExpandableText
            as="p"
            className="event-details__lead"
            text={event.description}
            lines={4}
            label="описание"
          />
        </div>
        <dl className="event-details__grid">
          <div>
            <dt>Вид спорта</dt>
            <dd>{event.sport_type_name}</dd>
          </div>
          <div>
            <dt>Когда</dt>
            <dd>{formatEventDateRange(event)}</dd>
          </div>
          <div className="event-details__wide">
            <dt>Где</dt>
            <dd>
              {placeName ? (
                <ExpandableText
                  as="span"
                  text={placeName}
                  lines={2}
                  label="место"
                />
              ) : (
                <span className="event-details__missing">Не указано</span>
              )}
            </dd>
          </div>
          <div className="event-details__wide">
            <dt>Адрес</dt>
            <dd>
              <ExpandableText
                as="span"
                text={formatShortEventAddress(event)}
                lines={2}
                label="адрес"
              />
            </dd>
          </div>
          <div>
            <dt>Автор</dt>
            <dd>{event.author_username}</dd>
          </div>
          <div>
            <dt>Доступность</dt>
            <dd>{accessTypeLabel(event)}</dd>
          </div>
          <div>
            <dt>Участники</dt>
            <dd>{formatParticipants(event)}</dd>
          </div>
          {distance ? (
            <div>
              <dt>Расстояние</dt>
              <dd>{distance}</dd>
            </div>
          ) : null}
          {event.community_name ? (
            <div>
              <dt>Сообщество</dt>
              <dd>{event.community_name}</dd>
            </div>
          ) : null}
          {event.equipment ? (
            <div className="event-details__wide">
              <dt>Инвентарь</dt>
              <dd>
                <ExpandableText
                  as="span"
                  text={event.equipment}
                  lines={3}
                  label="инвентарь"
                />
              </dd>
            </div>
          ) : null}
          {event.restrictions ? (
            <div className="event-details__wide">
              <dt>Ограничения</dt>
              <dd>
                <ExpandableText
                  as="span"
                  text={event.restrictions}
                  lines={3}
                  label="ограничения"
                />
              </dd>
            </div>
          ) : null}
        </dl>
      </div>
    </article>
  )
}

interface EventCardProps {
  event: Event
  selected: boolean
  onSelect: (eventId: string) => void
}

function EventCard({ event, selected, onSelect }: EventCardProps) {
  const placeName = getEventPlaceName(event)
  const address = formatShortEventAddress(event)
  const distance = formatDistance(event)
  return (
    <li>
      <article
        className={
          selected ? 'event-card event-card--selected' : 'event-card'
        }
      >
        <button
          type="button"
          className="event-card__select"
          aria-label={`Выбрать событие: ${event.name}`}
          aria-pressed={selected}
          onClick={() => onSelect(event.id)}
        />
        <EventPhoto />
        <div className="event-card__content">
          <span className="event-card__time">
            {formatEventDateRange(event)}
          </span>
          <ExpandableText
            as="span"
            className="event-card__title"
            text={event.name}
            lines={2}
            label="название"
          />
          <span className="event-card__meta">
            {event.sport_type_name} · {accessTypeLabel(event)}
          </span>
          {placeName ? (
            <ExpandableText
              as="span"
              className="event-card__place"
              text={placeName}
              lines={2}
              label="место"
            />
          ) : null}
          <ExpandableText
            as="span"
            className="event-card__address"
            text={address}
            lines={2}
            label="адрес"
          />
          <span className="event-card__participants">
            {formatParticipants(event)}
          </span>
          {distance ? (
            <span className="event-card__distance">{distance}</span>
          ) : null}
        </div>
      </article>
    </li>
  )
}

export function EventMapPage() {
  const location = useLocation()
  const navigate = useNavigate()
  const [createdFocus] = useState(() => readEventMapFocus(location.state))
  const [sportTypes, setSportTypes] = useState<SportType[]>([])
  const [sportTypesLoading, setSportTypesLoading] = useState(true)
  const [sportTypesError, setSportTypesError] = useState<string | null>(null)
  const [bounds, setBounds] = useState<MapBounds | null>(null)
  const [appliedFilters, setAppliedFilters] = useState<EventFiltersValues>({
    ...EMPTY_EVENT_FILTERS,
  })
  const [events, setEvents] = useState<Event[]>([])
  const [eventsLoading, setEventsLoading] = useState(false)
  const [eventsError, setEventsError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)
  const [selectedEventId, setSelectedEventId] = useState<string | null>(
    createdFocus?.eventId ?? null,
  )
  const [feedOpen, setFeedOpen] = useState(
    () => typeof window === 'undefined' || window.innerWidth >= 900,
  )

  const {
    values: draftFilters,
    setValues: setDraftFilters,
    errors,
    formError,
    submitting,
    updateField,
    validateField,
    setErrors,
    setFormError,
    handleSubmit,
  } = useForm<EventFiltersValues, keyof EventFiltersValues>({
    initialValues: EMPTY_EVENT_FILTERS,
    validate: (values) =>
      validateEventFilters(
        values,
        sportTypes.map((sportType) => sportType.id),
      ),
    onSubmit: async (current) => {
      setEventsLoading(true)
      setEventsError(null)
      setEvents([])
      setAppliedFilters(normalizeEventFilters(current))
      setFeedOpen(true)
      clientLogger.info('map.filters_applied')
    },
    mapError: () => ({
      fieldErrors: {},
      message: 'Не удалось применить фильтры. Попробуйте ещё раз.',
    }),
    events: {
      submitted: 'map.filters_submitted',
      validationFailed: 'map.filters_validation_failed',
      fieldInvalid: 'map.filter_field_invalid',
      failed: 'map.filters_failed',
    },
  })

  useEffect(() => {
    clientLogger.info('map.opened')
  }, [])

  useEffect(() => {
    if (createdFocus) {
      navigate(location.pathname, { replace: true, state: null })
    }
  }, [createdFocus, location.pathname, navigate])

  useEffect(() => {
    const controller = new AbortController()
    let cancelled = false
    listSportTypes(controller.signal)
      .then((items) => {
        if (!cancelled) {
          setSportTypes(items)
        }
      })
      .catch((error: unknown) => {
        if (cancelled || isAbortError(error)) {
          return
        }
        logClientError('map.sport_types_failed', error)
        setSportTypesError('Не удалось загрузить виды спорта.')
      })
      .finally(() => {
        if (!cancelled) {
          setSportTypesLoading(false)
        }
      })
    return () => {
      cancelled = true
      controller.abort()
    }
  }, [])

  useEffect(() => {
    if (!bounds) {
      return
    }
    const controller = new AbortController()
    let cancelled = false
    const loadedIds = new Set<string>()
    streamEventsInBounds(
      appliedFilters,
      bounds,
      controller.signal,
      (pageItems) => {
        if (cancelled) {
          return
        }
        const uniqueItems = pageItems.filter((event) => {
          if (loadedIds.has(event.id)) {
            return false
          }
          loadedIds.add(event.id)
          return true
        })
        if (uniqueItems.length > 0) {
          setEvents((current) => [...current, ...uniqueItems])
        }
      },
    )
      .then(() => {
        if (cancelled) {
          return
        }
        setSelectedEventId((current) =>
          current && loadedIds.has(current) ? current : null,
        )
        clientLogger.info('map.events_loaded', { count: loadedIds.size })
      })
      .catch((error: unknown) => {
        if (cancelled || isAbortError(error)) {
          return
        }
        logClientError('map.events_failed', error)
        setEvents([])
        setSelectedEventId(null)
        setEventsError(eventLoadMessage(error))
        setFeedOpen(true)
      })
      .finally(() => {
        if (!cancelled) {
          setEventsLoading(false)
        }
      })
    return () => {
      cancelled = true
      controller.abort()
    }
  }, [appliedFilters, bounds, reloadKey])

  const selectedEvent = useMemo(
    () => events.find((event) => event.id === selectedEventId) ?? null,
    [events, selectedEventId],
  )

  const handleReset = () => {
    const emptyValues = { ...EMPTY_EVENT_FILTERS }
    setDraftFilters(emptyValues)
    setErrors({})
    setFormError(null)
    setEventsLoading(true)
    setEventsError(null)
    setEvents([])
    setAppliedFilters(emptyValues)
    setSelectedEventId(null)
    setFeedOpen(true)
    clientLogger.info('map.filters_reset')
  }

  const handleSelectEvent = (eventId: string) => {
    setSelectedEventId(eventId)
    setFeedOpen(true)
    clientLogger.info('map.event_selected')
  }

  const handleBoundsChange = (nextBounds: MapBounds) => {
    setEventsLoading(true)
    setEventsError(null)
    setEvents([])
    setBounds(nextBounds)
  }

  const handleRetry = () => {
    setEventsLoading(true)
    setEventsError(null)
    setEvents([])
    setFeedOpen(true)
    setReloadKey((key) => key + 1)
  }

  const loading = eventsLoading || bounds === null
  const initialMapCenter = useMemo<LeafletLatLng | null>(
    () =>
      createdFocus
        ? { lat: createdFocus.latitude, lng: createdFocus.longitude }
        : null,
    [createdFocus],
  )

  const handleCreateAt = (point: LeafletLatLng) => {
    clientLogger.info('map.create_clicked')
    navigate(
      buildEventCreatePath({
        latitude: point.lat,
        longitude: point.lng,
      }),
    )
  }

  return (
    <div className="map-page">
      <h1 className="sr-only">Карта событий</h1>
      <div className="map-toolbar">
        <EventMapFilters
          values={draftFilters}
          errors={errors}
          formError={formError}
          sportTypes={sportTypes}
          sportTypesLoading={sportTypesLoading}
          sportTypesError={sportTypesError}
          submitting={submitting || eventsLoading}
          onChange={updateField}
          onBlur={(field) => validateField([field])}
          onSubmit={handleSubmit}
          onReset={handleReset}
        />
      </div>

      <div className="map-stage">
        <EventMap
          events={events}
          selectedEventId={selectedEventId}
          initialCenter={initialMapCenter}
          onSelect={handleSelectEvent}
          onBoundsChange={handleBoundsChange}
          onCreateAt={handleCreateAt}
        />
        {eventsLoading && events.length === 0 ? (
          <div className="map-loading" role="status" aria-live="polite">
            Загружаем события…
          </div>
        ) : null}
        {createdFocus ? (
          <div className="map-notice" role="status">
            Событие создано и показано на карте.
          </div>
        ) : null}

        {!feedOpen ? (
          <button
            type="button"
            className="map-drawer-toggle"
            onClick={() => setFeedOpen(true)}
            aria-controls="events-feed"
            aria-label="Лента событий"
            aria-expanded={false}
          >
            Лента событий
            <span>{events.length}</span>
          </button>
        ) : null}

        <aside
          id="events-feed"
          className={feedOpen ? 'map-drawer map-drawer--open' : 'map-drawer'}
          aria-label="Лента событий"
          aria-hidden={!feedOpen}
        >
          <div className="map-drawer__header">
            <div>
              <p className="eyebrow">События</p>
              <h2>Лента событий</h2>
            </div>
            <div className="map-drawer__header-actions">
              <span className="map-drawer__status" aria-live="polite">
                {loading
                  ? 'Загружаем…'
                  : eventsError
                    ? 'Ошибка'
                    : `${events.length}`}
              </span>
              <button
                type="button"
                className="map-drawer__close"
                onClick={() => setFeedOpen(false)}
                aria-controls="events-feed"
                aria-label="Закрыть ленту событий"
              >
                ×
              </button>
            </div>
          </div>

          <div className="map-drawer__body">
          {eventsError ? (
            <div className="map-state map-state--error" role="alert">
              <p>{eventsError}</p>
              <button type="button" onClick={handleRetry}>
                Повторить
              </button>
            </div>
          ) : null}

          {selectedEvent && !eventsError ? (
            <EventDetails key={selectedEvent.id} event={selectedEvent} />
          ) : null}

          {!eventsError && !loading && events.length === 0 ? (
            <div className="map-state">
              <p>В этой области событий нет.</p>
              <p className="map-state__hint">
                Измените фильтры или переместите карту.
              </p>
            </div>
          ) : null}

          {!eventsError && events.length > 0 ? (
            <ul className="event-list">
              {events.map((event) => (
                <EventCard
                  key={event.id}
                  event={event}
                  selected={event.id === selectedEventId}
                  onSelect={handleSelectEvent}
                />
              ))}
            </ul>
          ) : null}

          {!eventsError && eventsLoading && events.length > 0 ? (
            <p
              className="map-drawer__loading"
              role="status"
              aria-live="polite"
            >
              Загружаем ещё события…
            </p>
          ) : null}
          </div>
        </aside>
      </div>
    </div>
  )
}
