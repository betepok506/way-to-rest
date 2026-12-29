import { useId, type ReactNode } from 'react'
import './form.css'
import { MissingIndicator } from './MissingIndicator'

export interface FormFieldProps {
  name: string
  label: string
  value: string
  onChange: (value: string) => void
  onBlur?: () => void
  error?: string
  hint?: string
  type?:
    | 'text'
    | 'email'
    | 'password'
    | 'date'
    | 'datetime-local'
    | 'number'
    | 'search'
    | 'time'
  autoComplete?: string
  autoCapitalize?: 'none' | 'sentences'
  inputMode?: 'text' | 'email' | 'search' | 'decimal' | 'numeric'
  min?: string | number
  max?: string | number
  step?: string | number
  placeholder?: string
  disabled?: boolean
  required?: boolean
  spellCheck?: boolean
  autoFocus?: boolean
  endAdornment?: ReactNode
  missing?: boolean
  maxLength?: number
}

export function FormField({
  name,
  label,
  value,
  onChange,
  onBlur,
  error,
  hint,
  type = 'text',
  autoComplete,
  autoCapitalize,
  inputMode,
  min,
  max,
  step,
  placeholder,
  disabled = false,
  required = true,
  spellCheck,
  autoFocus = false,
  endAdornment,
  missing = false,
  maxLength,
}: FormFieldProps) {
  const generatedId = useId()
  const inputId = `${name}-${generatedId}`
  const errorId = `${inputId}-error`
  const hintId = `${inputId}-hint`
  const describedBy = [hint ? hintId : null, error ? errorId : null]
    .filter((value): value is string => value !== null)
    .join(' ')

  return (
    <div className="field">
      <label className="field-label" htmlFor={inputId}>
        <span>{label}</span>
        {missing ? <MissingIndicator /> : null}
      </label>
      <div
        className={
          endAdornment ? 'field-control field-control--with-action' : 'field-control'
        }
      >
        <input
          id={inputId}
          name={name}
          type={type}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          onBlur={onBlur}
          className="field-input"
          autoComplete={autoComplete}
          autoCapitalize={autoCapitalize}
          inputMode={inputMode}
          min={min}
          max={max}
          step={step}
          placeholder={placeholder}
          disabled={disabled}
          required={required}
          maxLength={maxLength}
          spellCheck={spellCheck}
          autoFocus={autoFocus}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy || undefined}
        />
        {endAdornment}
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
