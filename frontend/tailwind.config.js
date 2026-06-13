/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#0b0e14",
        panel: "#121722",
        accent: "#38bdf8",
        danger: "#f87171",
      },
    },
  },
  plugins: [],
};
