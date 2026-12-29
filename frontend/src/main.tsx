import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './app/theme-rankings.css'
import './app/theme-workouts.css'
import App from './app/App'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
