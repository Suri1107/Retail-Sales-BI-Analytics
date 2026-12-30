/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        navy: {
          sidebar: '#152747',
          sidebarHover: '#1C355E',
          sidebarActive: '#223E6E',
          dark: '#0E1B33',
        },
        canvas: '#F5F7FC',
        royal: {
          DEFAULT: '#2855B8',
          hover: '#1F4499',
          light: '#EEF2FC',
          glow: 'rgba(40, 85, 184, 0.25)',
        },
        aqua: {
          DEFAULT: '#25B8BA',
          hover: '#1FA0A2',
          light: '#EAF8F8',
        },
        violet: {
          DEFAULT: '#7657D6',
          light: '#F3F0FC',
        },
        emerald: {
          DEFAULT: '#10B981',
          light: '#ECFDF5',
        },
        coral: {
          DEFAULT: '#EF4444',
          light: '#FEF2F2',
        },
        surface: {
          card: '#FFFFFF',
          border: '#E5E9F2',
          subtle: '#F8FAFC',
        },
      },
      fontFamily: {
        sans: ['Plus Jakarta Sans', '-apple-system', 'BlinkMacSystemFont', 'Segoe UI', 'Roboto', 'sans-serif'],
        mono: ['JetBrains Mono', 'Fira Code', 'monospace'],
      },
      boxShadow: {
        'card': '0 2px 10px rgba(21, 39, 71, 0.04), 0 1px 3px rgba(21, 39, 71, 0.02)',
        'card-hover': '0 10px 25px -5px rgba(21, 39, 71, 0.08), 0 4px 10px -2px rgba(21, 39, 71, 0.03)',
        'dropdown': '0 10px 30px rgba(21, 39, 71, 0.12), 0 4px 8px rgba(21, 39, 71, 0.04)',
      },
    },
  },
  plugins: [],
}
