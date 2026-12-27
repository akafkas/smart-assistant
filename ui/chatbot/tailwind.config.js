/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,jsx}",
  ],
  theme: {
    extend: {
      screens: {
        touch: { raw: '(hover: none)' },   // devices without a pointer to hover with
      },
    },
  },
}
