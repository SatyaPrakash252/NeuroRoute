/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "monospace"],
      },
      colors: {
        canvas: "#090b10",
        panel: "#10141f",
        border: "#1f2738",
        accent: "#38bdf8",
        cost: "#10b981",
        latency: "#f59e0b",
        risk: "#ef4444",
      },
    },
  },
  plugins: [],
};
