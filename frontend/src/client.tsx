import { createRoot } from 'react-dom/client'
import App from './app'
import { Navigation } from './navigation'

createRoot(document.getElementById('root')!).render(
  <Navigation>
    <App />
  </Navigation>,
)
