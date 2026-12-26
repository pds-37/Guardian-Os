import { createTheme } from '@mui/material/styles';

const theme = createTheme({
  palette: {
    mode: 'dark',
    primary: {
      main: '#7b61ff', // Muted purple/blue for charts and links
    },
    secondary: {
      main: '#e0e0e0',
    },
    error: {
      main: '#e55353', // Muted red
    },
    warning: {
      main: '#f9b115', // Muted yellow
    },
    success: {
      main: '#2eb85c', // Muted green
    },
    background: {
      default: '#121212', // Flat dark background
      paper: '#1a1a1a', // Flat surface
    },
    text: {
      primary: '#f0f0f0',
      secondary: '#888888',
    },
    divider: 'rgba(255, 255, 255, 0.08)',
  },
  typography: {
    fontFamily: '"Inter", "SF Pro Display", "-apple-system", "BlinkMacSystemFont", "Segoe UI", "Roboto", sans-serif',
    h1: { fontWeight: 700, letterSpacing: '-0.02em' },
    h2: { fontWeight: 700, letterSpacing: '-0.02em' },
    h3: { fontWeight: 600, letterSpacing: '-0.01em' },
    h4: { fontWeight: 600 },
    h5: { fontWeight: 600, fontSize: '1.1rem' },
    h6: { fontWeight: 600, fontSize: '0.9rem' },
    body1: { fontSize: '0.9rem' },
    body2: { fontSize: '0.8rem' },
    button: { fontWeight: 600, textTransform: 'none', fontSize: '0.85rem' },
    caption: { fontSize: '0.75rem' },
    overline: { fontWeight: 600, textTransform: 'none', fontSize: '0.75rem', letterSpacing: '0' },
  },
  shape: {
    borderRadius: 8,
  },
  components: {
    MuiCssBaseline: {
      styleOverrides: {
        body: {
          backgroundColor: '#121212',
          backgroundImage: 'none', // Strip neon gradients
        },
      },
    },
    MuiPaper: {
      styleOverrides: {
        root: {
          backgroundImage: 'none',
          backgroundColor: '#1a1a1a',
          border: '1px solid rgba(255, 255, 255, 0.08)',
          boxShadow: 'none', // Remove glows
        },
      },
    },
    MuiButton: {
      styleOverrides: {
        root: {
          borderRadius: '6px',
          padding: '6px 16px',
          boxShadow: 'none',
          '&:hover': {
            boxShadow: 'none',
          },
        },
      },
    },
    MuiCard: {
      styleOverrides: {
        root: {
          borderRadius: '8px',
          border: '1px solid rgba(255,255,255,0.08)',
          background: '#1a1a1a',
        }
      }
    }
  },
});

export default theme;
