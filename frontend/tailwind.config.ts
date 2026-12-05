/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"IBM Plex Sans"', "system-ui", "sans-serif"],
        mono: ['"IBM Plex Mono"', "ui-monospace", "monospace"],
      },
      colors: {
        canvas: "var(--bg-canvas)",
        panel: "var(--bg-panel)",
        inset: "var(--bg-inset)",
        hairline: "var(--border-hairline)",
        signal: "var(--signal-amber)",
        savings: "var(--signal-teal)",
        risk: "var(--signal-risk)",
      },
    },
  },
  plugins: [],
};
