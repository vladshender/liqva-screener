import { createRoot } from 'react-dom/client';
import { App } from './app/App';
import { consumeStartupToken } from './app/navigation';
import './style.css';

// Consume the one-use secret before any fetch or UI rendering.
const startupToken = consumeStartupToken();
createRoot(document.getElementById('root')!).render(<App startupToken={startupToken} />);
