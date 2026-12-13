import { createRoot } from 'react-dom/client';
import { App } from './App';
import { Dialogs } from './Dialogs';
import './style.css';
import './motion.css';
import { ThemeProvider } from './themes/ThemeProvider';

createRoot(document.getElementById('root')!).render(
  <ThemeProvider>
    <Dialogs>
      <App />
    </Dialogs>
  </ThemeProvider>,
);
