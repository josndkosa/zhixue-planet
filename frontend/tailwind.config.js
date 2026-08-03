/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        primary: {
          DEFAULT: '#5645d4',
          light: '#7c6ce0',
          dark: '#4534b3',
          '5': 'rgba(86, 69, 212, 0.05)',
          '10': 'rgba(86, 69, 212, 0.1)',
          '15': 'rgba(86, 69, 212, 0.15)',
          '20': 'rgba(86, 69, 212, 0.2)',
          '30': 'rgba(86, 69, 212, 0.3)',
        },
        accent: {
          DEFAULT: '#cc785c',
          light: '#d9937c',
          '10': 'rgba(204, 120, 92, 0.1)',
          '15': 'rgba(204, 120, 92, 0.15)',
        },
        success: {
          DEFAULT: '#1aae39',
          '5': 'rgba(26, 174, 57, 0.05)',
          '10': 'rgba(26, 174, 57, 0.1)',
          '15': 'rgba(26, 174, 57, 0.15)',
          '20': 'rgba(26, 174, 57, 0.2)',
        },
        warning: {
          DEFAULT: '#dd5b00',
        },
        danger: {
          DEFAULT: '#e03131',
        },
        /* Notion pastel tints */
        tint: {
          peach: '#ffe8d4',
          rose: '#fde0ec',
          mint: '#d9f3e1',
          lavender: '#e6e0f5',
          sky: '#dcecfa',
          yellow: '#fef7d6',
          cream: '#f8f5e8',
          gray: '#f0eeec',
        },
      },
      fontFamily: {
        sans: ['Inter', '-apple-system', 'system-ui', 'Segoe UI', 'Helvetica', 'sans-serif'],
        mono: ['JetBrains Mono', 'Fira Code', 'monospace'],
      },
      borderRadius: {
        'xs': '4px',
        'sm': '6px',
        'md': '8px',
        'lg': '12px',
        'xl': '16px',
        'xxl': '20px',
        'full': '9999px',
      },
      animation: {
        'float': 'float 6s ease-in-out infinite',
        'fade-in': 'fade-in 0.3s ease-out forwards',
        'scale-in': 'scale-in 0.2s ease-out forwards',
      },
      keyframes: {
        'float': {
          '0%, 100%': { transform: 'translateY(0)' },
          '50%': { transform: 'translateY(-20px)' },
        },
        'fade-in': {
          '0%': { opacity: '0', transform: 'translateY(8px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        'scale-in': {
          '0%': { opacity: '0', transform: 'scale(0.95)' },
          '100%': { opacity: '1', transform: 'scale(1)' },
        },
      },
    },
  },
  plugins: [],
}
