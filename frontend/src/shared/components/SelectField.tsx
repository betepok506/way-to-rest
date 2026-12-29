import { useId } from 'react'
import './form.css'
import { MissingIndicator } from './MissingIndicator'

export interface SelectOption {
  value: string
  label: string
}

export interface SelectFieldProps {
  name: string
  label: string
  value: string
  onChange: (value: string) => void
  onBlur?: () => void
  options: readonly SelectOption[]
  error?: string
  hint?: string
  disabled?: boolean
  missing?: boolean
}

export function SelectField({
  name,
  label,
  value,
  onChange,
  onBlur,
  options,
  error,
  hint,
  disabled = false,
  missing = false,
}: SelectFieldProps) {
  const generatedId = useId()
  const inputId = `${name}-${generatedId}`
  const errorId = `${inputId}-error`
  const hintId = `${inputId}-hint`
  const describedBy = [hint ? hintId : null, error ? errorId : null]
    .filter((item): item is string => item !== null)
    .join(' ')

  return (
    <div className="field">
      <label className="field-label" htmlFor={inputId}>
        <span>{label}</span>
        {missing ? <MissingIndicator /> : null}
      </label>
      <div className="field-control">
        <select
          id={inputId}
          name={name}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          onBlur={onBlur}
          className="field-input"
          disabled={disabled}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy || undefined}
        >
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </div>
      {hint ? (
        <p id={hintId} className="field-hint">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={errorId} className="field-error" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  )
}
