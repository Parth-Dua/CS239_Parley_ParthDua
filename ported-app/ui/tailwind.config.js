/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        buyer: { 50: "#f0f9ff", 100: "#e0f2fe", 500: "#0ea5e9", 700: "#0369a1" },
        seller: { 50: "#f5f3ff", 100: "#ede9fe", 500: "#8b5cf6", 700: "#6d28d9" },
      },
    },
  },
  plugins: [],
};
