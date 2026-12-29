import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { FormField } from '../../shared/components/FormField'

const HOURS = Array.from({ length: 24 }, (_, index) =>
  String(index).padStart(2, '0'),
)
const MINUTES = Array.from({ length: 60 }, (_, index) =>
  String(index).padStart(2, '0'),
)

interface TimeParts {
  hour: string
  minute: string
}

function parseTime(value: string): TimeParts | null {
  const match = /^(\d{2}):(\d{2})/.exec(value.trim())
  if (!match) {
    return null
  }
  const hour = Number(match[1])
  const minute = Number(match[2])
  if (hour > 23 || minute > 59) {
    return null
  }
  return { hour: match[1], minute: match[2] }
}

function currentTimeParts(): TimeParts {
  const now = new Date()
  return {
    hour: String(now.getHours()).padStart(2, '0'),
    minute: String(now.getMinutes()).padStart(2, '0'),
  }
}

interface DateTimeFieldProps {
  legend: string
  dateName: string
  dateValue: string
  dateError?: string
  onDateChange: (value: string) => void
  onDateBlur: () => void
  timeName: string
  timeValue: string
  timeError?: string
  onTimeChange: (value: string) => void
  onTimeBlur: () => void
  disabled?: boolean
}

export function DateTimeField({
  legend,
  dateName,
  dateValue,
  dateError,
  onDateChange,
  onDateBlur,
  timeName,
  timeValue,
  timeError,
  onTimeChange,
  onTimeBlur,
  disabled = false,
}: DateTimeFieldProps) {
  const [pickerOpen, setPickerOpen] = useState(false)
  const [draft, setDraft] = useState<TimeParts>(currentTimeParts)
  const wrapperRef = useRef<HTMLDivElement>(null)
  const triggerRef = useRef<HTMLButtonElement>(null)
  const pickerId = useId()
  const hoursLabelId = `${pickerId}-hours`
  const minutesLabelId = `${pickerId}-minutes`

  useEffect(() => {
    if (!pickerOpen) {
      return
    }

    const handlePointerDown = (event: PointerEvent) => {
      if (
        wrapperRef.current &&
        event.target instanceof Node &&
        !wrapperRef.current.contains(event.target)
      ) {
        setPickerOpen(false)
      }
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setPickerOpen(false)
        triggerRef.current?.focus()
      }
    }

    document.addEventListener('pointerdown', handlePointerDown)
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('pointerdown', handlePointerDown)
      document.removeEventListener('keydown', handleKeyDown)
    }
  }, [pickerOpen])

  const openPicker = () => {
    setDraft(parseTime(timeValue) ?? currentTimeParts())
    setPickerOpen(true)
  }

  const commitDraft = (next: TimeParts) => {
    setDraft(next)
    onTimeChange(`${next.hour}:${next.minute}`)
  }

  const renderOption = (
    value: string,
    selected: boolean,
    onSelect: () => void,
  ): ReactNode => (
    <button
      key={value}
      type="button"
      className={
        selected ? 'time-picker__option time-picker__option--selected' : 'time-picker__option'
      }
      aria-pressed={selected}
      onClick={onSelect}
      disabled={disabled}
    >
      {value}
    </button>
  )

  const timeTrigger = (
    <button
      ref={triggerRef}
      type="button"
      className="time-picker__trigger"
      aria-label={`Выбор часов и минут: ${legend}`}
      aria-haspopup="dialog"
      aria-expanded={pickerOpen}
      aria-controls={pickerOpen ? pickerId : undefined}
      onClick={() => {
        if (pickerOpen) {
          setPickerOpen(false)
        } else {
          openPicker()
        }
      }}
      disabled={disabled}
    >
      <svg
        aria-hidden="true"
        viewBox="0 0 24 24"
        width="18"
        height="18"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <circle cx="12" cy="12" r="9" />
        <path d="M12 7v5l3 2" />
      </svg>
    </button>
  )

  return (
    <fieldset className="event-datetime-field">
      <legend className="event-datetime-field__legend">{legend}</legend>
      <div className="event-datetime-field__inputs">
        <FormField
          name={dateName}
          label="Дата"
          type="date"
          value={dateValue}
          onChange={onDateChange}
          onBlur={onDateBlur}
          error={dateError}
          disabled={disabled}
        />
        <div className="event-time-field" ref={wrapperRef}>
          <FormField
            name={timeName}
            label="Время"
            type="time"
            value={timeValue}
            onChange={(value) => {
              setPickerOpen(false)
              onTimeChange(value)
            }}
            onBlur={onTimeBlur}
            error={timeError}
            endAdornment={timeTrigger}
            disabled={disabled}
          />
          {pickerOpen ? (
            <div
              id={pickerId}
              className="time-picker"
              role="dialog"
              aria-label={`Выбор времени: ${legend}`}
            >
              <div className="time-picker__columns">
                <div className="time-picker__column">
                  <span id={hoursLabelId} className="time-picker__label">
                    Часы
                  </span>
                  <div
                    className="time-picker__options"
                    role="group"
                    aria-labelledby={hoursLabelId}
                  >
                    {HOURS.map((hour) =>
                      renderOption(hour, draft.hour === hour, () =>
                        commitDraft({ ...draft, hour }),
                      ),
                    )}
                  </div>
                </div>
                <div className="time-picker__column">
                  <span id={minutesLabelId} className="time-picker__label">
                    Минуты
                  </span>
                  <div
                    className="time-picker__options"
                    role="group"
                    aria-labelledby={minutesLabelId}
                  >
                    {MINUTES.map((minute) =>
                      renderOption(minute, draft.minute === minute, () =>
                        commitDraft({ ...draft, minute }),
                      ),
                    )}
                  </div>
                </div>
              </div>
              <div className="time-picker__footer">
                <span className="time-picker__value" aria-live="polite">
                  {draft.hour}:{draft.minute}
                </span>
                <button
                  type="button"
                  className="time-picker__done"
                  onClick={() => {
                    commitDraft(draft)
                    setPickerOpen(false)
                  }}
                >
                  Готово
                </button>
              </div>
            </div>
          ) : null}
        </div>
      </div>
    </fieldset>
  )
}
