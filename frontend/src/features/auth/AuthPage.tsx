import { Link } from 'react-router-dom'
import { LoginForm } from './LoginForm'
import { RegisterForm } from './RegisterForm'
import './auth.css'

export type AuthPageProps = {
  mode: 'login' | 'register'
}

export function AuthPage({ mode }: AuthPageProps) {
  const isLogin = mode === 'login'

  return (
    <main className="auth-page">
      <section className="auth-hero" aria-labelledby="auth-hero-title">
        <div className="brand brand--inverse">
          <span className="brand-mark" aria-hidden="true">
            W
          </span>
          <span>WayToRest</span>
        </div>

        <div className="auth-hero-copy">
          <p className="eyebrow eyebrow--inverse">Спорт рядом</p>
          <h1 id="auth-hero-title">
            События, тренировки и люди, которые вдохновляют.
          </h1>
          <p className="auth-hero-lead">
            Находите активности на карте, ведите дневник тренировок и
            объединяйтесь в сообществах.
          </p>
          <ul className="auth-benefits">
            <li>События и совместные старты</li>
            <li>Личная статистика тренировок</li>
            <li>Сообщества, федерации и рейтинги</li>
          </ul>
        </div>

        <p className="auth-hero-footer">
          WayToRest — пространство для тех, кто любит движение.
        </p>
      </section>

      <section className="auth-panel" aria-label="Авторизация">
        <div className="auth-panel-stack">
          <div className="auth-card">
            <nav className="auth-tabs" aria-label="Способ входа">
              <Link
                to="/login"
                className={isLogin ? 'auth-tab auth-tab--active' : 'auth-tab'}
                aria-current={isLogin ? 'page' : undefined}
              >
                Вход
              </Link>
              <Link
                to="/register"
                className={!isLogin ? 'auth-tab auth-tab--active' : 'auth-tab'}
                aria-current={!isLogin ? 'page' : undefined}
              >
                Регистрация
              </Link>
            </nav>

            {isLogin ? <LoginForm /> : <RegisterForm />}
          </div>
          <Link to="/map" className="auth-map-link">
            Смотреть карту событий без входа
          </Link>
        </div>
      </section>
    </main>
  )
}
