/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        bcrp: {
          navy: "#1F3864",
          blue: "#3d8fd4",
          light: "#D6E4F0",
          muted: "#5A6F8C",
          teal: "#2dd4bf",
          amber: "#f0a93a",
          green: "#4ade80",
          red: "#f87171",
          violet: "#a78bfa",
          cyan: "#38bdf8",
          dark: {
            bg: "#0a0f1a",
            surface: "#121c2e",
            elevated: "#1a2840",
            border: "#2a3f5f",
            text: "#e8edf4",
            muted: "#8fa3be",
            subtle: "#5c7290",
          },
        },
      },
      fontFamily: {
        sans: ["var(--font-sans)", "system-ui", "sans-serif"],
        display: ["var(--font-display)", "Georgia", "serif"],
      },
      boxShadow: {
        card: "0 4px 24px rgba(0, 0, 0, 0.35)",
        header: "0 1px 0 rgba(61, 143, 212, 0.15)",
      },
      borderRadius: {
        card: "0.375rem",
      },
    },
  },
  plugins: [],
}
