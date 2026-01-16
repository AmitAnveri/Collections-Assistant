export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        serif: ['"Cormorant Garamond"', "Georgia", "ui-serif", "serif"],
      },
      colors: {
        brand: {
          50: "#fff5ee",
          200: "#ffd9a0",
          400: "#ff944d",
          500: "#ff6b2c",
          600: "#e85a1f",
        },
      },
    },
  },
  plugins: [],
};
