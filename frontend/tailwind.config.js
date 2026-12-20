/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
        mono: ['JetBrains Mono', 'Fira Code', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      boxShadow: {
        glowCyan: '0 0 24px -6px rgba(34, 211, 238, 0.35)',
        glowEmerald: '0 0 24px -6px rgba(16, 185, 129, 0.35)',
        glowRed: '0 0 24px -6px rgba(239, 68, 68, 0.45)',
      },
    },
  },
  plugins: [],
};
