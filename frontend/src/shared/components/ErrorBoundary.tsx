import { Component, type ErrorInfo, type ReactNode } from 'react'
import { clientLogger } from '../logging/clientLogger'

interface ErrorBoundaryProps {
  children: ReactNode
}

interface ErrorBoundaryState {
  hasError: boolean
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { hasError: false }

  static getDerivedStateFromError(): ErrorBoundaryState {
    return { hasError: true }
  }

  componentDidCatch(_error: Error, _info: ErrorInfo): void {
    clientLogger.error('ui.render_failed', { code: 'RENDER_ERROR' })
  }

  render() {
    if (this.state.hasError) {
      return (
        <main className="error-fallback" role="alert">
          <p className="eyebrow">WayToRest</p>
          <h1>Что-то пошло не так</h1>
          <p>Обновите страницу и попробуйте ещё раз.</p>
          <button type="button" onClick={() => window.location.reload()}>
            Перезагрузить
          </button>
        </main>
      )
    }
    return this.props.children
  }
}
