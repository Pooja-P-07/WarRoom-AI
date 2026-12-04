/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        coc: {
          grass: "#75A947",
          forest: "#315B35",
          deep: "#203D2B",
          gold: "#F5BD45",
          darkGold: "#B77B25",
          wood: "#70452B",
          lightWood: "#A66B3D",
          stone: "#85898B",
          elixir: "#B65BDF",
          darkElixir: "#57234F",
          sky: "#55B9E8",
          red: "#D84B42",
        },
      },
      fontFamily: {
        display: ['"Lilita One"', "cursive", "sans-serif"],
        sans: ['"Nunito"', "system-ui", "sans-serif"],
      },
      boxShadow: {
        wood: "0 6px 0 #472916, 0 10px 20px rgba(0,0,0,0.4)",
        gold: "0 4px 0 #B77B25, 0 8px 16px rgba(0,0,0,0.35)",
        stone: "0 4px 0 #4e5254, 0 8px 16px rgba(0,0,0,0.3)",
      },
    },
  },
  plugins: [],
};
