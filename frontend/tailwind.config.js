/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        // Light Studio Chrome & Analytics
        canvas: '#F4F5F2',
        surface: '#FFFFFF',
        surface2: '#EDF1EF',
        ink1: '#18252D',
        ink2: '#65747D',
        edge: '#E0E5E3',
        // Dark Technical Inspection Wells
        wellHead: '#14232D',
        well: '#101A22',
        wellElev: '#1C2B35',
        wellEdge: '#243440',
        wellT1: '#F1F5F6',
        wellT2: '#A1B0B9',
        // Semantic Accents
        teal: '#13BFA1',
        signal: '#4285D4',
        ok: '#159B72',
        warn: '#D99B35',
        err: '#D65B61',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['"JetBrains Mono"', '"Fira Code"', 'ui-monospace', 'monospace'],
      },
      boxShadow: {
        card: '0 1px 2px rgba(24, 37, 45, 0.05), 0 1px 3px rgba(24, 37, 45, 0.03)',
        dock: '0 -4px 16px rgba(24, 37, 45, 0.06)',
      },
      keyframes: {
        spin: { to: { transform: 'rotate(360deg)' } },
        sweep: { '0%': { backgroundPosition: '0 0' }, '100%': { backgroundPosition: '24px 0' } },
      },
      animation: {
        sweep: 'sweep 0.8s linear infinite',
      },
    },
  },
  plugins: [],
};
