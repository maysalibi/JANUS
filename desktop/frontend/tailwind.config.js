/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        janus: {
          bg: "#080B10",
          "bg-secondary": "#0D1219",
          sidebar: "#0A0F16",
          panel: "#111923",
          elevated: "#17222E",
          border: "#273442",
          text: "#E8EDF3",
          "text-secondary": "#94A2B2",
          accent: "#8CAFC4",
          ice: "#54B6D0",
          success: "#53C99A",
          warning: "#E6B35B",
          critical: "#D96D76",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
        mono: ["IBM Plex Mono", "monospace"],
        code: ["JetBrains Mono", "monospace"],
      },
    },
  },
  plugins: [],
};
