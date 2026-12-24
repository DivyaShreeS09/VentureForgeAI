// Theme colours are CSS variables, so Tailwind cannot parse them to apply an opacity modifier
// and would drop classes such as `bg-forge-surface-1/60`. Mixing with transparent keeps them.
const themed = (name) => `color-mix(in srgb, var(--${name}) calc(<alpha-value> * 100%), transparent)`;

/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      screens: {
        // Named separately so Tailwind's own sm/md/lg keep their defaults.
        "forge-sm": "768px",
        "forge-md": "1024px",
        "forge-lg": "1440px",
        "forge-xl": "1920px",
      },
      colors: {
        "forge-canvas": themed("forge-canvas"),
        "forge-surface-1": themed("forge-surface-1"),
        "forge-surface-2": themed("forge-surface-2"),
        "forge-surface-border": themed("forge-surface-border"),
        "forge-accent": {
          DEFAULT: themed("forge-accent"),
          secondary: themed("forge-accent-secondary"),
          pressed: themed("forge-accent-pressed"),
        },
        "forge-accent-2": {
          DEFAULT: themed("forge-accent-2"),
          tint: themed("forge-accent-2-tint"),
          deep: themed("forge-accent-2-deep"),
        },
        "forge-accent-3": themed("forge-accent-3"),
        "forge-magenta": {
          decorative: themed("forge-magenta-decorative"),
          tint: themed("forge-magenta-tint"),
        },
        "forge-text": {
          DEFAULT: themed("forge-text"),
          secondary: themed("forge-text-secondary"),
          tertiary: themed("forge-text-tertiary"),
          disabled: themed("forge-text-disabled"),
        },
        "forge-confirmed": themed("forge-confirmed"),
        "forge-notsure": themed("forge-notsure"),
        "forge-risk": themed("forge-risk"),
        "forge-info": themed("forge-info"),
        "forge-heading": themed("forge-heading"),
        "forge-warm": themed("forge-warm"),
        "forge-label": themed("forge-label"),
        "forge-gold": themed("forge-gold"),
        "forge-emerald": themed("forge-emerald"),
        "forge-rose": themed("forge-rose"),
        "forge-cyan": themed("forge-cyan"),
        "forge-violet": themed("forge-violet"),
        "forge-ember": themed("forge-ember"),
        "forge-desc": themed("forge-desc"),
        "forge-desc-strong": themed("forge-desc-strong"),
        "forge-helper": themed("forge-helper"),
      },
      borderRadius: {
        "forge-sm": "6px",
        "forge-md": "12px",
        "forge-lg": "16px",
        "forge-xl": "22px",
      },
      fontSize: {
        "forge-1": "14px",
        "forge-2": "16px",
        "forge-3": "18px",
        "forge-4": "22px",
        "forge-5": "28px",
        "forge-6": "34px",
        "forge-7": "48px",
        "forge-8": "64px",
        "forge-9": "88px",
      },
      fontFamily: {
        // Mono for compared numbers.
        "forge-sans": ["'Hanken Grotesk'", "-apple-system", "'Segoe UI'", "sans-serif"],
        // Headlines of the landing page.
        "forge-display": ["'Playfair Display'", "Georgia", "'Noto Serif'", "serif"],
        "forge-mono": ["'JetBrains Mono'", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      boxShadow: {
        "glow-forge-accent": "0 18px 44px -20px var(--forge-gold-glow)",
        "glow-forge-accent-2": "0 18px 44px -20px var(--forge-violet-glow)",
        "glow-forge-accent-3": "0 18px 44px -20px var(--forge-cyan-glow)",
        "glow-forge-emerald": "0 18px 44px -20px var(--forge-emerald-glow)",
        "glow-forge-ruby": "0 18px 44px -20px var(--forge-rose-glow)",
        "forge-1": "var(--forge-elevation-1)",
      },
    },
  },
  plugins: [],
};
