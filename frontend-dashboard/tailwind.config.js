/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx,ts,tsx}'],
  theme: {
    extend: {
      colors: {
        brand: {
          terracotta: '#c4552d',
          gold: '#e5b22a',
          charcoal: '#262421',
          ivory: '#faf6ee',
        },
        drda: {
          navy: '#262421',
          blue: '#c4552d',
          teal: '#e5b22a',
          gold: '#e5b22a',
        },
      },
      fontFamily: {
        display: ['"Space Grotesk"', '"Noto Sans Tamil"', '"Plus Jakarta Sans"', 'system-ui', 'sans-serif'],
        sans: ['"Plus Jakarta Sans"', '"Noto Sans Tamil"', 'system-ui', '-apple-system', 'sans-serif'],
      },
    },
  },
  plugins: [],
};
