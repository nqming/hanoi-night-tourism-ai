/* Makes the design tokens of styles.css available as Tailwind classes (bg-surface, text-muted, border-line...).
   Change colours, fonts and radii in styles.css; nothing here needs to follow. */
tailwind.config = {
  theme: {
    extend: {
      colors: Object.fromEntries(
        ["page", "surface", "sunken", "ink", "muted", "line", "primary", "brand", "ok", "warn", "bad"].map((name) => [
          name,
          `var(--${name})`,
        ])
      ),
      fontFamily: { display: "var(--font-display)" },
    },
  },
};
