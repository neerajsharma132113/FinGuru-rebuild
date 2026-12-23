import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './mobile.css'
import App from './App.jsx'
import { API_URL } from './config'
import { getTheme, applyTheme } from './theme'

applyTheme(getTheme())

// Wake the free server up in the background while the visitor reads the page
fetch(API_URL + '/health').catch(() => {})

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
)